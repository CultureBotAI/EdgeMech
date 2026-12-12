"""Export Task160 native citation position counts for EdgeMech review coverage, 2026-12-12.

Run in the dated private evidence root. Run with --pilot and reopen its gzip before
using --verified-pilot FILE for the full table. Both modes read verified private
copies of the census, record bridge and literal mentions through the sibling SQL.
"""

import argparse
import csv
import gzip
import hashlib
import io
import shutil
import tempfile
from pathlib import Path

import duckdb
from prepare_bacdive_citation_20261208 import save_once

CONTROL = "10.1099/00207713-29-4-273"
PILOT_SHA256 = "7191b76df7467b1657d7e7de696e68c52a05e6d8778bb3fff77c3ca4a031d8a1"
INPUTS = {
    "census_file": ("task160-census-276-20261212/handoff/exact-767.tsv",
                    "93834cda8355d650a6bd349b7e5b477bba0d1d5862f5bfd880b36e645aa1f902"),
    "locator_file": ("bridge-full/locators.parquet",
                     "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b"),
    "mention_file": ("all-bacdive-doi-locators/full/mentions.parquet",
                     "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa"),
}
SQL = Path(__file__).with_name("count_census_record_citation_positions_20261212.sql")


def tsv_bytes(columns, rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return output.getvalue().encode()


def stage_inputs(connection, private):
    """Bind DuckDB only to the copies whose bytes passed the frozen checksums."""
    for variable, (source, expected) in INPUTS.items():
        snapshot = private / Path(source).name
        shutil.copyfile(source, snapshot)
        with snapshot.open("rb") as saved:
            if hashlib.file_digest(saved, "sha256").hexdigest() != expected:
                raise ValueError(f"Task160 citation input checksum mismatch: {source}")
        connection.execute(f"SET VARIABLE {variable} = ?", [str(snapshot)])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    # Both native references to this control work are on authored records
    # (BacDive 2352 and 2354). Reopen the actual pilot before reading the batch.
    expected_control = (CONTROL, "reference_doi", 2, 2, 0, 0, 0, 0)
    if args.verified_pilot:
        saved_pilot = gzip.decompress(args.verified_pilot.read_bytes())
        if hashlib.sha256(saved_pilot).hexdigest() != PILOT_SHA256:
            raise ValueError("Saved pilot checksum mismatch")

    with tempfile.TemporaryDirectory() as private, duckdb.connect() as connection:
        stage_inputs(connection, Path(private))
        if args.pilot:
            connection.execute("SET VARIABLE selected_doi = ?", [CONTROL])
        result = connection.execute(SQL.read_text())
        columns = [field[0] for field in result.description]
        rows = result.fetchall()

    control = [row for row in rows if row[0] == CONTROL]
    if control != [expected_control]:
        raise ValueError("Control does not match the two authored records")
    if hashlib.sha256(tsv_bytes(columns, control)).hexdigest() != PILOT_SHA256:
        raise ValueError("Generated pilot checksum mismatch")
    for row in rows:
        if row[2] != sum(row[3:]):
            raise ValueError(f"Position classes do not partition the native mentions for {row[:2]}")
    if args.verified_pilot:
        if tsv_bytes(columns, control) != saved_pilot:
            raise ValueError("Control rows differ from the saved pilot")
        if len({row[0] for row in rows}) != 84671 or sum(row[2] for row in rows) != 231355:
            raise ValueError("Full result differs from the literal roster")
    save_once(args.output, gzip.compress(tsv_bytes(columns, rows), mtime=0))


if __name__ == "__main__":
    main()
