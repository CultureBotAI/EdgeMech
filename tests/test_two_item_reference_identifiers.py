"""Regress the native field presence distinction in #1433."""

from pathlib import Path

import duckdb


def test_absent_field_differs_from_present_null():
    query = (
        Path(__file__).resolve().parents[1]
        / "scripts/adhoc/compare_two_item_reference_identifiers_20261212.sql"
    ).read_text()
    with duckdb.connect() as db:
        db.execute("""
            CREATE VIEW owners AS SELECT 1 AS ordinal, '10.1234/example' AS doi,
                [{'item':'/0/Reference/0','ref':'11'},
                 {'item':'/0/Reference/1','ref':'12'}] AS matched
        """)
        db.execute("""
            CREATE VIEW native AS SELECT '{"Reference":[
                {"@id":11,"absent_on_b":null,"present_on_both":null},
                {"@id":12,"absent_on_a":null,"present_on_both":null}
            ]}'::JSON AS json
        """)
        result = db.execute(query)
        row = dict(zip((c[0] for c in result.description), result.fetchone(), strict=True))
    assert row["references_verified"]
    assert row["unequal_fields"] == ["@id", "absent_on_a", "absent_on_b"]
