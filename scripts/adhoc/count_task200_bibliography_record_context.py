"""Count eligible September originals linked to records with Task200's 13 bibliography items.

Inputs are the frozen M1 tables listed in PINS. Output is JSON for a pilot PMID or the
whole cohort, including exact item positions and any dated census matches. EdgeMech, 2026-12-12.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

COHORT = "v10-unresolved-position-source-partition-20261212/complement-provenance.tsv"
ITEMS = "pmid-only-item-source-crosswalk-20261211/full.json.gz"
CENSUS = "task198-census-301-20261212/handoff/exact-792.tsv"
WORKS = "bacdive-work-occurrence-index-20261212/verified/work-records.tsv.gz"
WITNESSES = "all-bacdive-doi-locators/full/witnesses.parquet"
BRIDGE = "bridge-full/locators.parquet"
SCOPE = "eligible-bacdive-full.json"
PINS = {
    COHORT: "247d695b1ca0aa44f5ed37565a8fce2573b311a2fdb5f66473ffc28cfbc2d3ed",
    ITEMS: "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7",
    CENSUS: "9b7e5937f6880506de495a28cd2c9274f8ef7f8aeef7f058fc703de5a04d6f61",
    WORKS: "7838f9dee02536ab9b6a80574209e07fb10b909533c3aad1d94ba4a959d69dba",
    WITNESSES: "0e17b1d3d6e9d9d6465ca0cda051a3faaf050adda1132e709b369377c75c55bc",
    BRIDGE: "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b",
    SCOPE: "dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24",
}


def checked(root, name):
    data = (root / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != PINS[name]:
        raise ValueError(f"Unexpected input digest for {name}")
    return data


def verify_scope(root):
    scope = json.loads(checked(root, SCOPE))
    if (
        scope["bridge_sha256"] != PINS[BRIDGE]
        or scope["graph_occurrences"]["excluded"]["any_explicit_locator"] != 0
    ):
        raise ValueError("Scope does not cover all explicit BacDive locators")


def measure(root, pilot):
    verify_scope(root)
    cohort = list(csv.DictReader(io.StringIO(checked(root, COHORT).decode()), delimiter="\t"))
    native = json.loads(gzip.decompress(checked(root, ITEMS)))["rows"]
    by_pointer = {r["item_pointer"]: r for r in native}
    if len(by_pointer) != len(native):
        raise ValueError("Duplicate native item pointer")
    selected = [r for r in cohort if pilot is None or r["pmid"] == pilot]
    if not selected:
        raise ValueError(f"PMID outside cohort: {pilot}")
    items = []
    for target in selected:
        r = by_pointer[target["item_pointer"]]
        if (r["pmid"], r["raw_record_pointer"], r["source_role"]) != (
            target["pmid"],
            target["record_pointer"],
            "bibliography",
        ):
            raise ValueError(f"Native source mismatch for {target['item_pointer']}")
        items.append(r)

    ids = {int(r["bacdive_id"]) for r in items}
    records = pq.read_table(
        pa.BufferReader(checked(root, WITNESSES)),
        columns=["bacdive_id", "record_index"],
        filters=[("bacdive_id", "in", ids)],
    ).to_pylist()
    mapping = {(r["bacdive_id"], r["record_index"]) for r in records}
    if mapping != {(int(r["bacdive_id"]), int(r["raw_record_pointer"][1:])) for r in items}:
        raise ValueError("Record-index and BacDive-ID witnesses disagree")

    census = {}
    for ordinal, occurrence, row_hash, role in csv.reader(
        io.StringIO(checked(root, CENSUS).decode()), delimiter="\t"
    ):
        census[int(ordinal)] = (occurrence, row_hash, role)
    links = pq.read_table(
        pa.BufferReader(checked(root, BRIDGE)),
        columns=["bacdive_id", "row_number", "occurrence_id"],
        filters=[("bacdive_id", "in", ids)],
    ).to_pylist()
    originals = defaultdict(set)
    occurrences = {}
    for link in links:
        ordinal, occurrence = link["row_number"], link["occurrence_id"]
        if occurrences.setdefault(ordinal, occurrence) != occurrence:
            raise ValueError(f"Conflicting bridge occurrence for {ordinal}")
        if ordinal in census and census[ordinal][0] != occurrence:
            raise ValueError(f"Census occurrence mismatch for {ordinal}")
        originals[link["bacdive_id"]].add(ordinal)

    prior_works = defaultdict(set)
    source = io.BytesIO(checked(root, WORKS))
    with gzip.open(source, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            identifier = int(row["bacdive_id"])
            if identifier in ids:
                if (identifier, int(row["raw_record_index"])) not in mapping:
                    raise ValueError(f"Earlier DOI table points to a different record: {identifier}")
                if int(row["eligible_originals"]) != len(originals[identifier]):
                    raise ValueError(f"Earlier population disagrees for record {identifier}")
                prior_works[identifier].add(row["doi"])
    if set(prior_works) != ids:
        raise ValueError("The earlier DOI table does not cover every selected record")

    rows = []
    pmid_ordinals = defaultdict(set)
    for r in items:
        identifier = int(r["bacdive_id"])
        ordinals = originals[identifier]
        pmid_ordinals[r["pmid"]].update(ordinals)
        rows.append(
            {
                "pmid": r["pmid"],
                "item_pointer": r["item_pointer"],
                "raw_record_pointer": r["raw_record_pointer"],
                "bacdive_id": identifier,
                "source_role": r["source_role"],
                "eligible_originals": len(ordinals),
                "doi_keys_in_prior_record_table": len(prior_works[identifier]),
                "census792": [
                    {
                        "ordinal": n,
                        "occurrence_id": census[n][0],
                        "release_row_sha256": census[n][1],
                        "role": census[n][2],
                    }
                    for n in sorted(ordinals.intersection(census))
                ],
            }
        )
    return {
        "distinct_pmids": len(pmid_ordinals),
        "item_positions": len(rows),
        "distinct_records": len(ids),
        "distinct_eligible_originals": len(occurrences),
        "item_original_pairs": sum(row["eligible_originals"] for row in rows),
        "pmid_original_pairs": sum(map(len, pmid_ordinals.values())),
        "distinct_census792_originals": len(occurrences.keys() & census.keys()),
        "positions": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pmid", help="Run one pilot work in the frozen cohort")
    args = parser.parse_args()
    print(json.dumps(measure(args.root, args.pmid), indent=2))


if __name__ == "__main__":
    main()
