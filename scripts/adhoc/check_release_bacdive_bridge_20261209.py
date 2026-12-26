"""Independently reopen private EdgeMech locator outputs and replay one shard, 2026-12-09.

Inputs: frozen inventory manifest, bridge directory, zero-based shard number.
Output: JSON readback receipt on stdout. No citation rows are expanded.
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

PIN = "01a89d9db03cdd37b3e7d3483a16e8a3748fe1c60e1b356bf11d6f7790099a3c"
URL = re.compile(r"https://bacdive\.dsmz\.de/strain/([1-9][0-9]*)")
TYPED = re.compile(r"kgmicrobe\.strain:bacdive_([1-9][0-9]*)")
COLS = ["occurrence_id", "row_number", "bacdive_id", "locator_role"]


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(manifest, output, shard):
    source = json.loads(manifest.read_bytes())
    result = json.loads((output / "manifest.json").read_bytes())
    part = source["partitions"][shard]
    local = manifest.parent / part["path"]
    data = output / "locators.parquet"
    observed_sha = fingerprint(data)
    if (
        fingerprint(manifest) != PIN
        or result["inventory_sha256"] != PIN
        or fingerprint(local) != part["sha256"]
        or observed_sha != result["sha256"]
        or data.stat().st_size != result["bytes"]
    ):
        raise ValueError("SHA-256 or size mismatch")
    replay = next(item for item in result["partitions"] if item["index"] == shard)
    first = 1 + sum(p["rows"] for p in source["partitions"][:shard])
    last = first + part["rows"] - 1
    expected = Counter()
    for batch in pq.ParquetFile(local).iter_batches(
        columns=["row_number", "occurrence_id", "subject", "object", "publications"]
    ):
        for row in batch.to_pylist():
            for role in ("subject", "object", "publications"):
                tokens = (
                    (row[role] or "").split("|") if role == "publications" else [row[role] or ""]
                )
                for token in tokens:
                    match = (
                        URL.fullmatch(token.strip(" "))
                        if role == "publications"
                        else TYPED.fullmatch(token)
                    )
                    if match and int(match[1]) <= 2**63 - 1:
                        expected[row["occurrence_id"], row["row_number"], int(match[1]), role] += 1
    saved = pq.ParquetFile(data)
    if (
        saved.schema_arrow.names != COLS
        or saved.metadata.num_rows != result["counts"]["locator_rows"]
    ):
        raise ValueError("Parquet columns or size mismatch")
    actual = Counter()
    for batch in pq.read_table(
        data, filters=[("row_number", ">=", first), ("row_number", "<=", last)]
    ).to_batches():
        for row in batch.to_pylist():
            actual[tuple(row[col] for col in COLS)] += 1
    if expected != actual or actual.total() != replay["locator_rows"]:
        raise ValueError("Persisted locator multiset differs from independent shard replay")
    totals = Counter()
    for batch in saved.iter_batches(columns=["locator_role"]):
        values = batch.column(0).value_counts().to_pylist()
        totals.update({v["values"]: v["counts"] for v in values})
    if (
        any(
            totals[role] != result["counts"][f"{role}_locators"]
            for role in ("subject", "object", "publications")
        )
        or not set(totals) <= {"subject", "object", "publications"}
        or totals.total() != saved.metadata.num_rows
    ):
        raise ValueError("Saved role counts mismatch")
    return dict(
        file=str(data),
        sha256=observed_sha,
        total=saved.metadata.num_rows,
        all_roles=dict(totals),
        independent_partition=shard,
        checked_source_rows=part["rows"],
        checked_locator_rows=actual.total(),
        checked_locator_multiset_equal=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--partition", required=True, type=int)
    args = parser.parse_args()
    print(json.dumps(verify(args.manifest, args.output, args.partition), indent=2))
