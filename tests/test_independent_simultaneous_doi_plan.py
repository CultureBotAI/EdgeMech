"""Distinguish already-enrolled restrictions and conflicts between two keys on one record."""

from pathlib import Path

import duckdb
import pytest

SQL = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/replay_simultaneous_doi_plan_20261212.sql"
).read_text()


@pytest.fixture
def db():
    with duckdb.connect() as db:
        db.execute("""
            CREATE TABLE r AS SELECT * FROM (VALUES ('x',1,10,'in_census',100),('a',2,20,'required_record',200),
                ('b',2,20,'required_record',200)) AS t(doi,rid,raw,route,original);
            CREATE TABLE work_records AS SELECT doi,rid AS bacdive_id,raw AS raw_record_index FROM r;
            CREATE TABLE membership AS SELECT 1 rid,100 ordinal,'occ' occurrence_id,'hash' row_sha256,'authored' role;
            CREATE TABLE ledger AS SELECT * EXCLUDE(rid) FROM membership;
            CREATE TABLE positions AS SELECT * FROM (VALUES ('x',101,10),('a',201,20),('b',202,20))
                AS t(doi,ordinal,record_index);
            CREATE TABLE fields AS SELECT ordinal,doi,'source' family FROM positions;
            CREATE TABLE plan_records AS SELECT * FROM (VALUES
                (1,'in_census',1,100,1,0,1),(2,'required_record',2,200,1,0,0),
                (2,'required_record',2,201,0,1,1),(2,'required_record',2,202,0,1,0))
                AS t(record,route,assigned_keys,ordinal,supplied,strong_keys,best);
            CREATE TABLE plan_dois AS SELECT * FROM (VALUES
                ('x',1,'in_census',100,100,0,'',100,0,''),
                ('a',2,'required_record',200,201,1,'source',201,1,'source'),
                ('b',2,'required_record',200,201,0,'',201,0,''))
                AS t(doi,record,route,supplied_ordinal,best_ordinal,best_strong,best_source,
                     with_existing_ordinal,with_existing_strong,with_existing_source);
        """)
        yield db


def test_enrolled_restriction_and_conflicting_keys_reduce_permitted_bound(db):
    db.execute(SQL)
    assert db.execute("""SELECT baseline, independent_key_support, permitted_per_key,
                     maximum_one_per_record, all_existing_plus_one_new, distinct_new_records
                     FROM totals""").fetchone() == (0, 3, 2, 1, 1, 1)


def test_refuses_unattainable_credit_or_a_mismatched_candidate_score(db):
    db.execute("UPDATE plan_records SET strong_keys=2 WHERE ordinal=201")
    with pytest.raises(duckdb.Error, match="Per-record score"):
        db.execute(SQL)


@pytest.mark.parametrize("change", ["DELETE FROM r", "UPDATE r SET route='other' WHERE rid=2"])
def test_refuses_missing_or_unknown_routes(db, change):
    db.execute(change)
    with pytest.raises(duckdb.Error, match="Assignment or frozen membership differs"):
        db.execute(SQL)
