"""Check role-preserving portable record selection and the residual graph guard."""

from pathlib import Path

import duckdb
import pytest

QUERY = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/portable_record_cover_witnesses_20261212.sql"
).read_text()


@pytest.fixture
def db():
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE edges AS SELECT * FROM (VALUES
                ('A', 1, 11, 'reference_doi'), ('A', 2, 12, 'bibliography_doi'),
                ('B', 2, 12, 'record_pmid_only_bibliography'),
                ('C', 3, 13, 'reference_doi'), ('C', 4, 14, 'bibliography_doi')
            ) AS e(doi, record_id, raw_record_index, source_roles);
            CREATE TABLE works AS SELECT doi, count(*) AS bacdive_records FROM edges GROUP BY doi;
            CREATE TABLE case_records AS SELECT 1 AS bacdive_id, 100 AS ordinal,
                'case-100' AS occurrence_id, repeat('b',64) AS row_sha256;
            CREATE TABLE required AS SELECT 'after_census' AS mode, 2 AS record_id;
            CREATE TABLE solver_graph AS SELECT doi, record_id FROM edges WHERE doi='C';
            CREATE TABLE remainder AS SELECT 'after_census' AS mode, * FROM solver_graph;
            CREATE TABLE solution AS SELECT 'C' AS doi, 4 AS record_id;
            CREATE TABLE requested_keys AS SELECT doi FROM works;
            CREATE TABLE record_witnesses AS SELECT DISTINCT record_id AS bacdive_id,
                   raw_record_index AS record_index, record_id+50 AS release_ordinal,
                   'w-' || record_id AS occurrence_id, repeat('a',64) AS row_sha256 FROM edges;
            CREATE TABLE bridge AS SELECT bacdive_id, release_ordinal AS row_number, occurrence_id
                   FROM record_witnesses UNION ALL SELECT bacdive_id, ordinal, occurrence_id FROM case_records;
        """)
        yield connection


def test_credits_existing_and_uses_solver_record_for_residual(db):
    db.execute(QUERY).fetchall()
    assert db.sql("""
        SELECT doi, route, bacdive_id, occurrence_id, source_roles FROM selected_cover ORDER BY doi
    """).fetchall() == [
        ("A", "in_census", 1, "case-100", "reference_doi"),
        ("B", "required_record", 2, "w-2", "record_pmid_only_bibliography"),
        ("C", "supplemental_record", 4, "w-4", "bibliography_doi"),
    ]


@pytest.mark.parametrize(
    "modify,error",
    [
        ("DELETE FROM solver_graph WHERE record_id=3", "Residual graph"),
        ("UPDATE solution SET record_id=2", "Residual graph"),
        ("INSERT INTO solution SELECT * FROM solution", "Residual graph"),
        ("INSERT INTO required VALUES ('after_census', 3)", "Exported solver witness"),
        ("INSERT INTO required VALUES ('after_census', 4)", "Exported solver witness"),
        ("UPDATE record_witnesses SET record_index=999 WHERE bacdive_id=1", "record identity"),
        ("DELETE FROM bridge WHERE row_number=100", "physical witness"),
    ],
)
def test_rejects_stale_identifiers_or_missing_physical_link(db, modify, error):
    db.execute(modify)
    with pytest.raises(duckdb.Error, match=error):
        db.execute(QUERY)
