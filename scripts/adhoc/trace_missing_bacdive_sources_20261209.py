"""Trace source/predicate counts for 769 unmatched BacDive IDs (EdgeMech, 2026-12-09).

Inputs are the joined catalogue summary, release inventory and locator Parquet.
Save a private aggregate receipt. Omit --canary to trace all 1,171 occurrences.
"""

import argparse
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from bridge_release_bacdive_locators_20261209 import PIN
from prepare_bacdive_citation_20261208 import RAW_SHA, digest, save_once

FULL_BRIDGE = "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b"
FULL_CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
ACCEPTED_FULL_JOINS = {
    "51f635746768809882e42e8186219a71cbe6205a6580ab76f0a11ef2cdec9dd7",  # original
    "5ebb6393f42c54f28c081da8b6b7763a9b9cdfc901eba51f52b0376c77c5420f",  # scope-bound replay
}
CANARY = 176393


def checked_bytes(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Input SHA-256 mismatch for {path.name}")
    return data


def missing_memberships(bridge, expected):
    ids = pa.array(sorted(expected), type=pa.int64())
    source = pq.ParquetFile(pa.BufferReader(checked_bytes(bridge, FULL_BRIDGE)))
    memberships = set()
    for batch in source.iter_batches(columns=["row_number", "occurrence_id", "bacdive_id"]):
        selected = batch.filter(pc.is_in(batch.column("bacdive_id"), value_set=ids))
        for row in selected.to_pylist():
            memberships.add((row["row_number"], row["occurrence_id"], row["bacdive_id"]))
    if Counter(strain for _, _, strain in memberships) != expected:
        raise ValueError("Bridge occurrence counts differ for individual missing strains")
    rows = {n: (occurrence, strain) for n, occurrence, strain in memberships}
    if len(rows) != len(memberships) or len({oid for oid, _ in rows.values()}) != len(rows):
        raise ValueError("Missing strain memberships are not one-to-one with release occurrences")
    return rows


def trace_partitions(manifest, inventory, rows):
    row_numbers = sorted(rows)
    seen = set()
    groups = Counter()
    strains = defaultdict(set)
    partitions = []
    first = 1
    for index, part in enumerate(inventory["partitions"]):
        end = first + part["rows"]
        needed = row_numbers[bisect_left(row_numbers, first):bisect_left(row_numbers, end)]
        first = end
        if not needed:
            continue
        data = checked_bytes(manifest.parent / part["path"], part["sha256"])
        source = pq.ParquetFile(pa.BufferReader(data))
        if len(data) != part["bytes"] or source.metadata.num_rows != part["rows"]:
            raise ValueError("Inventory partition size or count differs from its descriptor")
        keys = pa.array(needed, type=pa.int64())
        for batch in source.iter_batches(columns=["row_number", "occurrence_id", "primary_knowledge_source", "predicate"]):
            for row in batch.filter(pc.is_in(batch.column("row_number"), value_set=keys)).to_pylist():
                n = row["row_number"]
                occurrence, strain = rows[n]
                if n in seen or row["occurrence_id"] != occurrence:
                    raise ValueError("Duplicate or mismatched release occurrence in inventory")
                seen.add(n)
                group = row["primary_knowledge_source"], row["predicate"]
                groups[group] += 1
                strains[group].add(strain)
        partitions.append({"index": index, "sha256": part["sha256"], "target_occurrences": len(needed)})
    if seen != set(rows):
        raise ValueError("Missing release occurrence from verified inventory partitions")
    result = [dict(primary_knowledge_source=key[0], predicate=key[1], occurrences=count,
                   distinct_strains=len(strains[key]))
              for key, count in sorted(groups.items(), key=lambda item: (-item[1], item[0]))]
    return result, partitions


def trace(manifest, bridge, summary, output, canary):
    inventory = json.loads(checked_bytes(manifest, PIN))
    source = summary.read_bytes()
    summary_sha = digest(source)
    if summary_sha not in ACCEPTED_FULL_JOINS:
        raise ValueError("Unknown full-release join summary SHA-256")
    recap = json.loads(source)
    if (recap["locator_sha256"] != FULL_BRIDGE or recap["catalog_sha256"] != FULL_CATALOG
            or recap["raw_sha256"] != RAW_SHA or recap["scientific_review_credit"] != 0):
        raise ValueError("Unexpected join source bindings or credit")
    missing = recap["unresolved_strains"]
    expected = {entry["bacdive_id"]: entry["graph_occurrences"] for entry in missing}
    graph = recap["graph_occurrences"]
    if (len(expected) != len(missing) or len(expected) != recap["strain_ids"]["missing_ids"]
            or any(entry["raw_records"] != 0 or entry["graph_occurrences"] < 1 for entry in missing)
            or graph["mixed_found_and_missing_ids"] or sum(expected.values()) != graph["explicit_locator_no_raw_record"]):
        raise ValueError("Join summary does not reconcile all missing-only memberships")
    if canary:
        if expected.get(CANARY) != 1:
            raise ValueError("Expected one release occurrence for the pilot strain")
        expected = {CANARY: 1}
    rows = missing_memberships(bridge, expected)
    groups, partitions = trace_partitions(manifest, inventory, rows)
    report = {"phase": "canary" if canary else "full", "selected_strains": len(expected),
              "occurrences": len(rows), "groups": groups, "inventory_sha256": PIN,
              "join_summary_sha256": summary_sha, "locator_sha256": FULL_BRIDGE,
              "catalog_sha256": FULL_CATALOG, "raw_sha256": RAW_SHA, "scientific_review_credit": 0,
              "verified_inventory_partitions": partitions,
              "release_memberships_sha256": digest(json.dumps(sorted(rows.items()), separators=(",", ":")).encode())}
    payload = (json.dumps(report, sort_keys=True) + "\n").encode()
    save_once(output, payload)
    if output.read_bytes() != payload:
        raise ValueError("Saved trace readback failed")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "bridge", "summary", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--canary", action="store_true")
    print(json.dumps(trace(**vars(parser.parse_args())), sort_keys=True))
