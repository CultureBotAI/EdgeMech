"""Check citation-owner and saved-pilot boundaries for the frozen 777-case comparison."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))

from check_remaining_direct_citations_777 import family_reference_counts, numbered, run


def test_reference_cardinality_is_independent_of_doi_count():
    references = [
        {"field": "/1/a", "item": "/1/Reference/0", "typed_keys": []},
        {"field": "/1/b", "item": "/1/Reference/1", "typed_keys": ["10.1000/a", "10.1000/b"]},
    ]
    assert family_reference_counts([{"field_references": references}]) == {
        "bactotraits_individual_field_item_references": 2,
        "bactotraits_field_item_references_with_doi": 1,
        "bactotraits_field_item_references_without_doi": 1,
        "bactotraits_individual_field_item_doi_links": 2,
    }


def test_numbered_owner_is_separate_from_work_spelling():
    record = {
        "field": {"@ref": 9, "value": "archived"},
        "Reference": [{"@id": 9, "doi/url": "10.1000/Mixed", "pubmed": 123}],
    }
    assert numbered(record, "/11/field/value", "/11/Reference/0", "9", "10.1000/mixed") == (
        "10.1000/Mixed",
        "123",
    )
    with pytest.raises(ValueError, match="owner differs"):
        numbered(record, "/11/field/value", "/11/Reference/0", 7, "10.1000/mixed")
    with pytest.raises(ValueError, match="Owner and item"):
        numbered(record, "/11/field/value", "/12/Reference/0", 9, "10.1000/mixed")


def test_pilot_hash_checked_before_full_sources(tmp_path):
    (tmp_path / "pilot.tsv").write_bytes(b"forged unrelated control")
    with pytest.raises(ValueError, match="Changed evidence: pilot.tsv"):
        run(tmp_path / "unused", tmp_path / "unused_raw", tmp_path, True)
