"""Select the citation canary and 24 additional metadata cases for EdgeMech PR #295.

2026-12-08. Inputs are the three frozen sample JSONL files in a checkout.
Output is JSON containing the original manifest rows under canary and batch.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

MANIFEST = (
    "artifacts/edge-sample-review-20261112/manifest.jsonl",
    7_851_103,
    10_000,
    "1457df4e1528d7749f39bc47b6a00d06571ea215e39934216f4bc75a2dc6c4f4",
)
FIRST = (
    "artifacts/edge-sample-review-20261112/canary.jsonl",
    142_462,
    50,
    "e4addcfec2703cf8ef2cf879d5d1c244f5eefbd0cde0096b5e7f7170e06c8641",
)
FRESH = (
    "artifacts/edge-recanary-20261113/canary.jsonl",
    148_510,
    50,
    "76b4556e9bb62cde92eaed764710f8bbe4a420b016602be1945cb9ed3d53d703",
)
CANARY_ID = "urn:kg-microbe:occurrence:v1:a0d20a03ee2084cd2aa63d6669843075aae99c32241d8d1535f1306c6cf91823"
CANARY_FIELDS = {
    "subject": "kgmicrobe.strain:bacdive_9045",
    "predicate": "biolink:close_match",
    "object": "kgmicrobe.strain:DSM-51449",
    "origin_transform": "bacdive/edges.tsv",
    "partition_id": 259,
    "transform_row_number": 4_443_168,
}
QUOTAS = {"direct_collection": 12, "direct_ncbi": 6, "direct_lpsn": 2, "collection_ncbi": 4}
STRAIN_ID = re.compile(r"kgmicrobe\.strain:bacdive_[1-9][0-9]*")


def pinned_rows(root, pin):
    path, byte_count, row_count, digest = pin
    data = (root / path).read_bytes()
    if len(data) != byte_count or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Size or digest mismatch for {path}")
    rows = [json.loads(line) for line in data.splitlines()]
    ids = {row["occurrence_id"] for row in rows}
    if len(rows) != row_count or len(ids) != row_count:
        raise ValueError(f"Unexpected row count or duplicate occurrence ID in {path}")
    return rows


def stratum(row):
    subject, predicate, obj = row["subject"], row["predicate"], row["object"]
    if STRAIN_ID.fullmatch(subject):
        if predicate == "biolink:close_match" and obj.startswith("kgmicrobe.strain:"):
            return "direct_collection"
        if predicate == "biolink:subclass_of":
            if obj.startswith("NCBITaxon:"):
                return "direct_ncbi"
            if obj.startswith("lpsn:"):
                return "direct_lpsn"
    elif subject.startswith("kgmicrobe.strain:") and predicate == "biolink:subclass_of":
        if obj.startswith("NCBITaxon:"):
            return "collection_ncbi"
    return None


def select_cases(repo_root: Path) -> dict:
    manifest = {r["occurrence_id"]: r for r in pinned_rows(repo_root, MANIFEST)}
    first = {r["occurrence_id"] for r in pinned_rows(repo_root, FIRST)}
    fresh = {r["occurrence_id"] for r in pinned_rows(repo_root, FRESH)}
    reviewed = first | fresh
    if first & fresh or not reviewed <= manifest.keys() or CANARY_ID in reviewed:
        raise ValueError("Frozen review cohorts overlap, lie outside the manifest, or contain 9045")
    canary = manifest[CANARY_ID]
    if any(canary[key] != value for key, value in CANARY_FIELDS.items()):
        raise ValueError("The canary differs from the 9045 occurrence in the plan")

    groups = {name: [] for name in QUOTAS}
    for occurrence_id, row in manifest.items():
        if occurrence_id in reviewed or occurrence_id == CANARY_ID:
            continue
        if row["origin_transform"] == "bacdive/edges.tsv":
            name = stratum(row)
            if name is not None:
                groups[name].append(row)

    batch = []
    for name, quota in QUOTAS.items():
        ordered = sorted(groups[name], key=lambda row: (row["sample_hash"], row["occurrence_id"]))
        if len(ordered) < quota:
            raise ValueError(f"Only {len(ordered)} candidates for {name} (requires {quota})")
        batch.extend(ordered[:quota])
    return {"canary": canary, "batch": batch}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", required=True, type=Path)
    print(json.dumps(select_cases(parser.parse_args().repo_root), sort_keys=True, indent=2))
