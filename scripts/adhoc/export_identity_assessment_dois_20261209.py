"""Export BacDive DOI mention metadata for three September assessments, 2026-12-09.

Inputs are the raw strain JSON and the frozen #402 SQLite catalogue. Output is TSV
on stdout. The canary covers ordinal 3076423; full adds the other two reviewed rows.
Pointers address the original array. Character spans are zero-based and end-exclusive.
"""

import argparse
import csv
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import iter_records

CATALOG_SHA256 = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
# Release ordinal, raw array index, BacDive ID, expected typed source mentions.
CASES = ((3076423, 10463, 10501, 11), (7682713, 12922, 13019, 4), (7750710, 12730, 12810, 3))
HEADER = (
    "edge_ordinal", "bacdive_id", "raw_record_index", "role", "literal", "normalized_doi",
    "pointer", "start_char", "end_char", "reference_id", "reference_pointer", "raw_reference_id_json",
)


def original_value(record, index, pointer):
    root, owner, *parts = pointer.split("/")
    if root or owner != str(index):
        raise ValueError(f"Wrong raw record in pointer {pointer}")
    value = record
    for part in parts:
        key = part.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def collect(raw, catalog, cases):
    wanted = {index for _, index, _, _ in cases}
    # Exhaust the stream: iter_records authenticates the original bytes at EOF.
    records = {index: record for index, record in iter_records(raw) if index in wanted}
    image = catalog.read_bytes()
    if hashlib.sha256(image).hexdigest() != CATALOG_SHA256:
        raise ValueError("Wrong BacDive DOI catalogue")
    rows = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(image)
        for ordinal, index, bacdive_id, expected in cases:
            record = records[index]
            owners = db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (index,))
            if owners.fetchall() != [(bacdive_id,)] or record["General"]["BacDive-ID"] != bacdive_id:
                raise ValueError(f"Wrong BacDive owner for release ordinal {ordinal}")
            mentions = db.execute(
                "SELECT role, raw_token, normalized_doi, pointer, start_char, end_char, "
                "reference_id, reference_pointer FROM doi_occurrences WHERE record_index=? "
                "AND role IN ('bibliography_doi','reference_doi','record_doi') "
                "ORDER BY pointer, start_char, end_char", (index,),
            ).fetchall()
            if len(mentions) != expected:
                raise ValueError(f"Wrong DOI mention count for ordinal {ordinal}")
            for mention in mentions:
                role, literal, _, pointer, start, end, ref_id, ref_pointer = mention
                source = original_value(record, index, pointer)
                if not 0 <= start < end <= len(source) or source[start:end] != literal:
                    raise ValueError(f"DOI literal differs from original span at {pointer}")
                raw_id = None
                if role == "reference_doi":
                    raw_id = original_value(record, index, ref_pointer)["@id"]
                    if str(raw_id) != ref_id or not pointer.startswith(ref_pointer + "/"):
                        raise ValueError(f"Reference owner differs at {pointer}")
                rows.append((ordinal, bacdive_id, index, *mention, json.dumps(raw_id)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--catalog", required=True, type=Path)
    args = parser.parse_args()
    rows = collect(args.raw, args.catalog, CASES[:1] if args.phase == "canary" else CASES)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
