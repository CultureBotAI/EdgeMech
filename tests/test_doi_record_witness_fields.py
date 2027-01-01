"""Check selected-edge identity and same-record bibliographic alternatives."""

import sqlite3
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"


def match(db, target=None):
    statement = ""
    for line in (
        (SCRIPTS / "match_doi_record_witness_fields_20261212.sql").read_text().splitlines(True)
    ):
        statement += line
        if sqlite3.complete_statement(statement):
            result = db.execute(statement, {"target": target})
            statement = ""
    return [dict(row) for row in result]


@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as connection:
        connection.row_factory = sqlite3.Row
        connection.executescript("""
            ATTACH ':memory:' AS comp;
            CREATE TABLE originals(ordinal INTEGER PRIMARY KEY, occurrence_id, row_sha256);
            CREATE TABLE lookup(ordinal INTEGER, doi, family, qualification, sole_or_all INTEGER,
                                occurrence_id, row_sha256);
            CREATE TABLE comp.originals(ordinal INTEGER PRIMARY KEY,record_index INTEGER,occurrence_id,row_sha256);
            CREATE TABLE comp.works(ordinal INTEGER, doi, support, witnesses);
            CREATE TEMP TABLE roster(doi, bacdive_id, raw_record_index, route, physical_ordinal,
                                     occurrence_id,row_sha256);
            CREATE TEMP TABLE catalogue(ordinal TEXT,doi,attribution,occurrence_id,row_sha256);
            CREATE TEMP TABLE work_records(doi TEXT,bacdive_id TEXT,raw_record_index TEXT);
            INSERT INTO work_records VALUES('a','1','0'),('b','1','0'),('c','2','1');
            INSERT INTO roster VALUES('a','1','0','required_record','1','occ1','hash1'),
                ('b','1','0','required_record','1','occ1','hash1'),
                ('c','2','1','required_record','5','occ5','hash5');
            INSERT INTO catalogue VALUES('5','c','unique_source_field','occ5','hash5');
            INSERT INTO originals VALUES(1,'occ1','hash1'),(2,'occ2','hash2'),
                (3,'occ3','hash3'),(4,'occ4','hash4');
            INSERT INTO comp.originals VALUES(1,0,'occ1','hash1'),(2,0,'occ2','hash2'),
                (3,0,'occ3','hash3'),(4,1,'occ4','hash4');
            INSERT INTO comp.works VALUES(1,'a','matched_some_alternative_positions','{}'),
                (2,'a','matched_unique_position','{}'),
                (3,'a','direct_field','{"position_extent":"single_matching_field"}'),
                (4,'b','matched_unique_position','{}');
            INSERT INTO lookup
                SELECT o.ordinal,w.doi,'nonliteral DOI',coalesce(json_extract(w.witnesses,'$.position_extent'),w.support),
                       w.support <> 'matched_some_alternative_positions',o.occurrence_id,o.row_sha256
                FROM comp.works w JOIN comp.originals o USING(ordinal);
        """)
        yield connection


def test_keeps_the_same_doi_and_record_and_checks_exact_position(db):
    a, b, c = match(db)
    assert (a["exact_sole_or_all"], a["alternative_ordinal"]) == (0, 3)
    assert a["alternative_qualification"] == "single_matching_field"
    assert b["exact_source"] is None and b["alternative_ordinal"] is None
    assert (c["exact_source"], c["exact_sole_or_all"]) == ("catalogue level one", 1)


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE roster SET row_sha256='wrong' WHERE doi='a'",
        "UPDATE roster SET raw_record_index='1' WHERE doi='b'",
        "UPDATE comp.originals SET record_index=1 WHERE ordinal=1",
        "DELETE FROM work_records WHERE doi='c'",
        "UPDATE comp.originals SET occurrence_id='wrong' WHERE ordinal=3",
        "UPDATE catalogue SET attribution='unrecognized'",
        "INSERT INTO originals VALUES(5,'occ5','hash5')",
    ],
)
def test_refuses_inconsistent_or_overlapping_evidence(db, change):
    db.execute(change)
    with pytest.raises(sqlite3.IntegrityError):
        match(db)


def test_one_doi_pilot_uses_full_comparison_path(db):
    assert [row["alternative_ordinal"] for row in match(db, "a")] == [3]
