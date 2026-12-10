"""Guard DOI item scope and availability denominators for the 167-original library audit."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from authored_doi_library_20261210 import (
    case_records,
    current_matches,
    dated_counts,
    level,
    original_levels,
    site_items,
)


def test_csv_citation_requires_the_same_unresolved_release_original(tmp_path):
    identity = {"ordinal": 12, "occurrence_id": "release-12", "row_sha256": "row-12"}
    report = {**identity, "strains": []}
    record = {"record_index": 85, "doi_occurrences": []}
    historical = {**identity, "citation_records": [record]}

    def write_case():
        raw = json.dumps(report).encode()
        (tmp_path / "case.json").write_bytes(raw)
        return {**identity, "file": "case.json", "report_sha256": hashlib.sha256(raw).hexdigest()}

    member = write_case()
    assert list(case_records(tmp_path, member, historical)) == [("historical_csv", record)]
    with pytest.raises(ValueError, match="Historical CSV route"):
        list(case_records(tmp_path, member, {**historical, "occurrence_id": "different"}))

    report["strains"] = [{"records": [record]}]
    member = write_case()
    assert list(case_records(tmp_path, member, None)) == [("release", record)]
    with pytest.raises(ValueError, match="Historical CSV route"):
        list(case_records(tmp_path, member, historical))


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


def test_oai_getrecord_uses_main_article_only():
    wrapped = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
        <GetRecord><record><metadata><article xmlns="https://jats.nlm.nih.gov/ns/archiving/1.4/">
        <front><article-meta><article-id pub-id-type="doi">10.1/a</article-id>
        <abstract><p>One summary</p></abstract></article-meta></front><body><p>Main</p></body>
        <back><ref-list><ref><element-citation><pub-id pub-id-type="doi">10.1/b</pub-id>
        </element-citation></ref></ref-list></back></article></metadata></record></GetRecord></OAI-PMH>"""
    assert list(site_items("ncbi", wrapped, "application/xml")) == [
        ("10.1/a", {"metadata", "abstract", "fulltext"})]
    assert not list(site_items("ncbi", wrapped.replace(b"GetRecord", b"ListRecords"), "application/xml"))
    second = b'<article-id pub-id-type="doi">10.1/b</article-id>'
    assert not list(site_items("ncbi", wrapped.replace(b"<abstract>", second + b"<abstract>"),
                               "application/xml"))


@pytest.mark.parametrize("registry_doi", ["10.1/a", "10.1/b"])
def test_typed_xml_fulltext_counts_only_its_own_abstract(tmp_path, registry_doi):
    data = b"""<article><front><article-meta><article-id pub-id-type="doi">10.1/a</article-id>
    <abstract><p>Summary</p></abstract></article-meta></front><body><p>Body</p></body></article>"""
    sha = hashlib.sha256(data).hexdigest()
    objects = tmp_path / "objects" / "sha256" / sha[:2]
    objects.mkdir(parents=True)
    (objects / sha).write_bytes(data)
    record = {"kind": "fulltext", "media_type": "application/xml", "object_sha256": sha,
              "size_bytes": len(data), "identifiers": ["doi:" + registry_doi],
              "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/"}
    raw = json.dumps(record).encode()
    key = hashlib.sha256(raw).hexdigest()
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / (key + ".json")).write_bytes(raw)
    stock = {key: record}
    aliases = {"doi:" + registry_doi: {registry_doi}}
    if registry_doi != "10.1/a":
        with pytest.raises(ValueError, match="Full-text catalog identity"):
            current_matches(stock, tmp_path, {registry_doi}, aliases)
    else:
        (match,) = current_matches(stock, tmp_path, {registry_doi}, aliases)[registry_doi]
        assert match["representations"] == ["abstract", "fulltext", "metadata"]
