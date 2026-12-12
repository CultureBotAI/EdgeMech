"""Check same-item identifier ownership in alternative field-position witnesses."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_historical_release_field_citations_20261212")


def test_sibling_pmids_and_ambiguous_items_stay_separate(reader):
    first, second = "/21/Reference/1", "/21/Reference/2"
    record = {"record_index": 21, "citation_items": {
        first: {"role": "reference_doi", "dois": [[first + "/doi", "D", "d"]], "pmids": {}},
        second: {"role": "reference_doi", "pmids": {second + "/pubmed": [2, "2"]}, "dois": []},
    }}
    unique = {"position": [0], "doi": ["d"], "pmid": ["2"], "reference_bindings": [
        {"reference_id": "10", "candidate_items": [first]}, {"reference_id": "20", "candidate_items": [second]}]}
    ambiguous = {"position": [1], "doi": [], "pmid": [], "reference_bindings": [
        {"reference_id": "30", "candidate_items": [first, second]}]}
    row = {"candidates": [unique, ambiguous], "source_class": "multiple_entry"}
    witnesses = reader.positions(record, row, "d")
    assert [w["has_release_doi"] for w in witnesses] == [True, False]
    assert witnesses[0]["same_item_pmids_with_release_doi"] == []
    assert witnesses[1]["reference_bindings"][0]["resolution"] == "ambiguous_item"
    assert reader.classify(record, row, "d") == "matched_some_alternative_positions"


def test_foreign_id_owner_rejected(reader):
    ptr = "/21/Reference/3"
    record = {"record_index": 21, "citation_items": {ptr: {
        "role": "reference_doi", "dois": [], "pmids": {"/21/Reference/4/pubmed": [2, "2"]}}}}
    row = {"candidates": [{"position": [0], "doi": [], "pmid": ["2"], "reference_bindings": [
        {"reference_id": "30", "candidate_items": [ptr]}]}]}
    with pytest.raises(ValueError, match="different item"):
        reader.positions(record, row, "d")
