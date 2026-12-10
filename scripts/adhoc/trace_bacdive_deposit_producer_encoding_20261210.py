"""Check residual deposit identifiers using the authenticated September producer encoding.

Read the frozen physical edges, native executable source, raw BacDive JSON and typed DOI catalogue.
Keep a historical producer match distinct from a literal collection token and from review, 2026-12-10.
"""

import argparse
import gzip
import hashlib
import json
import sqlite3
import subprocess
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from audit_bacdive_deposit_references_20261210 import (
    CATALOG,
    ID,
    MEMBER,
    RAW_SHA,
    STRAIN,
    checked,
    digest,
    encoded,
    iter_records,
    publish,
    record_citations,
    reference_group,
    require,
)

AUDIT = "075992bce97618b50061ec4947fc35e8c449c32ca4bb16eaa9d930fa6e6e70e8"
HISTORY = "e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff"
CODE = "a29ccaf97fad660b51299d53a11b76e0f867ee9b91b8a7cdf5f45c616e7aaa4e"
REVISION = "1408e7099d039026d7611c240938d8e177753406"
PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
PILOT = 3068485


def historical_target(token):
    label = token.translate(str.maketrans("", "", '()"')).strip()
    cleaned = label.replace(" ", "-").replace(":", "-")
    return STRAIN + cleaned if len(cleaned) > 3 else None


def verify_history(root, kg):
    proof = json.loads(checked(root / "historical-bacdive-build-input/whole-file.json", HISTORY))
    source = subprocess.check_output(
        ["git", "-C", str(kg), "show", REVISION + ":kg_microbe/transform_utils/bacdive/bacdive.py"]
    )
    require(
        proof["git_revision"] == REVISION
        and proof["runtime_module_sha256"]["kg_microbe.transform_utils.bacdive.bacdive"]
        == digest(source)
        == CODE
        and proof["raw_file"]["sha256"] == RAW_SHA
        and proof["admitted_bacdive_members"]["edges.tsv"]["sha256"] == PRODUCER,
        "Historical code or raw source changed",
    )


def physical_fields(header, line):
    cells = dict(zip(header, line.decode().rstrip("\r\n").split("\t"), strict=True))
    return tuple(sorted((k, v) for k, v in cells.items() if v))


def physical(kg, selected):
    joined = {}
    h = hashlib.sha256()
    with (kg / "data/merged/20260929/merged-kg_edges.tsv").open("rb") as stream:
        raw = next(stream)
        h.update(raw)
        head = raw.decode().rstrip().split("\t")
        for n, line in enumerate(stream, 1):
            h.update(line)
            if n in selected:
                require(
                    digest(line) == selected[n]["row_sha256"], "Residual release occurrence changed"
                )
                joined[n] = physical_fields(head, line)
    require(h.hexdigest() == MEMBER and joined.keys() == selected.keys(), "Wrong completed release")
    wanted = set(joined.values())
    h = hashlib.sha256()
    stored = defaultdict(list)
    with (kg / "data/transformed/bacdive/edges.tsv").open("rb") as stream:
        header = next(stream)
        h.update(header)
        head = header.decode().rstrip().split("\t")
        for n, line in enumerate(stream, 2):
            h.update(line)
            if b"\tbiolink:close_match\tkgmicrobe.strain:" in line:
                key = physical_fields(head, line)
                if key in wanted:
                    stored[key].append([n, digest(line)])
    require(
        h.hexdigest() == PRODUCER and stored.keys() == wanted,
        "Historical producer correspondence differs",
    )
    return {n: stored[key] for n, key in joined.items()}


def match_record(record, idx, requested, context):
    parent = record.get("External links", {})
    if not isinstance(parent, dict) or not isinstance(parent.get("culture collection no."), str):
        return {}
    owner = f"/{idx}/External links"
    items = defaultdict(list)
    for pos, raw in enumerate(parent["culture collection no."].split(",")):
        target = historical_target(raw)
        if target in requested:
            items[target].append(
                {
                    "record_index": idx,
                    "comma_token_index": pos,
                    "original_token": raw,
                    "field": owner + "/culture collection no.",
                }
            )
    if not items:
        return {}
    references = reference_group(record, idx, parent, owner, context)
    return {
        target: {"matches": matches, "field_references": references}
        for target, matches in items.items()
    }


def reconcile(root, kg, selected):
    producer = physical(kg, selected)
    wanted = defaultdict(set)
    for row in selected.values():
        wanted[row["bacdive_id"]].add(row["target"])
    found = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(root / "doi-full.sqlite", CATALOG))
        db.execute("PRAGMA query_only=ON")
        for idx, raw in iter_records(kg / "data/raw/bacdive_strains.json"):
            bid = raw["General"]["BacDive-ID"]
            if bid in wanted:
                require(bid not in found, "Multiple source records for one residual subject")
                found[bid] = (
                    idx,
                    match_record(raw, idx, wanted[bid], record_citations(db, idx, [])),
                )
    rows = []
    for n, r in selected.items():
        idx, candidates = found[r["bacdive_id"]]
        require(r["record_indices"] == [idx], "Residual subject record changed")
        details = candidates.get(r["target"], {"matches": [], "field_references": None})
        matches = details["matches"]
        ref = details["field_references"]
        keys = set()
        if len(matches) == 1 and ref["status"] == "unique_reference_items":
            keys.update(k for i in ref["items"] for c in i["candidates"] for _, k in c["typed_doi"])
        rows.append(
            {k: r[k] for k in (*ID, "target", "bacdive_id", "disposition")}
            | {"producer_lines": producer[n], **details, "qualified_own_keys": sorted(keys)}
        )
    return rows


def report(rows, one):
    return {
        "format": "edgemech-bacdive-deposit-producer-encoding/v1",
        "phase": "one" if one else "full",
        "sources": {
            "direct_comparison": AUDIT,
            "build_input_history": HISTORY,
            "archived_executable": CODE,
            "historical_producer": PRODUCER,
            "release": MEMBER,
            "catalogue": CATALOG,
            "raw": RAW_SHA,
        },
        "multiplicities": dict(Counter(str(len(r["matches"])) for r in rows)),
        "typed_own_key_originals": sum(bool(r["qualified_own_keys"]) for r in rows),
        "unique_typed_own_keys": len({k for r in rows for k in r["qualified_own_keys"]}),
        "rows": rows,
        "individual_reviews_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "source", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--one", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    verify_history(args.root, args.kg)
    prior = json.loads(gzip.decompress(checked(args.source, AUDIT)))
    selected = {
        r["ordinal"]: r
        for r in prior["rows"]
        if r["disposition"] in {"no_matching_token", "ambiguous_matching_token"}
        and (not args.one or r["ordinal"] == PILOT)
    }
    rows = reconcile(args.root, args.kg, selected)
    control = [r for r in rows if r["ordinal"] == PILOT]
    require(
        len(control) == 1 and len(control[0]["matches"]) == 1 and control[0]["producer_lines"],
        "Pilot did not reproduce an actual historical deposit",
    )
    result = report(rows, args.one)
    if not args.one:
        verified = encoded(report(control, True))
        require(args.verified_pilot.read_bytes() == verified, "Historical pilot mismatch")
        result["verified_pilot_sha256"] = digest(verified)
    data = encoded(result)
    publish(args.out, data)
    print(digest(data))


if __name__ == "__main__":
    main()
