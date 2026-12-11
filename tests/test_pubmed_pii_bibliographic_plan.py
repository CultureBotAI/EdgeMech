"""Check article-owned identifier paths, true absence, and mixed title content."""

import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from plan_pubmed_pii_bibliographic_queries_20261211 import article_fields  # noqa: E402


def article(elocations=""):
    return ET.fromstring(f"""<PubmedArticle><MedlineCitation><PMID>7</PMID><Article>
           <Journal><JournalIssue><PubDate><MedlineDate>1984 Winter</MedlineDate></PubDate></JournalIssue></Journal>
           <ArticleTitle>A <i>mixed</i> title</ArticleTitle>{elocations}</Article></MedlineCitation>
           <PubmedData><ArticleIdList><ArticleId IdType="pubmed">7</ArticleId>
           <ArticleId IdType="pii">a</ArticleId></ArticleIdList><ReferenceList><Reference>
           <ArticleIdList><ArticleId IdType="pii">cited-only</ArticleId></ArticleIdList>
           </Reference></ReferenceList></PubmedData></PubmedArticle>""")


def test_only_primary_pii_with_absent_elocation():
    fields = article_fields(article(), "7")
    assert [i["value"] for i in fields["article_ids"]] == ["7", "a"]
    assert fields["elocations"] == []
    assert fields["title"] == "A mixed title"
    assert fields["date"] == {"MedlineDate": "1984 Winter"}


def test_separate_elocation_does_not_assume_articleid_agreement():
    fields = article_fields(article('<ELocationID EIdType="pii" ValidYN="Y">b</ELocationID>'), "7")
    assert fields["article_ids"][1]["value"] == "a"
    assert fields["elocations"] == [dict(type="pii", value="b", attributes={"EIdType": "pii", "ValidYN": "Y"})]


def test_refuse_wrong_article_uid():
    record = article()
    record.find("PubmedData/ArticleIdList/ArticleId").text = "6"
    with pytest.raises(ValueError, match="article-owned PMID"):
        article_fields(record, "7")
