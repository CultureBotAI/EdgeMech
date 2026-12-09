"""Reopen the #224 LPSN canary, release census shard and source snapshots (2026-12-09).

Inputs are the frozen one-case product, original inputs, census and scope.
Output is an immutable identifier-only verification receipt.
"""

import argparse
import csv
import hashlib
import io
import json
import zlib
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_historical_quote_release_20261209 import (
    CENSUS_SHA,
    MEMBER_SHA,
    SOURCE_SHA,
    pinned,
    require,
)

PILOT = "60165b24048aa0c2869a635ecda095827cd4b84089c3f9d4b32dfa08d5de3ac1"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
PRODUCER = "415976acfefd1f1d1d478e7e3bc5dd2c9f76d904a67c08134bcb9122545e4960"
RETAINED = "e4addcfec2703cf8ef2cf879d5d1c244f5eefbd0cde0096b5e7f7170e06c8641"


def verify(args):
    saved = json.loads(pinned(args.pilot, PILOT))
    census = json.loads(pinned(args.census / "census-manifest.json", CENSUS_SHA))
    require((census["source"]["manifest_sha256"], census["source"]["edge_member_sha256"]) ==
            (SOURCE_SHA, MEMBER_SHA), "Census is bound to another release")
    ordinal = saved["release_ordinal"]
    partitions = [p for p in census["partitions"] if p["first_row"] <= ordinal <= p["last_row"]]
    require(len(partitions) == 1, "Census partition ambiguity")
    part = partitions[0]
    segment = pinned(args.census / part["path"], part["sha256"])
    rows = pq.read_table(pa.BufferReader(segment), filters=[("row_number", "=", ordinal)],
                         columns=["row_number", "occurrence_id", "source_row", "row_sha256"]).to_pylist()
    require(len(rows) == 1, "Census ordinal ambiguity")
    row = rows[0]
    require(row["occurrence_id"] == saved["release_occurrence_id"]
            and row["row_sha256"] == digest(row["source_row"]) == saved["release_row_sha256"],
            "Census and saved case identify different occurrences")

    sample = [json.loads(raw) for raw in pinned(args.sample, RETAINED).splitlines()]
    found = [r for r in sample if r["occurrence_id"] == saved["historical_occurrence_id"]]
    require(len(found) == 1 and found[0]["transform_row_number"] == saved["historical_transform_number"],
            "Historical occurrence mismatch")
    original = found[0]["curated_source_record"]
    source = pinned(args.producer, PRODUCER).splitlines(keepends=True)
    columns = source[0].decode().rstrip("\r\n").split("\t")
    exact = ("\t".join(original[c] for c in columns) + "\n").encode()
    matches = [n for n, raw in enumerate(source[1:], 1) if raw == exact]
    require(matches == [saved["producer_physical_ordinal"]] and digest(exact) == saved["producer_row_sha256"],
            "Physical producer occurrence differs")
    with args.member.open("rb") as stream:
        header = stream.readline()
        stream.seek(0)
        require(hashlib.file_digest(stream, "sha256").hexdigest() == MEMBER_SHA, "Wrong release header source")
    reader = csv.DictReader(io.StringIO((header + row["source_row"]).decode()), delimiter="\t", quoting=csv.QUOTE_NONE)
    merged = next(reader)
    source_columns = sorted(original.keys() & merged.keys())
    require(source_columns == saved["retained_release_source_columns_compared"]
            and all(original[c] == merged[c] for c in source_columns)
            and all(merged[c] == "" for c in merged.keys() - set(columns)), "Original source-field mismatch")

    scope = json.loads(pinned(args.scope / "selected-scope-manifest.json", SCOPE))
    chunk = scope["partitions"][(ordinal - 1) // 20_000]
    require(chunk["first"] <= ordinal <= chunk["last"], "Wrong scope ordinal")
    bits = zlib.decompress(pinned(args.scope / chunk["file"], chunk["sha256"]))
    i = ordinal - chunk["first"]
    require(bool((bits[i // 8] >> (i % 8)) & 1) == saved["eligible"], "Scope disagrees")
    return {"case_sha256": PILOT, "census": CENSUS_SHA, "census_shard_sha256": part["sha256"],
            "scope_shard_sha256": chunk["sha256"], "producer_fields_verified": len(columns),
            "retained_release_fields_verified": len(source_columns), "release_ordinal": ordinal,
            "release_occurrence_id": row["occurrence_id"], "eligible": saved["eligible"],
            "historical_derivation_certified": False, "formal_review_credit": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pilot", "census", "scope", "sample", "producer", "member", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    save_once(args.out, encoded(verify(args)))


if __name__ == "__main__":
    main()
