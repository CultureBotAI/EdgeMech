"""Verify the planner's complete native citation positions against pinned inputs (#1616, 2026-12-13).

Reads the full position TSV, native Parquet mentions/witnesses, raw PMID inventory and
the effective PMID and work tables. Reports disagreement by exception; writes nothing.
"""

import csv
import gzip
import json
import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

import pyarrow.parquet as pq

ROSTER_COUNTS = {
    ("literal", "reference_doi"): "literal_numbered_reference_mentions",
    ("literal", "bibliography_doi"): "literal_bibliography_mentions",
    ("pmid_item", "reference"): "v11_pmid_only_numbered_reference_items",
    ("pmid_item", "bibliography"): "v11_pmid_only_bibliography_items",
    ("title_item", "reference"): "numbered_title_items",
}


def _tsv(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def _parquet(path, columns):
    for batch in pq.ParquetFile(path).iter_batches(columns=columns):
        yield from zip(*(column.to_pylist() for column in batch.columns), strict=True)


def verify_position_sources(position_path: Path, input_paths: Mapping[str, Path]) -> None:
    """Compare a full planner export to the five paths already authenticated by its caller."""
    records = {}
    record_ids = set()
    for index, record in _parquet(input_paths["witnesses"], ["record_index", "bacdive_id"]):
        if index in records or record in record_ids:
            raise ValueError("Duplicate native record witness")
        records[index] = record
        record_ids.add(record)

    expected = {}
    counts = Counter()
    literal_items = set()

    def add(pointer, start, end, index, record, series, role, doi, spelling, pmid):
        if not pointer.startswith(f"/{index}/") or records.get(index) != record:
            raise ValueError(f"Native record identity differs at {pointer}")
        location = pointer, start, end
        if location in expected:
            raise ValueError(f"Duplicate native position: {location}")
        expected[location] = str(index), str(record), series, role, doi, spelling, pmid
        if doi:
            counts[doi, series, role] += 1

    columns = [
        "record_index",
        "bacdive_id",
        "pointer",
        "start_char",
        "end_char",
        "role",
        "normalized_doi",
        "raw_token",
    ]
    for index, record, pointer, start, end, role, doi, token in _parquet(
        input_paths["mentions"], columns
    ):
        if (
            ("literal", role) not in ROSTER_COUNTS
            or not doi
            or not token
            or start < 0
            or end - start != len(token)
        ):
            raise ValueError(f"Invalid literal mention or span: {pointer}")
        add(pointer, str(start), str(end), index, record, "literal", role, doi, token, "")
        literal_items.add(pointer.rsplit("/", 1)[0])

    with gzip.open(input_paths["pmid_inventory"], "rt", encoding="utf-8") as stream:
        items = json.load(stream)["rows"]
    native_pmids = {}
    for item in items:
        pointer, pmids = item["item"], item["pmids"]
        if pointer in native_pmids or len(pmids) != 1 or pointer in literal_items:
            raise ValueError(f"Duplicate, overlapping or ambiguous native PMID item: {pointer}")
        native_pmids[pointer] = item["bacdive_id"], item["source_role"], str(pmids[0])

    assigned = {}

    def add_item(pointer, record, series, role, doi, pmid):
        index = int(pointer.split("/")[1])
        if (series, role) not in ROSTER_COUNTS or not pmid.isdecimal() or pointer in literal_items:
            raise ValueError(f"Invalid or overlapping attributed item: {pointer}")
        if doi and assigned.setdefault(pmid, doi) != doi:
            raise ValueError(f"Inconsistent effective DOI assignment for PMID {pmid}")
        add(pointer, "", "", index, record, series, role, doi, "", pmid)

    for row in _tsv(input_paths["pmid_items"]):
        pointer, role, pmid = row["item_pointer"], row["native_role"], row["pmid"]
        record = int(row["v11_bacdive_id"])
        if native_pmids.pop(pointer, None) != (record, role, pmid):
            raise ValueError(f"PMID sidecar differs from native inventory: {pointer}")
        add_item(pointer, record, "pmid_item", role, row["v11_effective_doi"], pmid)
    if native_pmids:
        raise ValueError(f"Missing native PMID sidecar item: {next(iter(native_pmids))}")

    works = set()
    for row in _tsv(input_paths["roster"]):
        doi = row["doi"]
        if not doi or doi in works:
            raise ValueError(f"Empty or duplicate roster DOI: {doi}")
        works.add(doi)
        pointer, pmid = row["numbered_title_pointer"], row["numbered_title_attributed_pmid"]
        if int(row["numbered_title_items"] or 0):
            match = re.fullmatch(r"/(\d+)/Reference/\d+", pointer)
            if not match or int(match[1]) not in records:
                raise ValueError(f"Unknown numbered title pointer: {pointer}")
            add_item(pointer, records[int(match[1])], "title_item", "reference", doi, pmid)
        elif pointer or pmid:
            raise ValueError(f"Unexpected numbered title metadata for {doi}")
        total = 0
        for (series, role), column in ROSTER_COUNTS.items():
            n = int(row[column] or 0)
            if counts.pop((doi, series, role), 0) != n:
                raise ValueError(f"Roster role frequency differs: {doi}, {column}")
            total += n
        if not total:
            raise ValueError(f"Roster DOI without a native or attributed position: {doi}")
    if not works or counts:
        raise ValueError("Native or attributed DOI coverage differs from the roster")

    fields = ("raw_index", "bacdive_id", "series", "source_role", "doi", "raw_doi_spelling", "pmid")
    for row in _tsv(position_path):
        location = row["pointer"], row["start_char"], row["end_char"]
        if expected.pop(location, None) != tuple(row[field] for field in fields):
            raise ValueError(f"Duplicate, unexpected or mismatched exported position: {location}")
    if expected:
        raise ValueError(f"Missing exported position: {next(iter(expected))}")
