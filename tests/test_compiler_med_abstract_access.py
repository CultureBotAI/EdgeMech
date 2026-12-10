"""Ensure dated citation candidates retain separate article identities and source roles."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import compiler_med_abstract_access_20261210 as reader  # noqa: E402


def two_candidates():
    release = {"ordinal": 3, "occurrence_id": "one", "row_sha256": "edge", "family": "shape"}
    row = {**release, "current_candidate_dois": ["a", "b"], "same_record_dois": ["a"],
           "ambiguous_same_record_dois": [], "other_record_only_dois": [], "dataset_tier": "strict",
           "dataset_article_doi": "a", "target_ids": ["1", "2"], "field_pointers": ["/0/field"],
           "raw_record_index": 0, "current_candidate_bibliography_on_own_record": {"a": ["/0/lit"], "b": []}}
    direct = {**release, "literal_field_dois": ["compilation"]}
    return row, direct, {"a": {"pmid": "1", "status": "old"}, "b": {"pmid": "2", "status": "current"}}


def test_wrong_doi_is_recorded_and_cannot_claim_text_for_enrolled_pmid():
    row, direct, identities = two_candidates()
    observed = {"a": {"doi": "a", "pmid": "1", "abstract_sha256": "pinned", "source": "#799"},
                "b": {"doi": "different", "pmid": "2", "abstract_sha256": "other", "source": "current_query"}}
    original = reader.compare(row, direct, identities, observed)
    a, b = original["candidates"]
    assert a["abstract_sha256"] == "pinned"
    assert b["returned_doi"] == "different" and b["abstract_sha256"] is None
    assert reader.summarize([original])["only_some_candidates_have_abstract"] == 1
    panes = reader.strata([original])
    assert len(panes) == 2 and sum(p["candidate_links_with_abstract"] for p in panes) == 1
    assert [p["matched_dataset_tier"] for p in panes if p["frozen_reference"] == "same_record"] == ["strict"]


def test_unmatched_doi_has_no_returned_article_or_pmid():
    row, direct, identities = two_candidates()
    identities["b"] = {"pmid": None, "status": "NEITHER_EXACT_LOOKUP_RETURNED"}
    assert reader.compare(row, direct, identities, {})["candidates"][1]["exact_identifiers_returned"] is False


def test_original_must_match_release_identity():
    row, direct, identities = two_candidates()
    direct["family"] = "gram"
    with pytest.raises(ValueError, match="Original release identity differs"):
        reader.compare(row, direct, identities, {})
