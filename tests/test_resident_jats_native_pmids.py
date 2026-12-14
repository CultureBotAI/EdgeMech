"""Verify bibliographic ownership across JATS citation renderings, 2026-12-14."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_resident_jats_to_native_pmids import inspect_xml, target_indexes  # noqa: E402


def test_bare_and_absolute_scholar_links_stay_separate_from_other_citations():
    raw = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
      <front><article-id pub-id-type="doi">10.1234/host</article-id></front>
      <back><ref-list><ref id="b"><citation-alternatives>
      <mixed-citation><ext-link ext-link-type="pmid" xlink:href="321"/>
        <ext-link ext-link-type="doi" xlink:href="10.1234/Structured"/>
        <ext-link ext-link-type="pmcid" xlink:href="PMC12"/>
        <ext-link ext-link-type="google-scholar" xlink:href="title=An+old+article&amp;pmid=123&amp;doi=10.1234/OLD"/>
        <ext-link xlink:href="https://scholar.google.com/scholar_lookup?title=Another+article&amp;doi=10.1234/another"/>
      </mixed-citation><element-citation><article-title>An old article</article-title></element-citation>
      </citation-alternatives></ref></ref-list></back></article>"""
    rows = [dict(native_data_line="6", pmid="123", item_pointer="/p")]
    source = {
        "123": {
            "items": ["/p"],
            "pubmed": {"title": "An old article", "volume": "", "pages": "", "pubdate": "2001"},
        }
    }
    _, indexes = target_indexes(rows, source, {}, None)
    result = inspect_xml(raw, indexes, "321")
    assert result["counts"]["citation_elements"] == 2
    assert result["counts"]["query_links"] == 2
    assert [m["dois"] for m in result["matches"]] == [["10.1234/old"], []]
    assert result["positive_control"][0]["pmcids"] == ["PMC12"]
    assert result["positive_control"][0]["dois"] == ["10.1234/structured"]


def test_repeated_pointer_and_unbound_uid_are_rejected():
    row = dict(native_data_line="6", pmid="123", item_pointer="/p")
    with pytest.raises(ValueError, match="Duplicate physical"):
        target_indexes([row, row], {}, {}, None)
    with pytest.raises(ValueError, match="item identities"):
        target_indexes([row], {"123": {"items": ["/other"]}}, {}, None)
