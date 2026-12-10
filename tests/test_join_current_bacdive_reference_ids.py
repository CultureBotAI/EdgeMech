"""Check reference identity, source role separation and held target disagreements."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import join_current_bacdive_reference_ids_20261210 as join  # noqa: E402


def ref(n, keys=(), pmids=(), *, typed=True):
    unique = keys[0] if typed and len(keys) == 1 and len(pmids) <= 1 else None
    return {"reference_id": n, "rdf_reference": typed, "doi_keys": list(keys),
            "identifier_dois": list(keys), "url_dois": [], "pmid_keys": list(pmids),
            "identifier_pmids": [], "url_pmids": list(pmids), "unique_doi": unique,
            "status": "UNIQUE_DOI" if unique else "NO_DOI"}


def rows(ids=("1",), article="dataset", tier="strict"):
    historical = {"ordinal": 10, "occurrence_id": "oid", "row_sha256": "row", "family": "shape",
                  "tier": tier, "article_doi": article, "field_pointers": ["/5/field"],
                  "target_ids": list(ids), "same_record_dois": ["archived"],
                  "other_record_only_dois": ["current"], "ambiguous_same_record_dois": [],
                  "ambiguous_local_binding": False, "unsupported_id": False}
    dataset = historical | {"raw_record_index": 5, "dataset_row": 3, "bibliography_pointers": []}
    return historical, dataset


def test_new_reference_doi_uses_own_record_bibliography_independent_of_dataset():
    a, b = rows()
    refs = {"1": ref("1", ["current"])}
    measured = join.compare(a, b, refs, {(5, "current"): ["/5/bib"], (2, "dataset"): ["/2/bib"]})
    assert measured["current_in_frozen_same_record_reference_dois"] is False
    assert measured["current_in_frozen_other_record_only_dois"] is True
    assert measured["current_equals_strict_dataset_article"] is False
    assert measured["current_candidate_bibliography_on_own_record"] == {"current": ["/5/bib"]}


@pytest.mark.parametrize("other, resolution", [
    (ref("2", ["different"]), "DISAGREEING_TARGETS"),
    (ref("2", ["same"], ["2"]), "DISAGREEING_TARGETS"),
    (ref("2", []), "HELD_OR_INCOMPLETE_TARGET"),
])
def test_different_or_unresolved_sources_keep_comparison_unknown(other, resolution):
    a, b = rows(("1", "2"))
    result = join.compare(a, b, {"1": ref("1", ["same"], ["1"]), "2": other}, {})
    assert result["current_resolution"] == resolution
    assert result["unique_current_doi"] is None
    assert result["current_equals_strict_dataset_article"] is None


def test_agreeing_multi_target_with_nonstrict_article_retains_limited_tier():
    a, b = rows(("1", "2"), article="same", tier="structure_only")
    result = join.compare(a, b, {"1": ref("1", ["same"]), "2": ref("2", ["same"])}, {})
    assert result["unique_current_doi"] == "same"
    assert result["current_equals_strict_dataset_article"] is None
    assert result["current_candidate_bibliography_on_own_record"] == {"same": []}


def test_untyped_or_conflicting_source_cannot_claim_unique_or_other_record_bibliography():
    false = ref("1", ["x"], typed=False) | {"unique_doi": "x", "status": "UNIQUE_DOI"}
    with pytest.raises(ValueError, match="unique DOI"):
        join.target_refs({"references": {"1": false}}, {"1"})
    with pytest.raises(ValueError, match="enrolled target"):
        join.target_refs({"references": {"1": ref("1")}}, {"2"})
    a, b = rows()
    b["bibliography_pointers"] = ["/7/bib"]
    with pytest.raises(ValueError, match="bibliography differs"):
        join.compare(a, b, {"1": ref("1", ["x"])}, {(7, "dataset"): ["/7/bib"]})


def test_frozen_identity_and_target_status_are_required():
    a, b = rows()
    with pytest.raises(ValueError, match="Frozen occurrence"):
        join.compare(a, b | {"row_sha256": "wrong"}, {"1": ref("1")}, {})
    bad = ref("1", ["x"]) | {"url_dois": ["z"]}
    with pytest.raises(ValueError, match="component evidence"):
        join.target_refs({"references": {"1": bad}}, {"1"})


def test_frozen_fields_without_a_dataset_article_still_identify_the_record():
    historical, dataset = rows(article=None, tier="unresolved")
    del dataset["raw_record_index"], dataset["bibliography_pointers"]
    result = join.compare(historical, dataset, {"1": ref("1", ["current"])},
                          {(5, "current"): ["/5/bib"]})
    assert result["raw_record_index"] == 5
    assert result["dataset_article_bibliography_pointers"] is None
    assert result["current_candidate_bibliography_on_own_record"] == {"current": ["/5/bib"]}


def test_field_owners_must_agree_with_each_other_and_the_explicit_index():
    _, dataset = rows()
    with pytest.raises(ValueError, match="cross records"):
        join.record_index(dataset | {"field_pointers": ["/5/one", "/6/two"]})
    with pytest.raises(ValueError, match="Explicit record index"):
        join.record_index(dataset | {"raw_record_index": 6})
