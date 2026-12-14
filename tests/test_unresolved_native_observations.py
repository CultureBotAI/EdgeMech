"""Preserve own-article and cited-resource roles in the dated PMID crosswalk."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("reconcile_unresolved_native_observations")


def test_references_do_not_fill_empty_own_doi_fields(reader):
    xml = b"""<PubmedArticleSet>
        <PubmedArticle><MedlineCitation><PMID>100</PMID><Article/></MedlineCitation>
        <PubmedData><ArticleIdList><ArticleId IdType="pubmed">100</ArticleId></ArticleIdList>
        <ReferenceList><Reference/><Reference><ArticleIdList><ArticleId IdType="doi">10.1/cited</ArticleId>
        </ArticleIdList></Reference></ReferenceList></PubmedData></PubmedArticle>
        <PubmedArticle><MedlineCitation><PMID>101</PMID><Article>
        <ELocationID EIdType="doi">10.1/own</ELocationID></Article></MedlineCitation>
        <PubmedData><ArticleIdList><ArticleId IdType="doi">10.1/own</ArticleId></ArticleIdList>
        </PubmedData></PubmedArticle></PubmedArticleSet>"""
    seen = dict(reader.xml_rows(xml, "page.xml", "dated", {"100", "101", "102"}))
    assert seen["100"]["cited_doi_positions"] == [{"reference_number": 2, "doi": "10.1/cited"}]
    assert (seen["100"]["article_ids"], seen["100"]["electronic_location"]) == ([], [])
    assert (seen["101"]["article_ids"], seen["101"]["electronic_location"]) == (
        ["10.1/own"],
        ["10.1/own"],
    )
    assert "102" not in seen


def test_item_cannot_borrow_evidence_from_another_bacdive_record(reader):
    item = dict(bacdive_id=4, pmid="123", native_role="bibliography", item_pointer="/3/x/6")
    entry = dict(bacdive_id="5", pmid="123", native_role="bibliography")
    with pytest.raises(ValueError, match="Native source identity"):
        reader.bind(item, entry)
