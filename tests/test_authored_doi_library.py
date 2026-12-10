"""Guard DOI item scope and availability denominators for the 167-original library audit."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from authored_doi_library_20261210 import dated_counts, level, original_levels, site_items


@pytest.mark.parametrize("provider,obj,expected", [
    ("europepmc", {"resultList": {"result": [
        {"source": "MED", "doi": "10.1/a", "abstractText": "text", "refList": [{"doi": "10.1/b"}]},
        {"source": "PPR", "doi": "10.1/c"},
    ]}}, [("10.1/a", {"abstract", "metadata"})]),
    ("crossref", {"status": "ok", "message": {"items": [
        {"DOI": "10.1/a", "reference": [{"DOI": "10.1/b", "abstract": "text"}]},
    ]}}, [("10.1/a", {"metadata"})]),
    ("openalex", {"id": "https://openalex.org/W123", "doi": "https://doi.org/10.1/a",
                  "referenced_works": ["https://openalex.org/W987"]}, [("10.1/a", {"metadata"})]),
])
def test_only_top_level_works(provider, obj, expected):
    assert list(site_items(provider, json.dumps(obj).encode(), "application/json")) == expected


def test_pubmed_abstract_is_bound_to_own_article_not_cited_work():
    sample = b"""<PubmedArticleSet><PubmedArticle>
        <MedlineCitation><Article><Abstract><AbstractText>Summary</AbstractText></Abstract></Article></MedlineCitation>
        <PubmedData><ArticleIdList><ArticleId IdType="doi">10.1/a</ArticleId></ArticleIdList>
        <ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1/b</ArticleId></ArticleIdList>
        </Reference></ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>"""
    assert list(site_items("ncbi", sample, "application/xml")) == [("10.1/a", {"metadata", "abstract"})]
    conflicting = sample.replace(b"<Article>", b'<Article><ELocationID EIdType="doi">10.1/c</ELocationID>')
    assert not list(site_items("ncbi", conflicting, "application/xml"))


def test_jats_needs_nonempty_main_body_for_fulltext():
    doc = b"""<article><front><article-meta><article-id pub-id-type="doi">10.1/a</article-id>
    <abstract><p>Summary</p></abstract></article-meta></front><body><sec><p> </p></sec></body></article>"""
    assert list(site_items("ncbi", doc, "application/xml")) == [("10.1/a", {"metadata", "abstract"})]
    assert list(site_items("ncbi", doc.replace(b"> </p>", b">Body</p>"), "application/xml")) == [
        ("10.1/a", {"metadata", "abstract", "fulltext"})]


def test_count_units_and_missing_states():
    rows = {"a": {"citations": [{"ordinal": 1}, {"ordinal": 1}, {"ordinal": 2}],
                  "m1_highest": "abstract", "in_dated_literal_roster": True,
                  "dated_records": {"m5": [{"state": "catalog_only", "kind": "pdf"}]}},
            "b": {"citations": [{"ordinal": 1}], "m1_highest": "pdf", "in_dated_literal_roster": False}}
    assert original_levels(rows, 3) == {"pdf": 1, "abstract": 1, "no_acquisition_doi": 1}
    assert dated_counts(rows, ["m5"]) == {"highest": {"catalog_only": 1, "outside_roster": 1},
                                        "overlapping": {}}
    assert level({"metadata"}, True) == "metadata"
    assert level(set(), False) == "no_match"
