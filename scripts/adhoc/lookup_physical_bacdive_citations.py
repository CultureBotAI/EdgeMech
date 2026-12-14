"""Look up the source positions and strict field citations for one September ordinal.

Reads the local DuckDB file made by build_physical_citation_lookup.py and prints
a bibliographic JSON record. EdgeMech physical citation lookup, 2026-12-14.
"""

import argparse
import json
from pathlib import Path

import duckdb


def rows(db, query, ordinal):
    result = db.execute(query, [ordinal])
    names = [col[0] for col in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


def lookup(db, ordinal):
    state = db.execute("SELECT status FROM ordinal_status WHERE ordinal=?", [ordinal]).fetchone()
    if state is None:
        raise ValueError("Ordinal is outside this file's release or pilot scope")
    eligible = state[0] & 3 == 3
    return {
        "ordinal": ordinal,
        "review_cutoff": db.execute("SELECT review_cutoff FROM build_info").fetchone()[0],
        "status_byte": state[0],
        "eligible_non_subclass": eligible,
        "record_locators": rows(
            db, "FROM record_locators WHERE ordinal=? ORDER BY bacdive_id", ordinal
        ),
        "record_positions": rows(
            db,
            """
            SELECT bacdive_id,data_line,raw_index,series,pointer,start_char,end_char,native_role,
                   raw_doi_spelling,pmid,registered_series_doi,doi,indexed_work,item_attribution_json
            FROM record_position_context WHERE ordinal=? ORDER BY bacdive_id,data_line
        """,
            ordinal,
        ),
        "field_citations": rows(
            db,
            """
            FROM field_citations WHERE ordinal=? ORDER BY literal_doi
        """,
            ordinal,
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("ordinal", type=int)
    args = parser.parse_args()
    with duckdb.connect(str(args.database), read_only=True) as db:
        print(json.dumps(lookup(db, args.ordinal), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
