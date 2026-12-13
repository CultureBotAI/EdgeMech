"""Compare published record/work counts with a separate physical join, 2026-12-13.

Inputs: typed positions, physical ledger, frozen bridge and the two emitted
tables. Print one JSON readback and exit nonzero on any unmatched row.
"""

import argparse
import json
from pathlib import Path

import duckdb


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("positions", "ledger", "bridge", "works", "records"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    with duckdb.connect() as db:
        for name, path in vars(args).items():
            db.execute(f"SET VARIABLE {name}_path = ?", [str(path.resolve(strict=True))])
        db.execute(Path(__file__).with_suffix(".sql").read_text())
        result = dict(zip((d[0] for d in db.description), db.fetchone(), strict=True))
    print(json.dumps(result, indent=2))
    return int(not result["doi_keys"] or not result["doi_record_pairs"] or any(
        result[key] for key in ("missing_works", "extra_works", "missing_records", "extra_records")
    ))


if __name__ == "__main__":
    raise SystemExit(main())
