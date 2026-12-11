"""Test the December 11, 2026 offline comparison with synthetic, private source files."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts/adhoc"))
import compare_publisher_openalex_abstract_20261211 as cc  # noqa: E402

DOI = "10.1099/example"
TITLE = "Synthetic work"
URL = f"https://www.microbiologyresearch.org/content/journal/ijsem/{DOI}"


def files(directory, monkeypatch, *, transcription="ＯＮＥ\u2003two.\n", index=None,
          doi=DOI, url=URL, kind=cc.COMPLETE_ABSTRACT):
    abstract = directory / "capture.txt"
    abstract.write_bytes(transcription.encode())
    source = {"doi": doi, "title": TITLE, "source_file": abstract.name, "sha256": cc.digest(abstract.read_bytes()),
              "size_bytes": abstract.stat().st_size, "publisher_url": url, "capture_kind": kind,
              "access": "Rendered article", "extent": "Entire displayed abstract",
              "observed_no_later_than_utc": "2026-12-11 00:00:00 UTC"}
    provenance = directory / "source.json"
    provenance.write_bytes(cc.encoded(source))
    work = {"abstract_inverted_index": {"two.": [1], "One": [0]} if index is None else index,
            "id": "https://openalex.org/W42", "doi": "https://doi.org/" + doi, "title": TITLE}
    body = json.dumps(work)
    raw = cc.encoded({"body_utf8": body, "body_sha256": cc.digest(body.encode()), "request": cc.endpoint(doi),
                      "status": 200, "error": None})
    responses = directory / "responses"
    responses.mkdir()
    (responses / (cc.digest(doi.encode()) + ".json")).write_bytes(raw)
    row = {"work_id": work["id"], "returned_title": TITLE, "returned_doi": work["doi"],
           "source_receipt_sha256": cc.digest(raw), "source_body_sha256": cc.digest(body.encode()),
           "state": "indexed_abstract", "indexed_text_sha256": cc.digest(b"One two."), "indexed_characters": 8,
           "indexed_utf8_bytes": 8, "token_positions": 2, "distinct_tokens": 2}
    if index == {}:
        row.update(state="no_indexed_abstract", indexed_text_sha256=None)
    inventory = cc.encoded({"rows": {doi: row}})
    (directory / "full.json").write_bytes(inventory)
    monkeypatch.setattr(cc, "INVENTORY", cc.digest(inventory))
    return abstract, provenance


@pytest.mark.parametrize(("transcription", "match"), [
    ("ＯＮＥ\u2003two.\r\n", True), ("ＯＮＥ\u2003two!\n", False), ("one", False), ("one two. extra", False)
])
def test_complete_strings_and_private_replay(tmp_path, monkeypatch, transcription, match):
    abstract, source = files(tmp_path, monkeypatch, transcription=transcription)
    output = tmp_path / "result.json"
    monkeypatch.setattr(sys, "argv", ["compare", "--verified", str(tmp_path), "--doi", DOI, "--abstract",
                                     str(abstract), "--source", str(source), "--out", str(output)])
    cc.main()
    data = output.read_bytes()
    result = json.loads(data)
    assert result["concordant"] is match
    assert result["status"] == ("match" if match else "mismatch")
    assert result["publisher"]["transcription"]["sha256"] == cc.digest(transcription.encode())
    assert b"One two." not in data and b"Entire displayed abstract" not in data
    cc.main()
    assert output.read_bytes() == data


@pytest.mark.parametrize(("field", "value"), [
    ("doi", "10.0000/other"), ("title", "Unrelated"), ("source_file", "other.txt"),
    ("sha256", "0" * 64), ("size_bytes", 0), ("extent", ""),
    ("publisher_url", URL.replace(DOI, "10.1099/other")),
    ("publisher_url", "https://openalex.org/W42"),
    ("publisher_url", "https://www.microbiologyresearch.org/terms-conditions"),
    ("capture_kind", "partial_rendered_abstract"),
])
def test_reject_unbound_primary_evidence(tmp_path, monkeypatch, field, value):
    abstract, source = files(tmp_path, monkeypatch)
    source.write_bytes(cc.encoded({**json.loads(source.read_bytes()), field: value}))
    with pytest.raises(ValueError):
        cc.compare(tmp_path, DOI, abstract, source)


def test_missing_or_gapped_positions_are_distinct(tmp_path, monkeypatch):
    for name, index in (("missing", {}), ("gapped", {"One": [0], "two.": [2]})):
        directory = tmp_path / name
        directory.mkdir()
        abstract, source = files(directory, monkeypatch, index=index)
        if name == "missing":
            result = cc.compare(directory, DOI, abstract, source)
            assert result["concordant"] is None and result["status"] == "no_indexed_abstract"
            assert result["comparison_scope"] == "no indexed text available for comparison"
        else:
            with pytest.raises(ValueError, match="Gapped"):
                cc.compare(directory, DOI, abstract, source)


def test_reject_substituted_raw_receipt(tmp_path, monkeypatch):
    abstract, source = files(tmp_path, monkeypatch)
    next((tmp_path / "responses").glob("*.json")).write_bytes(b"{}")
    with pytest.raises(ValueError, match="digest"):
        cc.compare(tmp_path, DOI, abstract, source)


def test_keep_primary_query_and_text_fragment_in_private_metadata(tmp_path, monkeypatch):
    abstract, source = files(tmp_path, monkeypatch)
    annotated = URL + "?view=private-value#:~:text=private-passage"
    source.write_bytes(cc.encoded({**json.loads(source.read_bytes()), "publisher_url": annotated}))
    result = cc.compare(tmp_path, DOI, abstract, source)
    assert result["publisher"]["publisher_url"] == URL
    assert result["publisher"]["source_metadata_sha256"] == cc.digest(source.read_bytes())
    assert b"private-value" not in cc.encoded(result) and b"private-passage" not in cc.encoded(result)


def test_a_partial_capture_cannot_supply_the_complete_abstract_declaration(tmp_path, monkeypatch):
    abstract, source = files(tmp_path, monkeypatch, transcription="One")
    metadata = json.loads(source.read_bytes())
    del metadata["capture_kind"]
    source.write_bytes(cc.encoded({**metadata, "extent": "First word only", "access": "Search snippet"}))
    with pytest.raises(ValueError, match="attestation"):
        cc.compare(tmp_path, DOI, abstract, source)


OUP_DOI = "10.1111/j.1574-6968.1992.tb05081.x"
OUP_PDF = "https://academic.oup.com/femsle/article-pdf/93/2/147/19091476/93-2-147.pdf"
OUP_HTML = "https://academic.oup.com/femsle/article/93/2/147/19091476"
PDF_KIND = "complete_publisher_pdf_summary"


@pytest.mark.parametrize(("url", "kind"), [(OUP_PDF, PDF_KIND), (OUP_HTML, cc.COMPLETE_ABSTRACT)])
def test_oup_complete_captures_preserve_their_source_kind(tmp_path, monkeypatch, url, kind):
    abstract, source = files(tmp_path, monkeypatch, doi=OUP_DOI, url=url, kind=kind)
    result = cc.compare(tmp_path, OUP_DOI, abstract, source)
    assert result["concordant"] is True
    assert result["publisher"]["publisher_url"] == url and result["publisher"]["capture_kind"] == kind
    assert result["publisher"]["source_metadata_sha256"] == cc.digest(source.read_bytes())


@pytest.mark.parametrize(("doi", "url", "kind"), [
    ("10.1111/other", OUP_PDF, PDF_KIND),
    (OUP_DOI, OUP_PDF, cc.COMPLETE_ABSTRACT),
    (OUP_DOI, OUP_HTML, PDF_KIND),
    (OUP_DOI, OUP_PDF + "?download=1", PDF_KIND),
    (OUP_DOI, OUP_PDF + "#page=1", PDF_KIND),
    (OUP_DOI, OUP_PDF.replace("/19091476/", "/19091477/"), PDF_KIND),
    (OUP_DOI, OUP_PDF.replace("academic.oup.com", "journal.example"), PDF_KIND),
])
def test_oup_pdf_attestation_is_exclusive_to_its_doi_and_exact_route(doi, url, kind):
    with pytest.raises(ValueError):
        cc.publisher_locator(doi, url, kind)
