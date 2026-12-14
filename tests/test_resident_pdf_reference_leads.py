"""Regression checks for PDF citation leads and their source boundaries, December 2026."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_resident_pdf_reference_leads import (  # noqa: E402
    inspect_pages,
    main,
    title_index,
    uri_identifier,
)


def test_direct_link_lead_does_not_assign_nearby_doi():
    annotations = """1 Annotation https://doi.org/10.1234/host
2 Annotation https://pubmed.ncbi.nlm.nih.gov/321/
2 Annotation http://dx.doi.org/10.1234/another
2 Annotation https://www.ncbi.nlm.nih.gov/pubmed/654?x=1
2 Annotation https://example.org/?pmid=321"""
    report = inspect_pages(annotations, "", {"321"}, {}, "654")
    assert report["hits"] == [dict(pmid="321", page=2, match="explicit PubMed URI")]
    assert report["summary"] == dict(uri_annotations=5, direct_doi_links=2, direct_pubmed_links=2)
    assert report["control"] == [[2, "https://www.ncbi.nlm.nih.gov/pubmed/654?x=1"]]


def test_only_whole_titles_on_one_page_after_heading():
    title = "paper concerning one interesting biological topic"
    data = f"{title}\fprior {title}\n4. References\nPaper concerning one\finteresting biological topic\n{title} extended"
    result = inspect_pages("", data, {"123"}, {title: {"123"}}, None)
    assert result["hits"] == [dict(pmid="123", page=3, match="exact title after reference heading")]
    assert result["summary"]["recognized_reference_heading"] == 1


def test_native_item_binding_for_each_title():
    title = {
        "123": {
            "items": ["/0/External links/literature"],
            "pubmed": {"title": "A full native title for testing.", "vernaculartitle": "AB"},
        }
    }
    assert title_index({"123": ["/0/External links/literature"]}, title) == {
        "a full native title for testing": {"123"}
    }
    with pytest.raises(ValueError, match="native pointers"):
        title_index({"123": ["/1/External links/literature"]}, title)


@pytest.mark.parametrize(
    "uri",
    [
        "https://pubmed.ncbi.nlm.nih.gov.example.org/123",
        "https://example.org/pubmed/123",
        "ftp://pubmed.ncbi.nlm.nih.gov/123",
        "https://www.ncbi.nlm.nih.gov/pubmed/0",
        "https://doi.org/10.1234/",
    ],
)
def test_noncanonical_link_is_not_an_identifier(uri):
    assert uri_identifier(uri) == (None, None)


@pytest.mark.parametrize("value", ["", " ", "xyz"])
def test_empty_or_malformed_pilot_selector_fails_before_opening_inputs(
    tmp_path, monkeypatch, value
):
    argv = ["pdf-reader"]
    for flag in ("catalogue", "library", "positions", "native-database", "coordinates", "output"):
        argv.extend(["--" + flag, str(tmp_path / "absent")])
    argv.extend(["--database-sha256", "0" * 64, "--catalogue-sha256", "0" * 64, "--object", value])
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 2


@pytest.mark.parametrize("selector", [[], ["--object", "a" * 64]])
def test_changed_catalogue_cannot_hide_a_pdf(tmp_path, monkeypatch, selector):
    snapshot = tmp_path / "catalogue.json"
    genuine = b'{"record":{"media_type":"application/pdf"}}'
    snapshot.write_bytes(genuine.replace(b"application/pdf", b"text/plain"))
    argv = [
        "pdf-reader",
        "--catalogue",
        str(snapshot),
        "--catalogue-sha256",
        hashlib.sha256(genuine).hexdigest(),
    ]
    for flag in ("library", "positions", "native-database", "coordinates", "output"):
        argv.extend(["--" + flag, str(tmp_path / "absent")])
    argv.extend(["--database-sha256", "0" * 64, *selector])
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="enrolled digest"):
        main()
