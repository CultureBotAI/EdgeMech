"""Replay #611's private signed references through KG-Microbe #2166 (2026-12-10).

Inputs are frozen private source receipts and unmodified KG checkouts. Run one
complete record before the cohort. Write private tables and an aggregate receipt.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
from collections import Counter
from pathlib import Path

from count_bacdive_gram_oppositions_20261210 import private_read
from count_metatraits_accession_endpoints_20261209 import require
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

ROSTERS = {
    "canary": "cd3b1bf684b87104176372164e9b185dfa6e88c51d8bec2d8a7773ffbb99bea9",
    "full": "d245c9e4fbb99dba75a81c948baf69805981fce627aa9de82aa7297e6dc4072f",
}
REVISIONS = {
    "parent": "eea874265c1a08d02aa84ed55f61350b30eb4407",
    "candidate": "3ea6d14914520fb8a7c2f03c24b05073e120e5db",
}
PILOT = "3c5d16592b179bfa0c519089c97c40548ac0051c2739b763e8abacf09ebffe03"
OBJECTS = {"positive": "METPO:1000698", "negative": "METPO:1000699"}
OWNER_COLUMN = "bacdive_gram_reference_ids"
INPUT_FILE = "bacdive_strains.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def frozen(path, checksum):
    data = private_read(path)
    require(digest(data) == checksum, "Unexpected private input digest")
    return json.loads(data)


def select_records(raw, pairs):
    wanted = {p["raw_index"]: p["bacdive_id"] for p in pairs}
    require(len(wanted) == len(set(wanted.values())) == len(pairs), "Duplicate source identity")
    selected = []
    for index, record in iter_records(raw):
        if index in wanted:
            require(
                record["General"]["BacDive-ID"] == wanted[index], "Raw index or record ID differs"
            )
            selected.append(record)
    require(len(selected) == len(wanted), "Missing selected record")
    return selected


def native(arm, args, raw_dir):
    checkout = getattr(args, arm).resolve()
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=checkout, text=True
    ).strip()
    require(revision == REVISIONS[arm], "Unexpected KG revision")
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=checkout, check=True)
    output = args.out / arm
    output.mkdir(mode=0o700)
    (output / "ontologies").symlink_to(args.ontologies.resolve(), target_is_directory=True)
    env = dict(
        os.environ, KG_SEMSQL_BUILD="off", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(checkout)
    )
    with (output / "producer.log").open("xb") as log:
        subprocess.run(
            [
                str(args.kg.resolve()),
                "transform",
                "-s",
                "bacdive",
                "-i",
                str(raw_dir.resolve()),
                "-o",
                str(output.resolve()),
            ],
            cwd=checkout,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    directory = output / "bacdive"
    members = json.loads(private_read(directory / "source_finalization.json"))["members"]
    tables = {}
    pins = {}
    for member in ("nodes.tsv", "edges.tsv"):
        data = private_read(directory / member)
        pins[member] = digest(data)
        require(
            members[member] == {"sha256": pins[member], "bytes": len(data)},
            "Finalizer readback differs",
        )
        tables[member] = data
    return tables, pins


def edge_rows(data):
    reader = csv.DictReader(
        io.StringIO(data.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE
    )
    rows = list(reader)
    require(
        reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames),
        "Invalid edge header",
    )
    require(all(None not in row and None not in row.values() for row in rows), "Invalid edge width")
    return reader.fieldnames, rows


def compare(pairs, parent, candidate):
    old_header, old = edge_rows(parent["edges.tsv"])
    new_header, new = edge_rows(candidate["edges.tsv"])
    require(set(new_header) == set(old_header) | {OWNER_COLUMN}, "Unexpected schema difference")
    selected = {
        (f"kgmicrobe.strain:bacdive_{p['bacdive_id']}", obj)
        for p in pairs
        for obj in OBJECTS.values()
    }

    def key(row):
        if (row["predicate"], row["relation"], row["primary_knowledge_source"]) == (
            "biolink:has_phenotype",
            "RO:0002200",
            "infores:bacdive",
        ):
            return row["subject"], row["object"]
        return None

    def outside(rows):
        return Counter(
            tuple(row[k] for k in old_header) for row in rows if key(row) not in selected
        )

    before, after = outside(old), outside(new)
    metrics = {
        "parent_edges": len(old),
        "candidate_edges": len(new),
        "nodes_byte_identical": parent["nodes.tsv"] == candidate["nodes.tsv"],
        "outside_selected_removed": (before - after).total(),
        "outside_selected_added": (after - before).total(),
        "outside_selected_new_owner_cells": sum(
            bool(r[OWNER_COLUMN]) for r in new if key(r) not in selected
        ),
    }
    evidence = []
    for p in pairs:
        subject = f"kgmicrobe.strain:bacdive_{p['bacdive_id']}"
        url = f"https://bacdive.dsmz.de/strain/{p['bacdive_id']}"
        for sign, obj in OBJECTS.items():
            obs = p["observations"][sign]
            bindings = [b for item in obs for b in item["bindings"]]
            pointers = list(dict.fromkeys(str(int(str(b["raw_id"]).strip())) for b in bindings))
            doi = sorted(
                {
                    d["normalized_doi"]
                    for b in bindings
                    if b["resolution"] == "unique"
                    for item in b["items"]
                    for d in item["doi_mentions"]
                }
            )
            parent_rows = [r for r in old if key(r) == (subject, obj)]
            candidate_rows = [r for r in new if key(r) == (subject, obj)]
            expected_publications = {url, *("doi:" + k for k in doi)}
            # Keep all observed rows so a skipped input shape, duplicate output, or additional citation is visible.
            actual = [
                {
                    "pointers": json.loads(r[OWNER_COLUMN] or "[]"),
                    "publications": r["publications"].split("|"),
                }
                for r in candidate_rows
            ]
            baseline_ok = len(parent_rows) == 1 and parent_rows[0]["publications"] == url
            original_fields_match = len(candidate_rows) == len(parent_rows) == 1 and all(
                parent_rows[0][k] == candidate_rows[0][k] for k in old_header if k != "publications"
            )
            matches = (
                baseline_ok
                and original_fields_match
                and len(actual) == 1
                and actual[0]["pointers"] == pointers
                and set(actual[0]["publications"]) == expected_publications
            )
            evidence.append(
                {
                    "originals": p["originals"][sign],
                    "sign": sign,
                    "record": p["bacdive_id"],
                    "raw_index": p["raw_index"],
                    "field_observations": len(obs),
                    "pointers": pointers,
                    "expected_dois": doi,
                    "ambiguous_or_unresolved": any(b["resolution"] != "unique" for b in bindings),
                    "baseline_one_record_url": baseline_ok,
                    "unchanged_assertion_fields": original_fields_match,
                    "actual": actual,
                    "match": matches,
                }
            )
    metrics["signed_rows"] = len(evidence)
    metrics["signed_rows_matching"] = sum(e["match"] for e in evidence)
    metrics["ambiguous_or_unresolved"] = sum(e["ambiguous_or_unresolved"] for e in evidence)
    metrics["field_observations"] = sum(e["field_observations"] for e in evidence)
    metrics["signed_rows_with_field_doi"] = {
        s: sum(bool(e["expected_dois"]) for e in evidence if e["sign"] == s) for s in OBJECTS
    }
    return evidence, metrics


def run(args):
    os.umask(0o077)
    roster = frozen(args.roster, ROSTERS[args.phase])
    pilot = frozen(args.verified_canary, PILOT) if args.phase == "full" else None
    require(
        roster["phase"] == args.phase and roster["inputs"]["raw_bacdive"] == RAW_SHA,
        "Wrong source phase",
    )
    args.out.mkdir(mode=0o700)
    raw_dir = args.out / "raw"
    raw_dir.mkdir(mode=0o700)
    records = select_records(args.raw, roster["pairs"])
    data = (json.dumps(records, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    save_once(raw_dir / INPUT_FILE, data)
    require(private_read(raw_dir / INPUT_FILE) == data, "Selected input readback differs")
    for source in args.auxiliary_raw.iterdir():
        if source.is_file() and source.name != INPUT_FILE:
            os.link(source, raw_dir / source.name)
    parent, parent_pins = native("parent", args, raw_dir)
    candidate, candidate_pins = native("candidate", args, raw_dir)
    require(private_read(raw_dir / INPUT_FILE) == data, "Selected input changed during replay")
    evidence, metrics = compare(roster["pairs"], parent, candidate)
    if pilot is not None:
        require(all(row in evidence for row in pilot["evidence"]), "Canary rows differ from full")
    result = {
        "phase": args.phase,
        "roster_sha256": ROSTERS[args.phase],
        "raw_sha256": RAW_SHA,
        "kg_revisions": REVISIONS,
        "verified_canary_sha256": PILOT if pilot is not None else None,
        "selected_input_sha256": digest(data),
        "graph_sha256": {"parent": parent_pins, "candidate": candidate_pins},
        "source_subjects": len(records),
        "evidence": evidence,
        "metrics": metrics,
        "scientific_review_increment": 0,
    }
    content = encoded(result)
    save_once(args.out / "result.json", content)
    require(private_read(args.out / "result.json") == content, "Result readback differs")
    return digest(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=ROSTERS, required=True)
    for name in (
        "roster",
        "raw",
        "auxiliary-raw",
        "ontologies",
        "parent",
        "candidate",
        "kg",
        "out",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-canary", type=Path)
    options = parser.parse_args()
    if bool(options.verified_canary) != (options.phase == "full"):
        parser.error("--verified-canary is required only for full")
    print(run(options))
