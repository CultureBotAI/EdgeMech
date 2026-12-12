"""Export Task160 native citation position counts for EdgeMech review coverage, 2026-12-12.

Run in the dated private evidence root. The sibling SQL authenticates the census,
record bridge and literal mentions. Run with --pilot and reopen its gzip before
using --verified-pilot FILE for the full table. Both modes use the same query.
"""

import argparse
import csv
import gzip
import io
from pathlib import Path

import duckdb
from prepare_bacdive_citation_20261208 import save_once

CONTROL = "10.1099/00207713-29-4-273"
SQL = Path(__file__).with_name("count_census_record_citation_positions_20261212.sql")


def tsv_bytes(columns, rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return output.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    # Both native references to this control work are on authored records
    # (BacDive 2352 and 2354). Reopen the actual pilot before reading the batch.
    expected_control = (CONTROL, "reference_doi", 2, 2, 0, 0, 0, 0)
    if args.verified_pilot:
        saved_pilot = gzip.decompress(args.verified_pilot.read_bytes())
        pilot_rows = list(csv.reader(io.StringIO(saved_pilot.decode()), delimiter="\t"))
        if pilot_rows[1:] != [[str(value) for value in expected_control]]:
            raise ValueError("Saved pilot lacks the two expected numbered references")

    with duckdb.connect() as connection:
        if args.pilot:
            connection.execute("SET VARIABLE selected_doi = ?", [CONTROL])
        result = connection.execute(SQL.read_text())
        columns = [field[0] for field in result.description]
        rows = result.fetchall()

    control = [row for row in rows if row[0] == CONTROL]
    if control != [expected_control]:
        raise ValueError("Control does not match the two authored records")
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
