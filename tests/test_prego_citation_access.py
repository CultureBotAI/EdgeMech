"""PREGO PMID links preserve native multiplicity and the exact BacDive DOI pair."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import prego_citation_access_20261210 as access  # noqa: E402


def original(ordinal, pmids, links):
    return {"ordinal": ordinal, "occurrence_id": str(ordinal), "row_sha256": str(ordinal),
            "source_pmids": pmids, "registered_bacdive_med_pairs": links}


def test_registered_pair_and_selected_xml_are_independent():
    doi = "10.1/example"
    lookup = {"8": {doi: {"pmid": "8", "status": "EXACT_ABSTRACT"}}}
    xml = {"host": "m1"}
    rows = [original(2, ["8", "8", "3"], {"8": [doi], "3": []}),
            original(3, [access.XML_PMID], {access.XML_PMID: []})]
    result = access.report(rows, lookup, xml)
    assert result["distinct_native_pmids"] == 3
    assert result["occurrences"][0]["source_pmids"] == ["8", "8", "3"]
    assert result["pmids_with_bacdive_pair"] == result["occurrences_with_bacdive_pair"] == 1
    assert result["pmids_with_observed_text"] == result["occurrences_with_observed_text"] == 2
    assert result["by_native_pmid"]["3"]["observed_text"] is False
    assert result["by_native_pmid"][access.XML_PMID]["selected_m1_fulltext"] == xml


def test_native_pair_must_match_same_pmid_even_when_doi_occurs_elsewhere():
    row = original(5, ["71"], {"71": ["10.1/example"]})
    with pytest.raises(ValueError, match="pair sets differ"):
        access.report([row], {"72": {"10.1/example": {"status": "EXACT_ABSTRACT"}}}, {})


def test_only_same_item_historical_matches_feed_the_cross_reference():
    pairs = [{"pmid": "10", "status": "EXACT_NO_ABSTRACT"}, {"pmid": "11", "status": "EXACT_ABSTRACT"}]
    index = {"rows": {"10.1/paper": {"group": "historical_med_match", "pairs": pairs},
                      "10.1/exception": {"group": "historical_med_exception"}}}
    by_pmid = access.index_by_pmid(index)
    assert by_pmid == {p["pmid"]: {"10.1/paper": p} for p in pairs}
