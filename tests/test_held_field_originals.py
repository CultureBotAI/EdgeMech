"""Exercise the private held-field incidence enumeration on small physical fixtures."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import enumerate_held_field_originals_20261211 as reader  # noqa: E402


def test_physical_census_and_skip_are_separate(monkeypatch):
    row = {"ordinal": 45, "occurrence_id": "a", "row_sha256": "b"}
    key = "10.example/control"
    held = {key: {"direct_or_single_by_family": {"motility": 1}}}
    source = [(key, "motility", row, [{"reference_item": "/1/Reference/2"}])]
    monkeypatch.setattr(reader, "four_rows", lambda *_: iter(source))
    (result,) = reader.result(None, held, ({45: ("a", "b", "historical_only")}, set(), {"a"}), key)
    assert result["ledger_role"] == "historical_only" and not result["on_pr410_skip"]
    assert result["in_frozen_ten"] and result["field_witnesses"] == source[0][3]
    with pytest.raises(ValueError, match="Ledger identity differs"):
        reader.result(None, held, ({45: ("a", "different", "authored")}, set(), set()), key)
    with pytest.raises(ValueError, match="Ledger identity differs"):
        reader.result(None, held, ({50: ("a", "b", "authored")}, set(), set()), key)
    source.append(source[0])
    with pytest.raises(ValueError, match="Repeated DOI-original incidence"):
        reader.result(None, held, ({}, set(), set()), key)


def test_single_candidate_needs_literal_doi_on_its_source_item(monkeypatch):
    key = "10.example/a"
    entry = {
        "doi": [key],
        "pmid": [],
        "position": [0, 2],
        "source": "entry",
        "reference_bindings": [{"reference_id": "3", "candidate_items": ["/1/Reference/2"]}],
    }
    row = {"source_class": "unique_entry", "candidates": [entry]}
    rec = {
        "record_index": 1,
        "originals": [row],
        "citation_items": {"/1/Reference/2": {"dois": [["/1/Reference/2/doi", key, key]]}},
    }
    monkeypatch.setattr(reader.nine.seven, "lines", lambda *_: [rec])
    (result,) = reader.activity_rows(None, {key})
    assert result[3][0]["reference_item"] == "/1/Reference/2"
    rec["citation_items"]["/1/Reference/2"]["dois"] = []
    with pytest.raises(ValueError, match="lacks its DOI item"):
        list(reader.activity_rows(None, {key}))
