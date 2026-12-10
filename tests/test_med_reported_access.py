"""Exercise pair vs DOI cardinality, true/missing indicators and separate holdings."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from measure_med_reported_access_20261210 import flags_and_links, summarize  # noqa: E402


def test_indicators_and_recorded_links():
    parsed = flags_and_links(
        {
            "inPMC": "Y",
            "hasPDF": "N",
            "fullTextIdList": {"fullTextId": ["PMC1234"]},
            "fullTextUrlList": {"fullTextUrl": [{"url": "https://example.org/full"}]},
        }
    )
    assert parsed["inPMC"] == "Y"
    assert parsed["isOpenAccess"] is None
    assert parsed["hasPDF"] == "N"
    assert parsed["full_text_ids"] == ["PMC1234"]
    assert parsed["full_text_urls"] == ["https://example.org/full"]
    for malformed in (
        {"hasPDF": False},
        {"fullTextIdList": {"fullTextId": "PMC1234"}},
        {"fullTextUrlList": {"fullTextUrl": [{"site": "example"}]}},
    ):
        with pytest.raises(ValueError):
            flags_and_links(malformed)


def test_per_pair_per_key_and_host_union():
    def pair(doi, pmid, pdf):
        return {"doi": doi, "pmid": pmid, **flags_and_links({"hasPDF": pdf})}

    rows = [pair("a", "1", "Y"), pair("a", "2", "N"), pair("b", "3", "Y")]
    holdings = {
        "a": {"m1": [{"kind": "pdf"}], "m5": [{"kind": "fulltext"}]},
        "b": {"m1": [], "m5": [{"kind": "abstract"}]},
    }
    result = summarize(rows, holdings)
    assert result["exact_pairs"] == 3 and result["distinct_dois"] == 2
    assert result["fields"]["hasPDF"] == {"pairs": {"Y": 2, "N": 1}, "keys_with_any_yes": 2}
    assert result["fields"]["isOpenAccess"] == {"pairs": {"missing": 3}, "keys_with_any_yes": 0}
    assert result["held_doi_counts"]["m1"]["kind_pdf"] == 1
    assert "kind_pdf" not in result["held_doi_counts"]["m5"]
    assert result["held_doi_counts"]["either"]["held_body_and_reported_pdf"] == 1
    assert result["held_doi_counts"]["either"]["any_library_object"] == 2
