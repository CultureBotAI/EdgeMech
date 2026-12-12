"""An original can have several locator roles and several works on the same record."""

import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from group_bacdive_record_body_coverage_20261212 import query  # noqa: E402


def test_duplicate_locators_and_database_only_records():
    with duckdb.connect() as db:
        db.execute("CREATE TABLE bridge(row_number INT, bacdive_id INT)")
        db.execute("INSERT INTO bridge VALUES (1,11),(1,11),(2,11),(3,12),(4,13)")
        db.execute(
            "CREATE TABLE release(row_number INT, primary_knowledge_source TEXT, predicate TEXT)"
        )
        db.execute("INSERT INTO release VALUES (1,'s','p'),(2,'s','p'),(3,'s','p'),(4,'s','q')")
        db.execute("CREATE TABLE work(id INT, mask INT)")
        db.execute("INSERT INTO work VALUES (11,15),(12,1)")
        db.execute("CREATE TABLE census(ordinal INT)")
        db.execute("INSERT INTO census VALUES (1)")
        result = query(db, False)
    row = result["s", "p"]
    assert row["explicit_record"] == row["record_cites_work"] == row["m1_body"] == 3
    assert row["either_other_body"] == row["m5_body"] == row["outside_census_citing_work"] == 2
    assert row["outside_census_m5_other_body"] == row["outside_census_either_other_body"] == 1
    assert result["s", "q"]["explicit_record"] == 1
    assert result["s", "q"]["record_cites_work"] == 0
