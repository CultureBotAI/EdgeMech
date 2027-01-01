"""Validate supplemental DOI candidate expansion on a small record plan."""

from pathlib import Path

import duckdb
import pytest

QUERY = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/list_supplemental_record_candidates_20261212.sql"
).read_text()


@pytest.fixture
def db():
    with duckdb.connect(":memory:") as conn:
        conn.execute("""
            CREATE TABLE prior_plan AS
              SELECT 'all_literal' AS scope, 'test/work' AS doi, 1 AS bacdive_id,
                     'supplemental_record' AS route, 11 AS record_witness_ordinal,
                     'occ1' AS record_witness_occurrence_id, 'row1' AS record_witness_row_sha256;
            CREATE TABLE record_witnesses AS
              SELECT i AS bacdive_id, i AS record_index, 10+i AS release_ordinal,
                     'occ' || i AS occurrence_id, 'row' || i AS row_sha256,
                     'subject' AS locator_role, 0 AS locator_token_index,
                     'record/' || i AS locator_token, 0 AS locator_start_char, 8 AS locator_end_char
              FROM range(1,3) AS ids(i);
            CREATE TABLE release_locators AS
              SELECT release_ordinal AS row_number, occurrence_id, bacdive_id, locator_role
              FROM record_witnesses;
            CREATE TABLE native_mentions AS
              SELECT w.*, 'test/work' AS normalized_doi, position.role
              FROM record_witnesses w
              CROSS JOIN (VALUES ('reference_doi'), ('bibliography_doi')) AS position(role);
            CREATE TABLE case_records(bacdive_id INTEGER);
            CREATE MACRO pilot_doi() AS NULL::VARCHAR;
        """)
        yield conn


def test_returns_prior_and_alternative_records_once(db):
    assert db.execute(QUERY).fetchall() == [
        ("all_literal", "test/work", 1),
        ("all_literal", "test/work", 2),
    ]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("DELETE FROM release_locators WHERE bacdive_id = 2", "release locator"),
        ("UPDATE record_witnesses SET locator_token_index = 9 WHERE bacdive_id = 2", "witness"),
        ("UPDATE prior_plan SET record_witness_row_sha256 = 'other'", "Prior selected record"),
        ("INSERT INTO case_records VALUES (2)", "census or required record"),
    ],
)
def test_rejects_unverified_alternatives_and_invalid_baseline(db, change, expected):
    db.execute(change)
    with pytest.raises(duckdb.Error, match=expected):
        db.execute(QUERY)


@pytest.mark.parametrize("conflict", ["in_census", "required_record"])
def test_rejects_second_classification_on_another_record(db, conflict):
    db.execute(
        """INSERT INTO prior_plan SELECT scope, doi, 3, ?, 13, 'occ3', 'row3' FROM prior_plan""",
        [conflict],
    )
    with pytest.raises(duckdb.Error, match="Conflicting prior routes"):
        db.execute(QUERY)
