"""Check the two primary PubMed XML identifier paths used by the 2026-12-11 plan."""

import gzip
import io
import json
import sys
import zipfile
from contextlib import contextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import plan_residual_pubmed_xml_20261211 as plan  # noqa: E402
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


@pytest.mark.parametrize(("parent", "sibling"), [
    ("MedlineCitation", "<MedlineCitation><Article><ELocationID EIdType='doi'>10.1234/other</ELocationID></Article></MedlineCitation>"),
    ("Article", "<Article><ELocationID EIdType='doi'>10.1234/other</ELocationID></Article>"),
    ("PubmedData", "<PubmedData><ArticleIdList><ArticleId IdType='doi'>10.1234/other</ArticleId></ArticleIdList></PubmedData>"),
    ("ArticleIdList", "<ArticleIdList><ArticleId IdType='doi'>10.1234/other</ArticleId></ArticleIdList>"),
])
def test_doi_cannot_be_donated_by_sibling_parent(parent, sibling):
    end = f"</{parent}>".encode()
    raw = article().replace(end, end + sibling.encode(), 1)
    with pytest.raises(ValueError, match=parent):
        records(raw)


def mock_catalog(library, raw, monkeypatch):
    obj = plan.digest(raw)
    path = library / "objects" / "sha256" / obj[:2] / obj
    path.parent.mkdir(parents=True)
    path.write_bytes(raw)
    catalog = {"example": {"kind": "artifact", "media_type": "application/octet-stream",
                           "object_sha256": obj, "identifiers": []}}
    monkeypatch.setattr(plan.subprocess, "check_output",
                        lambda command: b"" if command[0] == "rg" else json.dumps(catalog).encode())
    return path


def test_catalog_nonmatching_prefix_is_authenticated(tmp_path, monkeypatch):
    path = mock_catalog(tmp_path, b"ordinary non-XML content", monkeypatch)
    assert plan.inventory(tmp_path, tmp_path, "catalog", set())["pubmed_xml"] == []
    path.write_bytes(b"different non-XML content")
    with pytest.raises(ValueError, match="SHA-256"):
        plan.inventory(tmp_path, tmp_path, "catalog", set())


@pytest.mark.parametrize("kind", ["xml", "gzip", "zip"])
def test_catalog_reads_verified_snapshot_after_path_changes(tmp_path, monkeypatch, kind):
    xml = article()
    if kind == "zip":
        body = io.BytesIO()
        with zipfile.ZipFile(body, "w") as archive:
            archive.writestr("article.xml.gz", gzip.compress(xml))
        raw = body.getvalue()
    else:
        raw = gzip.compress(xml) if kind == "gzip" else xml
    path = mock_catalog(tmp_path, raw, monkeypatch)
    source_stream = plan.source_stream

    @contextmanager
    def replace_after_check(name, expected):
        with source_stream(name, expected) as checked:
            path.write_bytes(b"unrelated bytes")
            yield checked

    monkeypatch.setattr(plan, "source_stream", replace_after_check)
    entry, = plan.inventory(tmp_path, tmp_path, "catalog", {"123"})["pubmed_xml"]
    assert entry["xml_sha256"] == plan.digest(xml)
    assert entry["target_records"] == records(xml)


@pytest.mark.parametrize(("field", "replacement"), [
    ("article_index", False), ("article_index", 0.0), ("usable", 1),
])
def test_typed_pilot_is_checked_before_population(tmp_path, monkeypatch, field, replacement):
    monkeypatch.setattr(plan, "pilot", lambda root: {"article_index": 0, "usable": True})
    args = ["plan", "pilot", str(tmp_path), str(tmp_path)]
    monkeypatch.setattr(sys, "argv", args)
    plan.main()
    saved = tmp_path / "pilot.json"
    changed = json.loads(saved.read_bytes())
    changed[field] = replacement
    saved.write_text(json.dumps(changed, indent=2) + "\n")
    args[1] = "full"
    monkeypatch.setattr(plan, "native", lambda *args: pytest.fail("population read before pilot check"))
    with pytest.raises(ValueError, match="Saved pilot differs"):
        plan.main()
