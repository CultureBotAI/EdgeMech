"""Verify that direct XML identifiers belong to the selected article, 2026-12-12."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from inventory_retained_primary_pubmed_fields_20261212 import primary_records  # noqa: E402


def test_primary_id_owns_the_direct_fields_in_a_single_article():
    raw = b"""<PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
    <ELocationID EIdType="doi">10.1234/one</ELocationID></Article></MedlineCitation>
    <PubmedData><ArticleIdList><ArticleId IdType="pubmed">1</ArticleId></ArticleIdList>
    <ReferenceList><Reference><ArticleIdList><ArticleId IdType="pubmed">2</ArticleId>
    <ArticleId IdType="doi">10.1234/two</ArticleId></ArticleIdList></Reference>
    </ReferenceList></PubmedData></PubmedArticle>"""
    entries = primary_records(raw)
    assert list(entries) == ["1"]
    assert entries["1"]["normalized_keys"] == ["10.1234/one"]
    assert entries["1"]["article_id_list"] == []


def test_malformed_primary_xml_is_not_counted_as_an_absent_record():
    with pytest.raises(ET.ParseError):
        primary_records(b"<PubmedArticleSet><PubmedArticle>")
    assert primary_records(b"<article/>") is None
