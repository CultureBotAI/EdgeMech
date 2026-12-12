"""Cited-work identity and reference ownership controls, 2026-12-12."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_retained_cited_reference_identifiers_20261212 as check  # noqa: E402


def test_one_jats_citation_cannot_borrow_from_sibling_or_parent():
    raw = b"""<article xmlns="urn:jats"><front><article-meta><article-id pub-id-type="pmid">1</article-id>
    </article-meta></front><body><sec><ref-list><ref id="a"><label>1</label><mixed-citation>
    <pub-id pub-id-type="pmid">2</pub-id></mixed-citation><element-citation>
    <pub-id pub-id-type="doi">10.1234/3</pub-id></element-citation></ref></ref-list></sec></body>
    <sub-article><back><ref-list><ref><nlm-citation><pub-id pub-id-type="pmid">4</pub-id>
    <pub-id pub-id-type="doi">10.1234/4</pub-id></nlm-citation></ref></ref-list></back></sub-article>
    </article>"""
    one, two, three = check.jats(raw)
    assert one["pmids"] == ["2"] and not one["dois"] and one["host_pmids"] == ["1"]
    assert two["dois"] == ["10.1234/3"] and not two["pmids"]
    assert three["pmids"] == ["4"] and three["dois"] == ["10.1234/4"] and not three["host_pmids"]


def test_pubmed_cited_pmid_with_textual_doi_keeps_roles_separate():
    raw = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID></MedlineCitation>
    <PubmedData><ArticleIdList><ArticleId IdType="doi">10.1234/host</ArticleId></ArticleIdList>
    <ReferenceList><Reference><Citation>Reference doi:10.1234/text.</Citation><ArticleIdList>
    <ArticleId IdType="pubmed">2</ArticleId></ArticleIdList></Reference><Reference><ArticleIdList>
    <ArticleId IdType="doi">10.1234/sibling</ArticleId></ArticleIdList></Reference></ReferenceList>
    </PubmedData></PubmedArticle></PubmedArticleSet>"""
    first, second = check.pubmed(raw)
    assert first["citation_container"] == "Reference"
    assert first["host_pmids"] == ["1"] and first["pmids"] == ["2"] and not first["dois"]
    assert first["citation_doi_strings"] == ["10.1234/text."]
    assert second["dois"] == ["10.1234/sibling"] and not second["pmids"]


def test_count_unit_is_recognized_citation_container():
    raw = b"""<article><back><ref-list><ref><label>1</label><mixed-citation/><element-citation/>
    </ref><ref><label>2</label><note/></ref></ref-list></back></article>"""
    records = list(check.jats(raw))
    assert [(r["citation_container"], r["locator"]) for r in records] == [
        ("mixed-citation", [0, 0, 0, 1]), ("element-citation", [0, 0, 0, 2]),
    ]
