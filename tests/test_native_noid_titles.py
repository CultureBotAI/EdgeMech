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
