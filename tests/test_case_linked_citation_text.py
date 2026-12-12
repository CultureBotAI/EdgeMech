"""Exercise complete titles, citation boundaries and typed identifier ownership."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_case_linked_citation_text_20261212 import (  # noqa: E402
    article_titles,
    compare,
    normalized,
)


def test_title_matches_stay_within_one_citation():
    root = ET.fromstring("""<PubmedArticleSet><PubmedArticle>
        <MedlineCitation><PMID>50</PMID><Article><ArticleTitle>Hidden title</ArticleTitle>
        <VernacularTitle>Un <i>título</i></VernacularTitle></Article></MedlineCitation>
        <PubmedData><ReferenceList>
        <Reference><Citation>A title—over <i>two</i> tags.</Citation><ArticleIdList>
        <ArticleId IdType="doi">10.1234/one</ArticleId></ArticleIdList></Reference>
        <Reference><Citation>Next reference.</Citation><ArticleIdList>
        <ArticleId IdType="pubmed">15</ArticleId></ArticleIdList></Reference>
        </ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>""")
    terms = {uid: {"title": normalized(text)} for uid, text in [
        ("1", "TITLE OVER TWO tags"), ("2", "Tags next"), ("3", "den title"), ("4", "Hidden title")
    ]}
    assert article_titles(root.find("PubmedArticle")) == {"title": "hidden title", "vernacular_title": "un título"}
    counts, hits = compare(root, 0, terms)
    assert counts == {"reference_elements": 2, "nonempty_citations": 2}
    assert [(h["target_pmid"], h["location"], h["typed_dois"], h["cited_pmids"]) for h in hits] == [
        ("1", [0, 0, 0], ["10.1234/one"], [])
    ]
