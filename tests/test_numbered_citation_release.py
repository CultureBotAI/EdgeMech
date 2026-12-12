"""Validate numbered-citation projections for release replay, #321, 2026-12-12."""

import hashlib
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
            "candidates": 3,
            "complete_cell_sha256": hashlib.sha256(b"record|doi:10.1000/a").hexdigest(),
            "producer_lines": [[18, "producer hash"]],
            "matched": [
                {"item": "/2/Reference/1", "ref": "12", "position": [2, index, 3]}
                for index in (0, None)
            ],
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
        "UPDATE inventory SET publications = publications || '|unrelated'",
    ],
)
def test_rejects_incomplete_or_conflicting_joins(db, change):
    db.execute(change)
    with pytest.raises(duckdb.Error):
        db.execute(QUERY).fetchall()


@pytest.mark.parametrize(
    "value", ["10.1000/A", "DOI:10.1000/A", "\thttps://dx.doi.org/10.1000/A \n"]
)
def test_accepts_producer_normalized_doi_spelling(db, value):
    db.execute(
        "UPDATE native_item SET item = json_merge_patch(item, ?)", [json.dumps({"doi/url": value})]
    )
    assert len(db.execute(QUERY).fetchall()) == 1


@pytest.mark.parametrize("pubmed", [{"unrelated": 123}, [123], 0, -1, "123x", True])
def test_rejects_malformed_native_pmid(db, pubmed):
    db.execute(
        "UPDATE native_item SET item = json_merge_patch(item, ?)", [json.dumps({"pubmed": pubmed})]
    )
    with pytest.raises(duckdb.Error):
        db.execute(QUERY).fetchall()


def test_preserves_missing_pmid(db):
    db.execute("UPDATE native_item SET item = json_merge_patch(item, '{\"pubmed\":null}')")
    result = db.execute(QUERY)
    assert (
        dict(zip((c[0] for c in result.description), result.fetchone(), strict=True))["native_pmid"]
        is None
    )


@pytest.mark.parametrize("bad", [[2, 0, 3], [2, "0", 4], [2, -1, 4], [2], [2, 3, None], None])
def test_rejects_duplicate_or_malformed_source_positions(db, bad):
    owner = json.loads(db.execute("SELECT json FROM owner_rows").fetchone()[0])
    owner["matched"][1]["position"] = bad
    db.execute("UPDATE owner_rows SET json = ?", [json.dumps(owner)])
    with pytest.raises(duckdb.Error):
        db.execute(QUERY).fetchall()


@pytest.mark.parametrize(
    "changes",
    [
        {"map_status": "unmapped"},
        {"map_status": "matched_unique_position"},
        {"candidates": 2},
        {"candidates": 1},
        {"candidates": "3"},
    ],
)
def test_candidate_count_must_explain_mapping_status(db, changes):
    db.execute("UPDATE owner_rows SET json = json_merge_patch(json, ?)", [json.dumps(changes)])
    with pytest.raises(duckdb.Error):
        db.execute(QUERY).fetchall()


@pytest.mark.parametrize("ordinal", [7.1, "7", True, 0])
def test_rejects_implicitly_coerced_ordinals(db, ordinal):
    db.execute(
        "UPDATE owner_rows SET json = json_merge_patch(json, ?)", [json.dumps({"ordinal": ordinal})]
    )
    with pytest.raises(duckdb.Error):
        db.execute(QUERY).fetchall()


@pytest.mark.parametrize("value", ["true", "1.0", "'1'"])
def test_rejects_nonnumeric_or_fractional_count_types(db, value):
    db.execute("ALTER TABLE parameters RENAME TO saved_parameters")
    db.execute(
        f"CREATE VIEW parameters AS SELECT * REPLACE ({value} AS expected_originals) FROM saved_parameters"
    )
    with pytest.raises(duckdb.Error):
        db.execute(QUERY).fetchall()
