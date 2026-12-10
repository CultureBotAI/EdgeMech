"""Check the direct-witness lookup's raw field pointers and DOI identity counts."""

import importlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("lookup_reached_bacdive_doi_20261210")


def test_field_ref_points_back_to_owner_and_keeps_whole_citation_item(reader):
    catalog = importlib.import_module("catalog_bacdive_dois_20261209")
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(catalog.SCHEMA)
        catalog.insert_record(
            db,
            0,
            {
                "General": {"BacDive-ID": 1},
                "Reference": [{"@id": 12, "doi/url": "10.1234/native"}, {"@id": "012"}],
                "fields": [{"@ref": 12}, {"@ref": 12}],
            },
        )
        catalog.insert_record(
            db,
            1,
            {
                "General": {"BacDive-ID": 2},
                "Reference": {"@id": 12, "doi/url": "10.1234/native"},
            },
        )
        mention = {
            "role": "reference_doi",
            "record_index": 0,
            "reference_id": "12",
            "reference_pointer": "/0/Reference/0",
        }
        result = reader.field_links(db, mention)
        assert result["field_status"] == "ambiguous_field_link"
        assert result["reference_item_candidates"] == ["/0/Reference/0", "/0/Reference/1"]
        assert result["field_links"] == [
            {"owner_pointer": "/0/fields/0", "field_ref_pointer": "/0/fields/0/@ref"},
            {"owner_pointer": "/0/fields/1", "field_ref_pointer": "/0/fields/1/@ref"},
        ]
        mention.update(record_index=1, reference_pointer="/1/Reference")
        assert reader.field_links(db, mention)["field_status"] == "unlinked_reference"
        assert reader.field_links(db, {"role": "bibliography_doi"}) == {
            "field_status": "bibliography",
            "field_links": [],
        }
        with pytest.raises(ValueError, match="exact reference-item pointer"):
            reader.field_links(db, dict(mention, reference_pointer="/0/Reference/0"))


def test_identity_and_occurrence_multiplicity(reader):
    counts = {"a": {"bibliography": 4, "unique_field_link": 2}, "b": {"unlinked_reference": 1}}
    ids = {
        "a": {
            "identification": "med_exact",
            "typed_mentions": {"reference_doi": 2, "bibliography_doi": 4},
        },
        "b": {
            "identification": "med_no_exact_doi_confirmation",
            "typed_mentions": {"reference_doi": 1, "bibliography_doi": 0},
        },
    }
    assert reader.count_crossings(counts, ids, {"b": "posted-content"}) == [
        dict(
            raw_roles="bibliography+unique_field_link",
            identity_basis="med_exact",
            registry_type=None,
            distinct_keys=1,
        ),
        dict(
            raw_roles="unlinked_reference",
            identity_basis="med_no_exact_doi_confirmation",
            registry_type="posted-content",
            distinct_keys=1,
        ),
    ]
    with pytest.raises(ValueError, match="rosters differ"):
        reader.count_crossings(counts, {"a": ids["a"]}, {})
    ids["a"]["typed_mentions"] = {"reference_doi": 4, "bibliography_doi": 2}
    with pytest.raises(ValueError, match="multiplicities differ"):
        reader.count_crossings(counts, ids, {})
