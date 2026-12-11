"""Print selected MicrobeDecoder CSV cells from an edge's source_record locator.

EdgeMech review coverage, 2026-12-11. Inputs are the retained ZIP, the
sha256:<member digest>#record=<one-based data record> locator, and column names.
Output is JSON containing just the selected cells and their source coordinates.
"""

import argparse
import csv
import hashlib
import io
import json
import re
from itertools import islice
from zipfile import ZipFile


def project(archive, locator, columns):
    match = re.fullmatch(r"sha256:([0-9a-f]{64})#record=([1-9][0-9]*)", locator)
    if not match or not columns or len(set(columns)) != len(columns):
        raise ValueError("Expected a source_record locator and distinct column names")
    expected_digest, position = match.groups()
    position = int(position)
    with ZipFile(archive) as zipped:
        if zipped.namelist().count("database.csv") != 1:
            raise ValueError("Expected one database.csv member")
        raw = zipped.read("database.csv")
    if hashlib.sha256(raw).hexdigest() != expected_digest:
        raise ValueError("Source member differs from the released locator")

    # The producer preserves undecodable input bytes while reading CSV text.
    with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8", errors="surrogateescape", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader, [])
        if len(set(header)) != len(header) or not set(columns).issubset(header):
            raise ValueError("Missing source column or ambiguous CSV header")
        # The producer numbers DictReader data records, which skip blank lines.
        records = (record for record in reader if record)
        row = next(islice(records, position - 1, position), None)
        if row is None or len(row) != len(header):
            raise ValueError("The selected CSV record is missing or has the wrong width")
        fields = dict(zip(header, row, strict=True))
    return {"source_record": locator, "member": "database.csv",
            "cells": {column: fields[column] for column in columns}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--source-record", required=True)
    parser.add_argument("--column", required=True, action="append")
    args = parser.parse_args()
    print(json.dumps(project(args.archive, args.source_record, args.column), indent=2))


if __name__ == "__main__":
    main()
