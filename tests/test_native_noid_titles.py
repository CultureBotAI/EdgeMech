"""Check item-level title inventory and explicit identifier boundaries."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from inventory_native_noid_titles_20261211 import classify  # noqa: E402


def classify_reference(item):
    return classify(1, "reference", "/1/Reference/0", item, ("doi/url",))


def test_typed_and_incidental_identifier_routes_keep_ownership():
    state, row = classify_reference({"title": "a title", "doi/url": "10.1234/w"})
    assert state == "doi_only" and row is None
    state, row = classify_reference({"title": "a title", "note": "PubMed URL https://pubmed.ncbi.nlm.nih.gov/36/"})
    assert state == "neither" and row["incidental_pmids"] == ["36"]
    assert row["incidental_doi_keys"] == []
    state, row = classify_reference({"title": "10.1234/Other", "pubmed": None})
    assert state == "neither" and row["incidental_doi_keys"] == ["10.1234/other"]
    assert row["invalid_native_pmid_fields"] == 1


def test_embedded_pubmed_lookalike_is_not_a_source_identifier():
    item = {"note": "https://example.org/pubmed.ncbi.nlm.nih.gov/36/ "
                    "https://example.org/?q=PMID:97 PMID:38 "
                    "https://www.ncbi.nlm.nih.gov/pubmed/39/ "
                    "https://pubmed.ncbi.nlm.nih.gov/40?filter=1"}
    assert classify_reference(item)[1]["incidental_pmids"] == ["38", "39", "40"]


@pytest.mark.parametrize(("item", "title_kind", "linked"), [
    ({"doi/url": "https://example.org/item"}, "absent", True),
    ({"title": "https://example.org/item"}, "url_in_title", True),
    ({"title": " unknown "}, "placeholder", False),
    ({"title": " Catalogue title ", "doi/url": "https://example.org/item"}, "text", True),
])
def test_title_form_is_independent_of_url_presence(item, title_kind, linked):
    state, row = classify_reference(item)
    assert state == "neither"
    assert row["title_status"] == title_kind
    assert row["title"] == item.get("title")
    assert row["explicit_url_on_item"] is linked


def test_sibling_title_formats_keep_raw_equality_and_immediate_identifiers():
    from attach_singleton_title_metadata_20261211 import bibliography_comparison

    entries = [
        ("reference_doi", "/7/Reference/1", {"title": "Same title", "pubmed": 1}, ("doi/url",)),
        ("bibliography_doi", "/7/External links/literature/0",
         {"title": "Same title", "Pubmed-ID": 11}, ("doi", "DOI")),
        ("bibliography_doi", "/7/External links/literature/1",
         {"title": "same   title.", "DOI": "10.1234/z"}, ("doi", "DOI")),
        ("bibliography_doi", "/7/External links/literature/2",
         {"title": "Other title", "Pubmed-ID": 22}, ("doi", "DOI")),
    ]
    count, matches = bibliography_comparison("Same title", entries)
    assert count == 3
    assert [(r["raw_title_equal"], r["pmids"], r["doi_keys"]) for r in matches] == [
        (True, ["11"], []), (False, [], ["10.1234/z"])]
