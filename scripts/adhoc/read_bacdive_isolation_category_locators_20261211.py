"""Project one raw isolation category and the same record's typed DOI tokens for #321.

Inputs are the frozen BacDive array and citation catalogue. The private JSON
preserves the selected category's immediate reference separately. 2026-12-11.
"""

import argparse
import hashlib
import io
import os
import sqlite3
from contextlib import closing
from itertools import islice
from pathlib import Path

from edge_recanary_20261113.source_extract import array_stream_records
from prepare_bacdive_citation_20261208 import RAW_SHA, digest, encoded, save_once

CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
SECTION = "Isolation, sampling and environmental information"
GROUP = "isolation source categories"


def raw_record(path, index):
    with path.open("rb") as f:
        before = os.fstat(f.fileno())
        if hashlib.file_digest(f, "sha256").hexdigest() != RAW_SHA:
            raise ValueError("Unexpected BacDive source")
        f.seek(0)
        with io.TextIOWrapper(f, encoding="utf-8") as stream:
            record = next(islice(array_stream_records(stream), index, index + 1))
            after = os.fstat(stream.fileno())
    attributes = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(before, name) != getattr(after, name) for name in attributes):
        raise ValueError("BacDive file changed during projection")
    return record


def project(raw, catalog, bid, item, level):
    data = catalog.read_bytes()
    if digest(data) != CATALOG:
        raise ValueError("Unexpected citation catalogue")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        [(index,)] = db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (bid,))
        record = raw_record(raw, index)
        if record["General"]["BacDive-ID"] != bid:
            raise ValueError("Raw record and catalogue disagree on BacDive ID")
        categories = record[SECTION][GROUP]
        if isinstance(categories, list) and 0 <= item < len(categories):
            parent, path = categories[item], f"/{index}/{SECTION}/{GROUP}/{item}"
        elif isinstance(categories, dict) and item == 0:
            parent, path = categories, f"/{index}/{SECTION}/{GROUP}"
        else:
            raise ValueError("Selected category entry absent")
        field = f"Cat{level}"
        value = parent[field]
        if not isinstance(value, str) or not value:
            raise ValueError("Selected category is not a nonempty string")
        tokens = []
        for pointer, role, literal, key, start, end, ref in db.execute(
            "SELECT pointer, role, raw_token, normalized_doi, start_char, end_char, reference_id "
            "FROM doi_occurrences WHERE record_index=? AND role IN "
            "('reference_doi','bibliography_doi','record_doi') ORDER BY pointer, start_char", (index,)
        ):
            if not pointer.startswith(f"/{index}/"):
                raise ValueError("DOI pointer belongs to a different record")
            cell = record
            for part in pointer.split("/")[2:]:
                name = part.replace("~1", "/").replace("~0", "~")
                cell = cell[int(name)] if isinstance(cell, list) else cell[name]
            if cell[start:end] != literal:
                raise ValueError("Raw DOI token and frozen catalogue differ")
            tokens.append(dict(pointer=pointer, role=role, literal=literal,
                               normalized_doi=key, reference_id=ref))
    return {"raw_sha256": RAW_SHA, "catalog_sha256": CATALOG, "record_index": index,
            "bacdive_id": {"pointer": f"/{index}/General/BacDive-ID", "value": bid},
            "category": {"pointer": f"{path}/{field}", "value": value},
            "field_reference_check": {"parent_pointer": path, "member": "@ref",
                                     "present": "@ref" in parent, "value": parent.get("@ref"),
                                     "scope": "Immediate category entry only"},
            "record_typed_doi_occurrences": tokens}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for file in ("raw", "catalog", "out"):
        parser.add_argument("--" + file, type=Path, required=True)
    parser.add_argument("--bacdive-id", type=int, required=True)
    parser.add_argument("--category-index", type=int, required=True)
    parser.add_argument("--level", type=int, required=True)
    args = parser.parse_args()
    output = encoded(project(args.raw, args.catalog, args.bacdive_id, args.category_index, args.level))
    save_once(args.out, output)
    if args.out.read_bytes() != output:
        raise ValueError("Persisted projection differs")
