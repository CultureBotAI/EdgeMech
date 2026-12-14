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
        if selected == TABLES:
            for name in ("prior", "later"):
                present = {
                    row[0]
                    for row in db.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_catalog=? AND table_type='BASE TABLE' AND table_schema='main'",
                        [name],
                    ).fetchall()
                }
                if present != set(TABLES):
                    raise ValueError(f"Unexpected table inventory for {name}: {sorted(present)}")
        for table in selected:
            columns = db.execute(
                "SELECT table_catalog, column_name, data_type FROM information_schema.columns "
                "WHERE table_name=? AND table_schema='main' AND table_catalog IN ('prior','later') "
                "ORDER BY ordinal_position",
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
                for name in ("prior", "later"):
                    invalid = db.execute(
                        f"SELECT count(*) != count(DISTINCT ordinal) OR count(*) != count(status) "
                        f"FROM {name}.ordinal_status"
                    ).fetchone()[0]
                    if invalid:
                        raise ValueError(
                            f"{name} has a duplicate ordinal or missing ordinal/status"
                        )
                result = db.execute("""
                    SELECT coalesce(p.ordinal,n.ordinal),p.status,n.status
                    FROM prior.ordinal_status p FULL OUTER JOIN later.ordinal_status n USING(ordinal)
                    WHERE p.status IS DISTINCT FROM n.status ORDER BY 1
                """).fetchall()
                for row in result:
                    print("status_change", *row, sep="\t")
                counts = [sum(row[i] is not None for row in result) for i in (1, 2)]
            else:
                counts = []
                for left, right in (("prior", "later"), ("later", "prior")):
                    delta = f"SELECT * FROM {left}.{table} EXCEPT ALL SELECT * FROM {right}.{table}"
                    counts.append(db.execute(f"SELECT count(*) FROM ({delta})").fetchone()[0])
                    if table in ("build_info", "input_digests"):
                        for row in db.execute(f"SELECT * FROM ({delta}) ORDER BY ALL").fetchall():
                            print("change", table, left, *row, sep="\t")
            print("table", table, "schema_equal", *sizes, *counts, sep="\t", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--table", choices=TABLES)
    args = parser.parse_args()
    compare(args.previous, args.current, (args.table,) if args.table else TABLES)
