"""Check the two primary PubMed XML identifier paths used by the 2026-12-11 plan."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from plan_residual_pubmed_xml_20261211 import records  # noqa: E402


def article(extra="", other=""):
    return f"""<PubmedArticleSet><PubmedArticle>
      <MedlineCitation><PMID>123</PMID><Article>
      <ELocationID EIdType="doi">10.1234/one</ELocationID>
      <ELocationID EIdType="doi" ValidYN="N">10.1234/invalid</ELocationID>
      <Abstract><AbstractText>10.1234/abstract</AbstractText></Abstract>
      <AuthorList><Author><AffiliationInfo><Affiliation>person@example.test
      10.1234/correspondence</Affiliation></AffiliationInfo></Author></AuthorList>
      {extra}</Article></MedlineCitation><PubmedData>
      <ArticleIdList><ArticleId IdType="pubmed">123</ArticleId>
      <ArticleId IdType="doi">10.1234/two</ArticleId></ArticleIdList>
      <ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1234/cited</ArticleId>
      </ArticleIdList></Reference></ReferenceList>
      </PubmedData></PubmedArticle>{other}</PubmedArticleSet>""".encode()


def test_only_own_identifier_paths_and_status():
    found = records(article())
    assert found == {"123": {
        "article_index": 0,
        "article_id_list": [{"doi": "10.1234/two", "usable": True}],
        "article_elocation": [{"doi": "10.1234/one", "usable": True},
                              {"doi": None, "usable": False}],
    }}


@pytest.mark.parametrize("wrong", [b"<PMID>321</PMID>", b"<PMID>123</PMID><PMID>124</PMID>"])
def test_primary_pmid_must_agree(wrong):
    with pytest.raises(ValueError):
        records(article().replace(b"<PMID>123</PMID>", wrong))
