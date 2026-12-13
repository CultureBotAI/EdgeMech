"""Check literal predicate filtering and physical DOI coverage units."""

from pathlib import Path

import duckdb
import pytest

SQL = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/count_bacdive_non_subclass_work_20261213.sql"
).read_text()


@pytest.fixture
def database():
    db = duckdb.connect()
    db.execute("""
        CREATE TABLE work_keys(doi VARCHAR, eligible_originals INT, enrolled INT);
        INSERT INTO work_keys VALUES ('a',2,1),('b',3,2),('c',1,1),('empty',0,0);
        CREATE TABLE work_record(doi VARCHAR, bacdive_id INT, eligible_originals INT, enrolled INT);
        INSERT INTO work_record VALUES ('a',11,2,1),('b',11,2,1),('b',22,1,1),('c',22,1,1);
        CREATE TABLE bridge(bacdive_id INT, ordinal INT, occurrence_id VARCHAR);
        INSERT INTO bridge VALUES (11,1,'one'),(11,1,'one'),(11,2,'two'),(22,3,'three');
        CREATE TABLE census(ordinal INT, occurrence_id VARCHAR);
        INSERT INTO census VALUES (1,'one'),(3,'three');
        CREATE TABLE excluded(ordinal INT);
        INSERT INTO excluded VALUES (3);
    """)
    yield db
    db.close()


def test_repeated_locators_shared_record_and_fully_excluded_key(database):
    database.execute(SQL)
    assert database.execute("SELECT * FROM by_work ORDER BY doi").fetchall() == [
        ("a", 1, 1, 2, 2, 1, 1),
        ("b", 2, 1, 3, 2, 2, 1),
        ("c", 1, 0, 1, 0, 1, 0),
        ("empty", 0, 0, 0, 0, 0, 0),
    ]
    assert database.execute("SELECT * FROM physical_counts").fetchone() == (3, 3, 3, 2, 2, 1)


@pytest.mark.parametrize(
    "change",
    [
        "INSERT INTO bridge VALUES (22,2,'two')",
        "UPDATE census SET ordinal=4 WHERE ordinal=1",
        "UPDATE census SET occurrence_id='other' WHERE ordinal=1",
        "INSERT INTO excluded VALUES (3)",
        "INSERT INTO work_record VALUES ('b',11,2,1)",
        "INSERT INTO work_record VALUES ('empty',33,0,0)",
        "UPDATE work_record SET eligible_originals=1 WHERE doi='a'",
        "UPDATE work_keys SET eligible_originals=2 WHERE doi='b'",
    ],
)
def test_inconsistent_operands_raise(database, change):
    database.execute(change)
    with pytest.raises(duckdb.Error):
        database.execute(SQL)
