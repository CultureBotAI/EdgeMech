"""Trace the non-BacDive September strain-taxonomy residual through the enrolled producer.

Inputs are the checked taxonomy cohort, release, September producer registry and tables.
Write a private one-original or complete physical-row comparison. 2026-12-10.
"""

import argparse
import gzip
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

import ijson
from audit_bacdive_deposit_references_20261210 import (
    ID,
    MEMBER,
    NAME,
    checked,
    digest,
    encoded,
    publish,
    require,
)
from trace_bacdive_deposit_producer_encoding_20261210 import physical_fields

CORE = "d586980eb4c98c318675ca5e4aff14e486b957c378b3736a65158e3afd8fcf76"
REGISTRY = "6711320be69ae91483ec6a2276f7d81e12840ee4598cfff00ba7adf844f23e63"
PILOT = 14590096


def scan(path, expected_sha, receive):
    checksum = hashlib.sha256()
    with path.open("rb") as src:
        header = next(src)
        checksum.update(header)
        columns = header.decode().rstrip().split("\t")
        for ordinal, line in enumerate(src, 1):
            checksum.update(line)
            receive(ordinal, columns, line)
    require(checksum.hexdigest() == expected_sha, "Complete member checksum differs")


def trace(root, kg, source, one):
    with gzip.open(io.BytesIO(checked(source, CORE))) as fh:
        selected = {
            r["ordinal"]: {
                k: r[k] for k in (*ID, "subject", "predicate", "target", "relation", "source")
            }
            for r in ijson.items(fh, "rows.item")
            if r["source"] == "infores:metatraits"
        }
    require(len(selected) == 58 and PILOT in selected, "Unexpected non-BacDive residual")
    if one:
        selected = {PILOT: selected[PILOT]}
    registry = json.loads(
        checked(root / "historical-transform-lineage-224/producer-inventory-v2.json", REGISTRY)
    )
    (item,) = (
        s for s in registry["source_snapshots"] if s["origin_transform"] == "metatraits/edges.tsv"
    )
    folder = kg / "data/transformed/metatraits"
    finalizer = json.loads(
        checked(folder / "source_finalization.json", item["september_finalization_sha256"])
    )
    member = item["september_member_sha256"]
    require(finalizer["members"]["edges.tsv"]["sha256"] == member, "Wrong finalized edge member")
    keys = {}

    def release(n, header, line):
        if n in selected:
            r = selected[n]
            fields = physical_fields(header, line)
            cells = dict(fields)
            require(
                digest(line) == r["row_sha256"]
                and [
                    cells[k]
                    for k in (
                        "subject",
                        "predicate",
                        "object",
                        "relation",
                        "primary_knowledge_source",
                    )
                ]
                == [r[k] for k in ("subject", "predicate", "target", "relation", "source")],
                "Release identity changed",
            )
            keys[n] = fields

    scan(kg / "data/merged/20260929" / NAME, MEMBER, release)
    require(keys.keys() == selected.keys(), "Incomplete release read")
    matches = defaultdict(list)
    wanted = set(keys.values())

    def producer(n, header, line):
        if b"\tkgmicrobe:inferred_subClassOf\tinfores:metatraits\t" in line:
            fields = physical_fields(header, line)
            if fields in wanted:
                matches[fields].append({"physical_line": n + 1, "sha256": digest(line)})

    scan(folder / "edges.tsv", member, producer)
    rows = [r | {"producer": matches[keys[n]]} for n, r in selected.items()]
    require(
        len(next(r for r in rows if r["ordinal"] == PILOT)["producer"]) == 1,
        "Real pilot lacks a unique finalized counterpart",
    )
    return {
        "rows": rows,
        "sources": {
            "cohort": CORE,
            "registry": REGISTRY,
            "release": MEMBER,
            "producer": member,
            "finalizer": item["september_finalization_sha256"],
        },
        "new_individual_assessments": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "kg", "source", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    phase = p.add_mutually_exclusive_group(required=True)
    phase.add_argument("--one", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    arg = p.parse_args()
    result = trace(arg.root, arg.kg, arg.source, arg.one)
    if not arg.one:
        first = result | {"rows": [r for r in result["rows"] if r["ordinal"] == PILOT]}
        require(encoded(first) == arg.verified_pilot.read_bytes(), "Prior pilot differs")
        result["verified_pilot_sha256"] = digest(encoded(first))
    out = encoded(result)
    publish(arg.out, out)
    print(digest(out))


if __name__ == "__main__":
    main()
