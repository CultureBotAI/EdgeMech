"""Check the single-record native DOI export on small, typed source tables."""
from pathlib import Path

import duckdb
import pytest

QUERY = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/single_record_bacdive_doi_targets_20261212.sql"
).read_text()
SUMMARY = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/summarize_single_record_bacdive_doi_targets_20261212.sql"
).read_text()


@pytest.fixture
def db():
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE native_mentions(
                normalized_doi VARCHAR, bacdive_id BIGINT, role VARCHAR,
                release_ordinal BIGINT, occurrence_id VARCHAR, row_sha256 VARCHAR
            );
            CREATE TABLE case_records(bacdive_id BIGINT, role VARCHAR);
            CREATE TABLE straininfo_keys(doi VARCHAR);
        """)
        yield connection


def test_distinguishes_records_positions_resource_and_coverage(db):
    db.execute("""
        INSERT INTO native_mentions VALUES
          ('a', 20, 'reference_doi', 5, 'o5', 'h5'),
          ('a', 20, 'bibliography_doi', 5, 'o5', 'h5'),
          ('b', 20, 'reference_doi', 5, 'o5', 'h5'),
          ('b', 21, 'bibliography_doi', 6, 'o6', 'h6'),
          ('c', 21, 'reference_doi', 6, 'o6', 'h6'),
          ('d', 22, 'bibliography_doi', 7, 'o7', 'h7');
        INSERT INTO case_records VALUES
          (20, 'historical_only'), (20, 'authored_and_historical'), (21, 'reported_only');
        INSERT INTO straininfo_keys VALUES ('a'), ('a');
    """)
    assert db.execute(QUERY).fetchall() == [
        ("a", 20, "straininfo_dataset", "authored", 1, 1, 5, "o5", "h5"),
        ("c", 21, "other_literal", "other_documented", 1, 0, 6, "o6", "h6"),
        ("d", 22, "other_literal", "outside_census", 0, 1, 7, "o7", "h7"),
    ]


@pytest.mark.parametrize(
    ("second", "message"),
    [
        (("k", None, "reference_doi", 4, "o4", "h4"), "identity"),
        ((None, 10, "reference_doi", 4, "o4", "h4"), "identity"),
        (("k", 10, "reference_doi", 4, "o4", "other"), "witness"),
        (("k", 10, "record_version", 4, "o4", "h4"), "citation"),
    ],
)
def test_rejects_ambiguous_input_for_single_record(db, second, message):
    db.execute("INSERT INTO native_mentions VALUES ('k',10,'reference_doi',4,'o4','h4')")
    db.execute("INSERT INTO native_mentions VALUES (?,?,?,?,?,?)", second)
    with pytest.raises(duckdb.Error, match=message):
        db.execute(QUERY).fetchall()


def test_scope_uses_its_own_required_record_set(db):
    db.execute("""
        INSERT INTO native_mentions VALUES
          ('other', 10, 'reference_doi', 1, 'o1', 'h1'),
          ('dataset', 11, 'reference_doi', 2, 'o2', 'h2'),
          ('shared', 11, 'bibliography_doi', 2, 'o2', 'h2'),
          ('shared', 12, 'bibliography_doi', 3, 'o3', 'h3'),
          ('read', 13, 'bibliography_doi', 4, 'o4', 'h4');
        INSERT INTO case_records VALUES (13, 'historical_only');
        INSERT INTO straininfo_keys VALUES ('dataset');
    """)
    db.execute("CREATE TEMP TABLE single_record_targets AS " + QUERY)
    assert db.execute(SUMMARY).fetchall() == [
        ("all_literal", 4, 1, 2, 2, 3, 0, 0),
        ("excluding_straininfo", 3, 1, 1, 1, 1, 1, 1),
    ]
    assert db.execute("""
        SELECT scope, bacdive_id, route FROM doi_record_plan
        WHERE doi = 'shared' ORDER BY scope
    """).fetchall() == [
        ("all_literal", 11, "required_record"),
        ("excluding_straininfo", 11, "supplemental_record"),
    ]


def test_invalid_shared_key_rejected_by_both_queries(db):
    db.execute("""
        INSERT INTO native_mentions VALUES ('good', 10, 'reference_doi', 1, 'o1', 'h1');
    """)
    db.execute("CREATE TEMP TABLE single_record_targets AS " + QUERY)
    db.execute("""
        INSERT INTO native_mentions VALUES
            ('bad', 10, 'record_version', 1, 'o1', 'h1'),
            ('bad', 11, 'record_version', 2, 'o2', 'h2');
    """)
    for query in [QUERY, SUMMARY]:
        with pytest.raises(duckdb.Error, match="Invalid citation role"):
            db.execute(query).fetchall()


def test_record_witness_applies_across_distinct_doi_keys(db):
    db.execute("""
        INSERT INTO native_mentions VALUES
            ('a', 7, 'reference_doi', 5, 'o5', 'h5'),
            ('b', 7, 'bibliography_doi', 88, 'o88', 'h88');
    """)
    with pytest.raises(duckdb.Error, match="witness"):
        db.execute(QUERY).fetchall()
