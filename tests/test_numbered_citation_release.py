"""Validate numbered-citation projections for release replay, #321, 2026-12-12."""

import json
from pathlib import Path

import duckdb
import pytest

QUERY = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/project_numbered_citation_release_20261212.sql"
).read_text()


@pytest.fixture
def db():
    with duckdb.connect(":memory:") as connection:
        connection.execute("""
            CREATE TABLE parameters (doi VARCHAR, item_pointer VARCHAR, reference_id VARCHAR, expected_originals INT);
            INSERT INTO parameters VALUES ('10.1000/a','/2/Reference/1','12',1);
            CREATE TABLE native_item(item_pointer VARCHAR, item JSON);
            CREATE TABLE owner_rows(json JSON);
            CREATE TABLE inventory(row_number INT, occurrence_id VARCHAR, row_sha256 VARCHAR,
                primary_knowledge_source VARCHAR, subject VARCHAR, predicate VARCHAR, object VARCHAR,
                publications VARCHAR);
            INSERT INTO inventory VALUES (7,'occurrence','digest','infores:bacdive','s','p','o','record|doi:10.1000/a');
        """)
        connection.execute(
            "INSERT INTO native_item VALUES (?,?)",
            ["/2/Reference/1", json.dumps({"@id": 12, "doi/url": "10.1000/a", "pubmed": 121})],
        )
        owner = {
            "ordinal": 7,
            "occurrence_id": "occurrence",
            "row_sha256": "digest",
            "doi": "10.1000/a",
            "map_status": "matched_some_alternative_positions",
            "producer_lines": [[18, "producer hash"]],
            "matched": [{"item": "/2/Reference/1", "ref": "12"}] * 2,
        }
        connection.execute("INSERT INTO owner_rows VALUES (?)", [json.dumps(owner)])
        yield connection


def test_preserves_matching_positions_and_paper_id(db):
    cursor = db.execute(QUERY)
    row = dict(zip((d[0] for d in cursor.description), cursor.fetchone(), strict=True))
    assert row["matched_positions"] == 2
    assert row["native_pmid"] == "121"
    assert row["map_status"] == "matched_some_alternative_positions"
    assert row["release_publications"] == "record|doi:10.1000/a"
    assert not cursor.fetchall()


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM owner_rows",
        "INSERT INTO owner_rows SELECT * FROM owner_rows",
        "DELETE FROM parameters",
        "UPDATE inventory SET publications = 'doi:10.1000/ab'",
        "UPDATE inventory SET row_sha256 = 'other'",
        "UPDATE native_item SET item_pointer = '/3/Reference/1'",
        "UPDATE parameters SET reference_id = '13'",
    ],
)
def test_rejects_incomplete_or_conflicting_joins(db, change):
    db.execute(change)
    with pytest.raises(duckdb.Error):
        db.execute(QUERY).fetchall()
