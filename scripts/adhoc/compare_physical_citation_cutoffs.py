"""Compare the prior and current physical-citation DuckDBs as read-only multisets.

Takes two dated databases and optionally one table for a pilot. Prints schema
parity, table sizes, both EXCEPT ALL counts and the actual status/provenance
deltas. For the 2026-12-14 physical lookup audit. No publication or data writes.
"""

import argparse
from pathlib import Path

import duckdb

TABLES = (
    "native_positions",
    "record_locators",
    "unresolved_source_reports",
    "field_citations",
    "ordinal_status",
    "build_info",
    "input_digests",
)


def quoted(path):
    return "'" + str(path.resolve(strict=True)).replace("'", "''") + "'"


def compare(previous, current, selected):
    with duckdb.connect(":memory:", config={"threads": 2}) as db:
        for name, path in (("prior", previous), ("later", current)):
            db.execute(f"ATTACH {quoted(path)} AS {name} (READ_ONLY)")
        for table in selected:
            columns = db.execute(
                "SELECT table_catalog, column_name, data_type FROM information_schema.columns "
                "WHERE table_name=? AND table_catalog IN ('prior','later') ORDER BY ordinal_position",
                [table],
            ).fetchall()
            schemas = {
                name: [(column, dtype) for catalog, column, dtype in columns if catalog == name]
                for name in ("prior", "later")
            }
            if not schemas["prior"] or schemas["prior"] != schemas["later"]:
                raise ValueError(f"Different or missing {table} schema: {schemas}")
            sizes = [
                db.execute(f"SELECT count(*) FROM {name}.{table}").fetchone()[0]
                for name in ("prior", "later")
            ]
            if table == "ordinal_status":
                result = db.execute("""
                    SELECT coalesce(p.ordinal,n.ordinal),p.status,n.status
                    FROM prior.ordinal_status p FULL OUTER JOIN later.ordinal_status n USING(ordinal)
                    WHERE p.status IS DISTINCT FROM n.status ORDER BY 1
                """).fetchall()
                for row in result:
                    print("status_change", *row, sep="\t")
                # Both status tables must have exactly one row for each ordinal.
                for name in ("prior", "later"):
                    if db.execute(
                        f"SELECT count(*)-count(DISTINCT ordinal) FROM {name}.ordinal_status"
                    ).fetchone()[0]:
                        raise ValueError(f"{name} repeats an ordinal")
                counts = [sum(row[i] is not None for row in result) for i in (1, 2)]
            else:
                counts = []
                for left, right in (("prior", "later"), ("later", "prior")):
                    delta = f"SELECT * FROM {left}.{table} EXCEPT ALL SELECT * FROM {right}.{table}"
                    counts.append(db.execute(f"SELECT count(*) FROM ({delta})").fetchone()[0])
                    if table in ("build_info", "input_digests"):
                        for row in db.execute(delta).fetchall():
                            print("change", table, left, *row, sep="\t")
            print("table", table, "schema_equal", *sizes, *counts, sep="\t", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--table", choices=TABLES)
    args = parser.parse_args()
    compare(args.previous, args.current, (args.table,) if args.table else TABLES)
