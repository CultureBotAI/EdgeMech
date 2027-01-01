"""Export native bibliography reach outside a field-DOI ledger. December 2026.

Inputs are a local physical lookup, field-original TSV and fixed-plan TSV. Outputs are
per-original and per-position Parquet plus scope counts. Run one physical ordinal first.
"""

import argparse
import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path

import duckdb


def checked_inputs(paths, expected):
    actual = {}
    for (role, path), digest in zip(paths.items(), expected, strict=True):
        with path.open("rb") as handle:
            actual[role] = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual[role] != digest:
            raise ValueError(f"checksum mismatch for {role}")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lookup", type=Path, required=True)
    parser.add_argument("--fields", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sha256", nargs=3, metavar=("LOOKUP", "FIELDS", "PLAN"), required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("output directory already exists")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sql = Path(__file__).with_name("compare_native_position_original_membership.sql")
    paths = {"lookup": args.lookup, "fields": args.fields, "plan": args.plan}
    checked_inputs(paths, args.sha256)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temporary:
        stage = Path(temporary) / "output"
        stage.mkdir()
        with duckdb.connect(str(args.lookup), read_only=True) as db:
            db.execute("SET threads=3")
            db.execute("SET memory_limit='2GB'")
            db.execute("SET temp_directory=?", [str(Path(temporary) / "spill")])
            db.execute("SET VARIABLE field_input=?", [str(args.fields.resolve())])
            db.execute("SET VARIABLE plan_input=?", [str(args.plan.resolve())])
            db.execute("SET VARIABLE pilot=?", [args.ordinal])
            db.execute(sql.read_text())
            if args.ordinal is not None and not db.execute("FROM linked LIMIT 1").fetchall():
                raise ValueError("pilot does not reach an eligible native position")
            for view, key in (("original_inventory", "ordinal"), ("positions", "data_line")):
                db.sql(f"FROM {view} ORDER BY {key}").write_parquet(
                    str(stage / f"{view}.parquet"), compression="zstd"
                )
            for view, order in (("memberships", "cohort, disposition"), ("position_coverage", "cohort, route")):
                result = db.execute(f"FROM {view} ORDER BY {order}")
                with (stage / f"{view}.tsv").open("w", newline="") as handle:
                    writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
                    writer.writerow(col[0] for col in result.description)
                    writer.writerows(result.fetchall())
            result = db.execute("""
                SELECT count(DISTINCT ordinal) AS position_originals,
                    count(DISTINCT ordinal) FILTER(WHERE context_only) AS context_only_originals,
                    count(DISTINCT ordinal) FILTER(WHERE NOT context_only) AS field_originals_with_positions,
                    count(DISTINCT bacdive_id) AS eligible_records,
                    (SELECT count(*) FROM positions) AS eligible_positions,
                    (SELECT count(*) FROM original_inventory) AS exported_originals
                FROM linked
            """)
            totals = dict(zip((col[0] for col in result.description), result.fetchall()[0], strict=True))
            if totals["context_only_originals"] != totals["exported_originals"]:
                raise ValueError("multiple membership rows for one physical original")
            (stage / "totals.json").write_text(json.dumps(totals, indent=2) + "\n")
        digests = checked_inputs(paths, args.sha256)
        (stage / "input-sha256.json").write_text(json.dumps(digests, indent=2) + "\n")
        scope = {"mode": "full" if args.ordinal is None else "single_original", "ordinal": args.ordinal}
        (stage / "scope.json").write_text(json.dumps(scope, indent=2) + "\n")
        os.rename(stage, args.out)


if __name__ == "__main__":
    main()
