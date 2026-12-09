"""Export BacDive DOI mention metadata for three September assessments, 2026-12-09.

Inputs are the raw strain JSON, frozen #402 SQLite catalogue, and reviewed
private assessments in release ordinal order. Output is TSV on stdout. The canary
covers ordinal 3076423; full adds the other two reviewed rows.
Pointers address the original array. Character spans are zero-based and end-exclusive.
"""

import argparse
import csv
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import iter_records

CATALOG_SHA256 = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"


@dataclass(frozen=True)
class Case:
    ordinal: int
    raw_index: int
    bacdive_id: int
    mention_count: int
    assessment_sha256: str
    row_sha256: str
    occurrence_id: str


CASES = (
    Case(3076423, 10463, 10501, 11,
         "48dbe35d20f2c24a08c4dfb70d6f16379c73f07b6fac60718844c0d6335fc968",
         "3209efc77f5e659b7ad6d6ce59b743c75a9f7c52bc74325da8a39e397b5d03bb",
         "urn:kg-microbe:occurrence:v1:4aaafe096aee41758c9a79e97c4ee30968ffb8bc1183420d8787c79297975bd2"),
    Case(7682713, 12922, 13019, 4,
         "83e02950a55e19317d1087da7c7d50a73d25d71cd4bb0971f9455f9cfcf264ec",
         "71268449c4fab0a996cdec2fab2a7b0e639de0655795d37eccfef4199bfde838",
         "urn:kg-microbe:occurrence:v1:e14f5d46b6b602cb2ccca20bd85d9cf4bbcf5f17b4d5b1bfe4189ac1aab0debe"),
    Case(7750710, 12730, 12810, 3,
         "2c0fd1001e6c869a70188aa2b59fb1ba9d28ff19cc0693778272993fedfbe2bd",
         "a86231ab32ef38425c299576ce923343e354524415c91f9cf1abfe2e5531036f",
         "urn:kg-microbe:occurrence:v1:561f6a2f1d7b882b94b5bbd872c38052d6fab3eed49244b3cf63acdec8b0a4d1"),
)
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


def check_assessments(cases, paths):
    if len(paths) != len(cases):
        raise ValueError(f"Expected {len(cases)} assessment files in release ordinal order")
    for case, path in zip(cases, paths, strict=True):
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != case.assessment_sha256:
            raise ValueError(f"Wrong assessment file for release ordinal {case.ordinal}")
        review = json.loads(data)
        if (review["ordinal"], review["occurrence_id"], review["row_sha256"]) != (
            case.ordinal, case.occurrence_id, case.row_sha256,
        ):
            raise ValueError(f"Reviewed release occurrence differs for ordinal {case.ordinal}")
        if "raw_provenance" in review:
            raw = review["raw_provenance"]
            owner = (raw["index"], raw["record"])
        else:
            if "native" in review:
                raw = review["native"]["raw"]
            else:
                raw = review["source_evidence"]["raw_bacdive"]
            owner = (raw["record_index"], raw["bacdive_id"])
        if owner != (case.raw_index, case.bacdive_id):
            raise ValueError(f"Reviewed BacDive record differs for ordinal {case.ordinal}")


def collect(raw, catalog, cases, assessments):
    check_assessments(cases, assessments)
    wanted = {case.raw_index for case in cases}
    # Exhaust the stream: iter_records authenticates the original bytes at EOF.
    records = {index: record for index, record in iter_records(raw) if index in wanted}
    image = catalog.read_bytes()
    if hashlib.sha256(image).hexdigest() != CATALOG_SHA256:
        raise ValueError("Wrong BacDive DOI catalogue")
    rows = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(image)
        for case in cases:
            ordinal, index, bacdive_id = case.ordinal, case.raw_index, case.bacdive_id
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
            if len(mentions) != case.mention_count:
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
    parser.add_argument("--assessment", required=True, action="append", type=Path,
                        help="Private assessment in release ordinal order; repeat for full phase")
    args = parser.parse_args()
    rows = collect(args.raw, args.catalog, CASES[:1] if args.phase == "canary" else CASES,
                   args.assessment)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
