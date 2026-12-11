"""Keep a numbered title attribution separate from literal and PMID-only work evidence."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from append_numbered_title_doi_attributions_20261211 import (  # noqa: E402
    enriched,
    sibling_attribution,
)


def test_title_attribution_does_not_increase_literal_or_pmid_only_counts():
    prior = ["10.1234/test", "literal_only", "0", "1", "0", "0"] + [""] * 12
    result = enriched(prior, ["/2/Reference/0", "9", "100", "same_record_exact_title+MED"])
    assert result[:18] == prior
    assert result[18:20] == ["literal+numbered_title", "1"]


def test_bibliography_requires_a_same_record_pointer_and_exact_med_identity():
    title = "Example article."
    sibling = {"item": "/2/External links/literature/0", "pmids": ["100"], "doi_keys": ["10.1234/test"],
               "raw_title_equal": True, "title": title}
    item = {"record_index": 2, "item": "/2/Reference/0", "reference_number": 9,
            "bibliography_title_matches": [sibling], "native_metadata": {"title": title}}
    result = {"source": "MED", "pmid": "100", "id": "100", "title": title, "doi": "10.1234/test"}
    page = {"resultList": {"result": [result]}}
    assert sibling_attribution(item, page)[0] == result["doi"]
    sibling["item"] = "/1/External links/literature/0"
    with pytest.raises(ValueError, match="Different bibliography item"):
        sibling_attribution(item, page)
    sibling["item"] = "/2/External links/literature/0"
    result["source"] = "PMC"
    with pytest.raises(ValueError, match="Different retained MED work"):
        sibling_attribution(item, page)
