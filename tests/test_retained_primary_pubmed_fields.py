"""Verify that direct XML identifiers belong to the selected article, 2026-12-12."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from inventory_retained_primary_pubmed_fields_20261212 import (  # noqa: E402
    digest,
    positive_record,
    primary_records,
)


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


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_document_root_after_long_prolog_and_encoded_document(encoding):
    xml = ("<?xml version='1.0' encoding='" + encoding + "'?><!--" + " " * 9000
           + "--><PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>33</PMID><Article/>"
           + "</MedlineCitation></PubmedArticle></PubmedArticleSet>").encode(encoding)
    assert primary_records(xml)["33"]["status"] == "no_primary_doi_in_either_field"


def test_positive_must_be_in_collected_matches_under_its_actual_source():
    xml = b"""<PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
    <ELocationID EIdType="doi">10.1234/one</ELocationID></Article></MedlineCitation>
    <PubmedData><ArticleIdList><ArticleId IdType="doi">10.1234/one</ArticleId></ArticleIdList>
    </PubmedData></PubmedArticle>"""
    own = primary_records(xml)["1"]
    control = {"pmid": "1", "doi": "10.1234/one", "file": ["first.xml", digest(xml)]}
    row = {"root": "work_files", "file": "first.xml", "member": None, "xml_sha256": digest(xml), **own}
    assert positive_record(control, xml, {"1": [row]}) == own
    for unmatched in ({}, {"2": [row]}, {"1": [{**row, "file": "sibling.xml"}]}):
        with pytest.raises(ValueError, match="control differs"):
            positive_record(control, xml, unmatched)
