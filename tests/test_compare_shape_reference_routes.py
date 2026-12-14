"""Distinct owners, missing alternatives, literal spellings and physical identity."""

import gzip
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import compare_shape_physical_doi_pairs as physical
from compare_shape_reference_routes import routes, tags


def test_keyword_forms_keep_their_limits():
    bare = {"rod-shaped": "shape", "oval": "other"}
    assert [
        t["kind"]
        for t in tags({"keywords": ["rod-shaped", "Rod Shaped", "oval"]}, 7, "shape", bare)
    ] == ["literal_list", "normalized_list_candidate"]
    assert tags({"keywords": "rod-shaped"}, 7, "shape", bare)[0]["kind"] == "scalar_candidate"
    assert tags({}, 7, "shape", bare) == []


def test_keyword_catalogue_and_structured_article_have_distinct_owners():
    row = {
        "bacdive_id": 7,
        "object": "shape",
        "row_number": 5,
        "row_sha256": "row",
        "occurrence_id": "occ",
        "producer_rows": [],
        "matching_field_observations": [
            {
                "field_pointer": "/0/Morphology/cell morphology/cell shape",
                "raw_shape": "rod-shaped",
                "reference_links": [
                    {
                        "resolution": "unique",
                        "entries": [
                            {
                                "doi_occurrences": [
                                    {"role": "reference_doi", "normalized_doi": "10.1/example"}
                                ]
                            }
                        ],
                    }
                ],
            }
        ],
    }
    rec = {
        "General": {"BacDive-ID": 7, "keywords": ["rod-shaped"], "@ref": 1},
        "Morphology": {"cell morphology": {"cell shape": "rod-shaped", "@ref": 2}},
        "Reference": [{"@id": 1, "doi/url": "https://example.org/catalogue"}],
    }
    with sqlite3.connect(":memory:") as db:
        db.execute(
            "create table doi_occurrences(reference_pointer, reference_id, pointer, role, "
            "raw_token, normalized_doi,start_char,end_char,record_index)"
        )
        aliases = {"rod-shaped": "shape"}
        result = routes(row, rec, 0, db, aliases, aliases)
        assert result["route"] == "dual" and result["literal_status"] == "partial_one"
        assert result["common_literal_keys"] == []
        assert (
            result["general_numbered_links"][0]["entries"][0]["reference_pointer"]
            == "/0/Reference/0"
        )
        rec["General"]["keywords"] = []
        assert routes(row, rec, 0, db, aliases, aliases)["literal_status"] == "common_one"


def test_physical_alternatives_and_no_partial_output(tmp_path, monkeypatch):
    dbpath = tmp_path / "lookup.db"
    with duckdb.connect(str(dbpath)) as db:
        db.execute("create table build_info as select null::bigint as pilot_ordinal")
        db.execute("create table ordinal_status as select 42 as ordinal, 3 as status")
        db.execute("create table record_locators as select 42 as ordinal, 'occ' as occurrence_id")
        db.execute(
            "create table field_citations(ordinal bigint, occurrence_id varchar, row_sha256 varchar, "
            "literal_doi varchar, indexed_work varchar)"
        )
    row = {
        "row_number": 42,
        "occurrence_id": "occ",
        "row_sha256": "h",
        "links": [
            {"literal_doi": key, "field_reference_paths": 1, "status": "med_exact"}
            for key in ["a", "b"]
        ],
    }
    source = tmp_path / "shape.gz"

    def persist():
        source.write_bytes(gzip.compress(json.dumps({"rows": [row]}).encode()))
        monkeypatch.setattr(physical, "SOURCE", hashlib.sha256(source.read_bytes()).hexdigest())

    out = tmp_path / "out.tsv"
    pin = physical.file_sha(dbpath)
    row["occurrence_id"] = "wrong"
    persist()
    with pytest.raises(ValueError, match="eligible physical"):
        physical.compare(source, dbpath, pin, out, 42)
    assert not out.exists()
    row["occurrence_id"] = "occ"
    persist()
    assert physical.compare(source, dbpath, pin, out, 42)[0] == {
        "structured_keys": 2,
        "keys_in_both": 0,
        "lookup_only_keys": 0,
        "originals": 1,
    }
    assert len(out.read_text().splitlines()) == 3
    with pytest.raises(FileExistsError):
        physical.compare(source, dbpath, pin, out, 42)
