"""Join frozen BacDive DOI and case tables and export one TSV (coverage PR, 2026-12-13)."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = (
        "physical_census", "public_census", "registered_census", "field_release",
        "record_dois", "record_populations", "locator_bridge",
    )
    for name in inputs:
        parser.add_argument("--" + name.replace("_", "-"), type=Path, required=True)
    parser.add_argument("--pilot-doi")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() in {getattr(args, name).resolve() for name in inputs}:
        parser.error("The output path must differ from each input path")
    query = Path(__file__).with_name("join_bacdive_documented_context_20261213.sql")
    with duckdb.connect() as database, TemporaryDirectory(dir=args.output.parent) as staging:
        for name in inputs:
            database.execute(f"SET VARIABLE {name} = ?", [str(getattr(args, name))])
        database.execute("SET VARIABLE pilot_doi = ?", [args.pilot_doi])
        database.execute(query.read_text(encoding="utf-8"))
        temporary_output = Path(staging) / args.output.name
        database.execute(
            "COPY (SELECT * FROM coverage ORDER BY doi) TO ? "
            "(FORMAT CSV, HEADER, DELIMITER '\\t', QUOTE '')",
            [str(temporary_output)],
        )
        temporary_output.replace(args.output)


if __name__ == "__main__":
    main()
