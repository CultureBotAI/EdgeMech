"""Regression checks for the #321 PubMed bibliography projection and saved request identity."""
import io
import json
import sys
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import check_pubmed_primary_identifiers_20261211 as reader  # noqa: E402


def article(primary="", location=""):
    return f"""<PubmedArticleSet><PubmedArticle>
    <MedlineCitation><PMID>123</PMID><Article>{location}</Article></MedlineCitation>
    <PubmedData><ArticleIdList><ArticleId IdType="pubmed">123</ArticleId>
    {primary}</ArticleIdList><ReferenceList><Reference><ArticleIdList>
    <ArticleId IdType="doi">10.2000/cited</ArticleId>
    </ArticleIdList></Reference></ReferenceList></PubmedData>
    </PubmedArticle></PubmedArticleSet>""".encode()


def test_missing_record_and_no_doi_have_separate_statuses():
    rows = reader.project(article(), ["123", "124"])
    assert rows["123"]["status"] == "no_primary_doi_in_either_field"
    assert rows["124"] == {"status": "requested_primary_record_absent"}


def test_raw_doi_spelling_and_unusable_entries_survive():
    rows = reader.project(article('<ArticleId IdType="doi">10.1000/X</ArticleId>',
                          '<ELocationID EIdType="doi" ValidYN="N">10.1000/Y</ELocationID>'), ["123"])
    assert rows["123"]["normalized_keys"] == ["10.1000/x"]
    assert rows["123"]["status"] == "unusable_identifier_present"
    assert rows["123"]["article_elocation"][0]["source_text"] == "10.1000/Y"


def test_unrequested_and_error_records_raise():
    with pytest.raises(ValueError, match="unrequested"):
        reader.project(article(), ["124"])
    with pytest.raises(ValueError, match="error"):
        reader.project(b"<PubmedArticleSet><ERROR>unavailable</ERROR></PubmedArticleSet>", ["123"])


@pytest.mark.parametrize("foreign", [
    '<n:ArticleId xmlns:n="urn:other" IdType="doi">10.1000/other</n:ArticleId>',
    '<ArticleId IdType="DOI">10.1000/other</ArticleId>',
    '<ArticleId idtype="doi">10.1000/other</ArticleId>',
    '<ArticleId>10.1000/other</ArticleId>',
    '<ArticleId IdType="  ">10.1000/other</ArticleId>',
])
@pytest.mark.parametrize("sibling", ["", '<ArticleId IdType="doi">10.1000/good</ArticleId>'])
def test_unsupported_primary_shapes_are_not_silent(foreign, sibling):
    with pytest.raises(ValueError):
        reader.project(article(foreign + sibling), ["123"])


def test_failed_source_is_recoverable_outside_cache(tmp_path, monkeypatch):
    malformed = b"<PubmedArticleSet>"
    response = io.BytesIO(malformed)
    response.status = 200
    response.geturl = lambda: reader.ENDPOINT + "?db=pubmed&id=123&retmode=xml"
    monkeypatch.setattr(reader, "urlopen", lambda url, timeout: response)
    with pytest.raises(ParseError):
        reader.response(tmp_path, 0, ["123"], True)
    assert not (tmp_path / "page-00.zip").exists()
    failure, = tmp_path.glob("failed-page-00-*.zip")
    with ZipFile(failure) as archive:
        receipt = json.loads(archive.read("failure.json"))
        assert receipt["sha256"] == reader.digest(archive.read("source.xml"))
        assert archive.read("source.xml") == malformed and receipt["requested"] == ["123"]


@pytest.mark.parametrize("count_type", [float, int])
def test_saved_page_must_belong_to_exact_request(tmp_path, count_type):
    ids = ["123", "124"]
    raw = article()
    receipt = {"bytes": count_type(len(raw)), "sha256": reader.digest(raw), "requested": ids,
               "url": reader.ENDPOINT + "?db=pubmed&id=123%2C124&retmode=xml",
               "observed_utc": "2026-12-11T12:00:00+00:00"}
    with ZipFile(tmp_path / "page-00.zip", "w") as archive:
        reader.member(archive, "source.xml", raw)
        reader.member(archive, "receipt.json", json.dumps(receipt).encode())
    if count_type is float:
        with pytest.raises(ValueError, match="receipt"):
            reader.response(tmp_path, 0, ids, False)
    else:
        assert reader.response(tmp_path, 0, ids, False)[0] == receipt
    with pytest.raises(ValueError, match="receipt"):
        reader.response(tmp_path, 0, ids[::-1], False)
