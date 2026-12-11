"""Check same-position citation attribution using synthetic bibliographic records."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def classify(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_release_doi_field_candidates_20261211").classify


@pytest.mark.parametrize(("positions", "status"), [
    ([["released"]], "matched_unique_position"),
    ([["released"], ["other", "released"]], "matched_all_alternative_positions"),
    ([["released"], ["other"]], "matched_some_alternative_positions"),
    ([["other"]], "different_field_doi_only"),
    ([[]], "no_field_doi"),
])
def test_same_original_candidate_positions(classify, positions, status):
    items, positions_with_refs = {}, []
    for number, dois in enumerate(positions):
        ref = f"/Reference/{number}"
        items[ref] = {"dois": [[ref + "/doi", d, d] for d in dois]}
        positions_with_refs.append({"reference_bindings": [{"candidate_items": [ref]}], "doi": dois})
    row = {"source_class": "unique_entry" if len(positions) == 1 else "multiple_entry",
           "candidates": positions_with_refs}
    assert classify({"citation_items": items}, row, "released") == status


def test_unresolved_item_and_unresolved_position(classify):
    row = {"source_class": "unique_entry",
           "candidates": [{"reference_bindings": [{"candidate_items": ["a", "b"]}], "doi": []}]}
    record = {"citation_items": {"a": {"dois": [["a/doi", "released", "released"]]}}}
    assert classify(record, row, "released") == "no_verified_match_unresolved_numbered_reference"
    row["source_class"] = "unresolved_producer"
    assert classify(record, row, "released") == "unresolved_source_position"


def test_unlinked_doi_is_rejected(classify):
    row = {"source_class": "unique_entry", "candidates": [{"reference_bindings": [], "doi": ["article"]}]}
    with pytest.raises(ValueError, match="resolved items"):
        classify({"citation_items": {}}, row, "article")


def test_per_work_counts_preserve_multiple_occurrences_and_uncertain_outcomes(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    comparison = importlib.import_module("compare_release_doi_field_candidates_20261211")
    rows = {1: {"doi": "10.1234/a"}, 2: {"doi": "10.1234/b"},
            3: {"doi": "10.1234/a"}, 4: {"doi": "10.1234/a"}}
    outcomes = {1: "matched_unique_position", 2: "outside_physically_mapped_population",
                3: "matched_unique_position", 4: "matched_some_alternative_positions"}
    assert comparison.counts_by_doi(rows, outcomes) == {
        "10.1234/a": {"matched_unique_position": 2, "matched_some_alternative_positions": 1},
        "10.1234/b": {"outside_physically_mapped_population": 1},
    }
    del outcomes[2]
    outcomes[8] = "outside_physically_mapped_population"
    with pytest.raises(ValueError, match="ordinals"):
        comparison.counts_by_doi(rows, outcomes)
