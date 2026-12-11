"""Source-boundary controls for three journal metadata comparisons, 2026-12-11."""

import hashlib
import io
import json
import sys
from email.message import Message
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from read_journal_citation_head_20261211 import (  # noqa: E402
    Citation,
    ContentsLinks,
    capture,
    front_fields,
    head_bytes,
)
from seal_cnki_journal_metadata_20261211 import publication_doi  # noqa: E402


def test_head_stops_at_body_and_filters_abstract():
    raw = (b"<head><META name='citation_title' content='A title'><meta name='description' content='Summary'></head>"
           b"<body><meta name='citation_doi' content='10.1234/reference'></body>")
    parser = Citation()
    parser.feed(head_bytes(io.BytesIO(raw)).decode())
    assert parser.tags == [{"name": "citation_title", "content": "A title"}]


def test_control_citation_preserves_nested_title_text():
    raw = b'<div id="copy_CN">Title <i>one</i></div><p id="copy_EN">Title two</p>'
    fields, _ = front_fields(io.BytesIO(raw), "publisher-citations", "utf-8")
    assert fields == {"copy_CN": "Title one", "copy_EN": "Title two"}


def test_doi_from_an_abstract_is_excluded():
    raw = b'<span id="AbstractLabel">Abstract</span><span id="DOI">10.1234/reference</span>'
    with pytest.raises(ValueError, match="incomplete"):
        front_fields(io.BytesIO(raw), "publisher-doi", "utf-8")


def test_cnki_own_header_excludes_reference_and_other_header():
    raw = (b'<div class="other"><div class="paperDetail_doi">DOI: 10.1234/other</div></div>'
           b'<div class="paperDetail"><div class="paperDetail_vol">1, 2</div>'
           b'<div class="paperDetail_tt">Title</div><div class="paperDetail_author">Author</div>'
           b'<div class="paperDetail_author">Affiliation</div><div class="paperDetail_doi"><b>DOI:</b> 10.1234/example</div>'
           b'</div><div class="paperDetailCtrlZone"><div class="paperDetail_doi">DOI: 10.1234/ref</div></div>')
    fields, _ = front_fields(io.BytesIO(raw), "cnki-paper", "utf-8")
    assert fields["paperDetail_doi"] == "DOI: 10.1234/example"
    assert fields["paperDetail_author"] == "Author"
    with pytest.raises(ValueError, match="incomplete"):
        front_fields(io.BytesIO(raw.replace(b'<b>DOI:</b> 10.1234/example', b"").replace(
            b'<div class="paperDetail_doi"></div>', b"")), "cnki-paper", "utf-8")


def test_contents_doi_requires_same_article_link_and_title():
    site = "https://xbfm.cbpt.cnki.net/portal/journal/portal/client/paper/item"
    parser = ContentsLinks(site)
    parser.feed(f'<a href="{site}">Pam3Csk4 title</a><a href="https://example.org/other">Pam3Csk4 title</a>')
    assert len(parser.matches) == 1
    pages = {"issue-page2": {"matches": parser.matches}, "publisher-citation": {
        "url": site, "selected_elements": {"paperDetail_tt": "Pam3Csk4 title", "paperDetail_doi": "DOI: 10.1234/item"}
    }}
    assert publication_doi("26927383", pages) == "10.1234/item"
    pages["publisher-citation"]["url"] += "-other"
    with pytest.raises(ValueError, match="differ"):
        publication_doi("26927383", pages)


def test_bilingual_citation_fields_keep_only_declared_languages():
    reader = Citation()
    for attr, language in (("xml:lang", "cn"), ("lang", "en")):
        for name in ("citation_title", "citation_authors"):
            reader.feed(f'<meta name="{name}" content="value" {attr}="{language}" data-note="private">')
    assert reader.tags == [{"name": n, "content": "value", k: v}
                           for k, v in (("xml:lang", "cn"), ("lang", "en"))
                           for n in ("citation_title", "citation_authors")]


@pytest.mark.parametrize("url", [
    "https://example.invalid/portal/journal/portal/client/paperPage_list?year=2016&issue=02",
    "https://xbfm.cbpt.cnki.net/portal/journal/portal/client/paperPage_list?year=2016&issue=03",
    "https://xbfm.cbpt.cnki.net/portal/journal/portal/client/paperPage_list?year=2016&issue=02&extra=1",
])
def test_catalogue_route_precedes_opener(monkeypatch, tmp_path, url):
    monkeypatch.setattr("read_journal_citation_head_20261211.build_opener", lambda *args: pytest.fail("network probe"))
    with pytest.raises(ValueError, match="catalogue"):
        capture(url, tmp_path / "unused", "issue-contents")


def test_redirect_capture_preserves_safe_scope_and_binds_full_target(monkeypatch, tmp_path):
    response = io.BytesIO(b"<head><title>record</title></head>")
    response.status = 200
    response.headers = Message()
    response.headers["Content-Type"] = "text/html; charset=utf-8"

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == "https://example.invalid/metadata?opaque=sample"
            return response

    monkeypatch.setattr("read_journal_citation_head_20261211.build_opener", lambda *args: Opener())
    target = "https://example.invalid/metadata?opaque=sample"
    out = tmp_path / "source.json"
    capture(target, out, "head", display_url="https://resolver.invalid/id", redirect_receipt_sha256="a" * 64)
    saved = json.loads(out.read_bytes())
    assert saved["url"] == "https://resolver.invalid/id"
    assert saved["requested_origin_path"] == "https://example.invalid/metadata"
    assert saved["requested_url_sha256"] == hashlib.sha256(target.encode()).hexdigest()
    assert saved["redirect_receipt_sha256"] == "a" * 64
    assert b"opaque" not in out.read_bytes()
