"""Unit tests for scripts/fulltext_access.py legal full-text access ladder."""

from __future__ import annotations

import json
import sqlite3
import sys
import urllib.error
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import fulltext_access as fa  # noqa: E402


@pytest.mark.parametrize(
    ("stage", "discovered", "saved", "expected_exit"),
    [
        (False, False, False, 2),
        (False, True, False, 0),
        (True, False, False, 2),
        (True, True, False, 2),
        (True, True, True, 0),
    ],
)
def test_cli_reports_success_for_the_requested_operation(
    monkeypatch, tmp_path, capsys, stage, discovered, saved, expected_exit
):
    output = tmp_path / "article.pdf"
    if saved:
        output.write_bytes(b"%PDF-1.4\n")
    report = fa.AccessReport(
        doi="10.1000/example",
        fulltext_available=discovered,
        local_staged_path=str(output) if saved else None,
    )
    if stage and discovered and not saved:
        report.attempts.append(fa.AccessAttempt("stage_download", "error"))
    monkeypatch.setattr(fa, "check_availability", lambda **kwargs: report)
    argv = ["fulltext_access.py", "--doi", report.doi]
    if stage:
        argv.append("--stage")
    monkeypatch.setattr(sys, "argv", argv)

    assert fa.main() == expected_exit
    result = json.loads(capsys.readouterr().out)
    assert result["local_staged_path"] == report.local_staged_path
    assert result["fulltext_available"] is discovered
    if report.attempts:
        assert result["attempts"][0]["status"] == "error"


def test_user_agent_has_no_email_or_at_sign():
    """Standing agreement: never disclose an email address or @-token in User-Agent."""
    assert "@" not in fa.USER_AGENT
    assert "mailto" not in fa.USER_AGENT.lower()


def test_clean_doi():
    assert fa._clean_doi("https://doi.org/10.1016/S0021-9258(19)41496-8") == (
        "10.1016/S0021-9258(19)41496-8"
    )
    assert fa._clean_doi("http://dx.doi.org/10.1007/BF00408017") == "10.1007/BF00408017"
    assert fa._clean_doi("HTTPS://DOI.ORG/10.1038/nature01") == "10.1038/nature01"
    assert fa._clean_doi("DOI:10.1128/JB.00123-10") == "10.1128/JB.00123-10"
    assert fa._clean_doi("  doi:10.1128/JB.00123-10  ") == "10.1128/JB.00123-10"


def test_epmc_core_and_crossref_meta_normalize_doi_urls(monkeypatch):
    captured_urls: list[str] = []

    def fake_get_json(url: str, headers=None, timeout: int = 15):
        captured_urls.append(url)
        return {"resultList": {"result": []}, "message": {"title": ["Normalized"]}}

    monkeypatch.setattr(fa, "_http_get_json", fake_get_json)
    fa.epmc_core(doi="HTTPS://DX.DOI.ORG/10.1016/j.cell.2020.01.001")
    fa.crossref_meta("http://dx.doi.org/10.1016/j.cell.2020.01.001")
    assert len(captured_urls) == 2
    assert "https%3a" not in captured_urls[0].lower()
    assert "DOI%3A%2210.1016/j.cell.2020.01.001%22" in captured_urls[0]
    assert captured_urls[1] == "https://api.crossref.org/works/10.1016%2Fj.cell.2020.01.001"


def test_try_core_normalizes_doi_strips_key_and_escapes_quotes(monkeypatch):
    captured: list[tuple[str, dict | None]] = []

    def fake_get_json(url: str, headers=None, timeout: int = 15):
        captured.append((url, headers))
        return {"results": [{"downloadUrl": "https://core.ac.uk/download/pdf/123.pdf"}]}

    monkeypatch.setenv("CORE_API_KEY", "  secret-token  ")
    monkeypatch.setattr(fa, "_http_get_json", fake_get_json)

    hit = fa.try_core(doi="https://doi.org/10.1000/a\"b\\c")
    assert hit is not None
    url, _ = hit
    assert url == "https://core.ac.uk/download/pdf/123.pdf"
    req_url, req_headers = captured[0]
    assert req_headers == {"Authorization": "Bearer secret-token"}
    decoded_query = fa.urllib.parse.unquote(req_url)
    assert 'doi:"10.1000/a\\"b\\\\c"' in decoded_query


def _init_zotero_db(db_path: Path, att_key: str, att_path: str, doi_value: str) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE fields (fieldID INTEGER PRIMARY KEY, fieldName TEXT);
        CREATE TABLE itemDataValues (valueID INTEGER PRIMARY KEY, value TEXT);
        CREATE TABLE itemData (itemID INTEGER, fieldID INTEGER, valueID INTEGER);
        CREATE TABLE items (itemID INTEGER PRIMARY KEY, key TEXT);
        CREATE TABLE itemAttachments (
            itemID INTEGER PRIMARY KEY,
            parentItemID INTEGER,
            path TEXT,
            contentType TEXT
        );
        """
    )
    conn.execute("INSERT INTO fields VALUES (1, 'DOI');")
    conn.execute("INSERT INTO itemDataValues VALUES (10, ?);", (doi_value,))
    conn.execute("INSERT INTO itemData VALUES (100, 1, 10);")
    conn.execute("INSERT INTO items VALUES (100, 'PARENT01');")
    conn.execute("INSERT INTO items VALUES (200, ?);", (att_key,))
    conn.execute(
        "INSERT INTO itemAttachments VALUES (200, 100, ?, 'application/pdf');",
        (att_path,),
    )
    conn.commit()
    conn.close()


@pytest.mark.parametrize("destination_is_directory", [False, True])
def test_cli_stages_a_real_local_attachment_and_reports_write_failures(
    tmp_path, monkeypatch, capsys, destination_is_directory
):
    doi = "10.1000/example"
    zotero = tmp_path / "Zotero"
    attachment = zotero / "storage" / "ABCD1234" / "article.pdf"
    attachment.parent.mkdir(parents=True)
    attachment.write_bytes(b"%PDF-1.4 synthetic attachment")
    _init_zotero_db(zotero / "zotero.sqlite", "ABCD1234", "storage:article.pdf", doi)
    monkeypatch.setenv("ZOTERO_DATA_DIR", str(zotero))
    monkeypatch.setattr(fa, "_http_get_json", lambda *args, **kwargs: {})
    output = tmp_path / "staging" / "10.1000_example.pdf"
    if destination_is_directory:
        output.mkdir(parents=True)
    monkeypatch.setattr(
        sys, "argv", ["fulltext_access.py", "--doi", doi, "--stage", "--stage-dir", str(output.parent)]
    )

    exit_code = fa.main()
    result = json.loads(capsys.readouterr().out)
    assert result["best_rung"] == "zotero_local"
    assert result["best_url"] == attachment.resolve().as_uri()
    if destination_is_directory:
        assert exit_code == 2
        assert result["local_staged_path"] is None
        assert result["attempts"][-1]["rung"] == "stage_download"
        assert result["attempts"][-1]["status"] == "error"
        assert output.is_dir()
    else:
        assert exit_code == 0
        assert Path(result["local_staged_path"]).read_bytes() == attachment.read_bytes()


def test_try_zotero_local_finds_pdf_by_doi(tmp_path, monkeypatch):
    """Verify Rung 1 (Zotero local SQLite + storage directory) resolves local PDFs."""
    zotero_dir = tmp_path / "Zotero"
    storage_dir = zotero_dir / "storage" / "ABCD1234"
    storage_dir.mkdir(parents=True)
    pdf_path = storage_dir / "Markarian_1975.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake pdf content")

    db_path = zotero_dir / "zotero.sqlite"
    _init_zotero_db(
        db_path,
        "ABCD1234",
        "storage:Markarian_1975.pdf",
        "10.1016/S0021-9258(19)41496-8",
    )

    monkeypatch.setenv("ZOTERO_DATA_DIR", str(zotero_dir))
    hit = fa.try_zotero_local(doi="https://doi.org/10.1016/S0021-9258(19)41496-8")
    assert hit is not None
    url, note = hit
    assert url == f"file://{pdf_path.resolve()}"
    assert "ABCD1234" in note


@pytest.mark.parametrize(("route", "exit_code"), [("zotero_local", 0), ("zotero_local", 2), ("openalex_oa", 0), (None, 2)])
def test_cli_continues_after_initial_metadata_timeout(tmp_path, monkeypatch, capsys, route, exit_code):
    doi = "10.1000/test-id"
    zotero = tmp_path / "Zotero"
    attachment = zotero / "storage" / "ABCD1234" / "example.pdf"
    attachment.parent.mkdir(parents=True)
    attachment.write_bytes(b"%PDF-1.4 synthetic attachment")
    # A longer DOI must never win over an exact later route.
    stored_doi = "https://doi.org/" + (doi if route == "zotero_local" else doi + "-other")
    _init_zotero_db(zotero / "zotero.sqlite", "ABCD1234", "storage:example.pdf", stored_doi)
    monkeypatch.setenv("ZOTERO_DATA_DIR", str(zotero))
    for key in ("LBNL_LIBKEY_ID", "LBNL_LIBKEY_TOKEN", "LBNL_PROXY_PREFIX", "CORE_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    calls = []

    def request(url, **kwargs):
        calls.append(url)
        if url.startswith("https://www.ebi.ac.uk/"):
            raise TimeoutError("synthetic-private-transport-message")
        if url.startswith("https://api.openalex.org/") and route == "openalex_oa":
            assert url.endswith(doi)
            return {"best_oa_location": {"pdf_url": "https://example.invalid/open.pdf"}}
        return {}

    monkeypatch.setattr(fa, "_http_get_json", request)
    argv = ["fulltext_access.py", "--doi", doi]
    if route == "zotero_local":
        output = tmp_path / "staged"
        argv.extend(["--stage", "--stage-dir", str(output)])
        if exit_code == 2:
            (output / "10.1000_test-id.pdf").mkdir(parents=True)
    monkeypatch.setattr(sys, "argv", argv)
    assert fa.main() == exit_code
    captured = capsys.readouterr()
    assert "synthetic-private-transport-message" not in captured.out + captured.err
    report = json.loads(captured.out)
    assert (report["doi"], report["pmid"], report["pmcid"]) == (doi, None, None)
    assert report["best_rung"] == route
    assert report["fulltext_available"] is (route is not None)
    attempts = {item["rung"]: item for item in report["attempts"]}
    assert attempts["europe_pmc_metadata"]["status"] == "error"
    assert attempts["europe_pmc_metadata"]["note"] == "TimeoutError"
    assert attempts["europe_pmc"]["status"] == "skipped"
    assert sum(url.startswith("https://www.ebi.ac.uk/") for url in calls) == 1
    if route == "zotero_local" and exit_code == 0:
        assert Path(report["local_staged_path"]).read_bytes() == attachment.read_bytes()
    elif route == "zotero_local":
        assert attempts["stage_download"]["status"] == "error"
        assert report["local_staged_path"] is None


@pytest.mark.parametrize(("error", "reason"), [
    (urllib.error.URLError("private-url"), "URLError"),
    (ConnectionResetError("private-url"), "ConnectionResetError"),
    (urllib.error.HTTPError("private-url", 503, "private-reason", {}, None), "HTTPError 503"),
])
def test_metadata_outage_keeps_exact_pmid_for_later_rung(tmp_path, monkeypatch, error, reason):
    pmid = "12345"
    zotero = tmp_path / "Zotero"
    attachment = zotero / "storage" / "ABCD1234" / "example.pdf"
    attachment.parent.mkdir(parents=True)
    attachment.write_bytes(b"%PDF-1.4")
    _init_zotero_db(zotero / "zotero.sqlite", "ABCD1234", "storage:example.pdf", "10.1000/other")
    with sqlite3.connect(zotero / "zotero.sqlite") as db:
        db.execute("INSERT INTO fields VALUES (3, 'abstractNote'), (4, 'title')")
        db.execute("INSERT INTO itemDataValues VALUES (12, ?)", ("Citation\nPMID: 12345",))
        db.execute("INSERT INTO itemData VALUES (100, 3, 12), (100, 4, 12)")
        db.execute("INSERT INTO fields VALUES (2, 'extra')")
        db.execute("INSERT INTO itemData VALUES (100, 2, 11)")
        db.execute("INSERT INTO itemDataValues VALUES (11, 'PMID: 123456')")
    monkeypatch.setenv("ZOTERO_DATA_DIR", str(zotero))
    monkeypatch.delenv("CORE_API_KEY", raising=False)
    calls = []

    def request(url, **kwargs):
        calls.append(url)
        if url.startswith("https://www.ebi.ac.uk/"):
            raise error
        assert "/paper/PMID:12345?" in url
        return {"openAccessPdf": {"url": "https://example.invalid/pmid.pdf"}}

    monkeypatch.setattr(fa, "_http_get_json", request)
    report = fa.check_availability(pmid=pmid)
    assert len(calls) == 2
    assert report.doi is None and report.pmcid is None
    assert report.best_rung == "semantic_scholar"
    assert report.attempts[0] == fa.AccessAttempt("europe_pmc_metadata", "error", note=reason)
    assert "private-" not in repr(report)
    with sqlite3.connect(zotero / "zotero.sqlite") as db:
        db.execute("UPDATE itemDataValues SET value = ? WHERE valueID = 11", ("note\nPMID: 12345\nextra",))
    assert fa.try_zotero_local(pmid=pmid)[0] == attachment.resolve().as_uri()


@pytest.mark.parametrize("error", [
    ValueError("invalid query"), TypeError("programming error"),
    json.JSONDecodeError("invalid provider response", "invalid", 0),
    urllib.error.HTTPError("private-url", 400, "invalid query", {}, None),
])
def test_metadata_input_and_programming_errors_propagate(monkeypatch, error):
    def fail(url, **kwargs):
        raise error

    monkeypatch.setattr(fa, "_http_get_json", fail)
    with pytest.raises(type(error)) as caught:
        fa.check_availability(doi="10.1000/example")
    assert caught.value is error


def test_empty_metadata_result_remains_a_lookup_miss(tmp_path, monkeypatch):
    monkeypatch.setenv("ZOTERO_DATA_DIR", str(tmp_path))
    calls = []

    def request(url, **kwargs):
        calls.append(url)
        return {"resultList": {"result": []}}

    monkeypatch.setattr(fa, "_http_get_json", request)
    report = fa.check_availability(pmcid="PMC100000")
    assert len(calls) == 1
    assert report.pmcid == "PMC100000" and report.doi is None and report.pmid is None
    assert not any(item.rung == "europe_pmc_metadata" for item in report.attempts)
    assert fa.AccessAttempt("europe_pmc", "not_found") in report.attempts


def test_try_zotero_local_rejects_external_traversal_and_symlink_paths(tmp_path, monkeypatch):
    """Issue #27: reject non-storage: paths, .. traversal, and symlink escapes in Zotero."""
    zotero_dir = tmp_path / "Zotero"
    storage_dir = zotero_dir / "storage" / "ABCD1234"
    storage_dir.mkdir(parents=True)
    outside_pdf = tmp_path / "outside.pdf"
    outside_pdf.write_bytes(b"%PDF-1.4 outside")

    db_path = zotero_dir / "zotero.sqlite"
    monkeypatch.setenv("ZOTERO_DATA_DIR", str(zotero_dir))

    # 1. Absolute path without storage: prefix must be rejected
    _init_zotero_db(db_path, "ABCD1234", str(outside_pdf), "10.1000/ext")
    assert fa.try_zotero_local(doi="10.1000/ext") is None

    # 2. Relative .. traversal escaping storage_dir must be rejected
    db_path.unlink()
    _init_zotero_db(db_path, "ABCD1234", "storage:../../outside.pdf", "10.1000/trav")
    assert fa.try_zotero_local(doi="10.1000/trav") is None

    # 3. Symlinked PDF inside storage/<key>/ pointing outside must be rejected
    db_path.unlink()
    symlink_pdf = storage_dir / "linked.pdf"
    symlink_pdf.symlink_to(outside_pdf)
    _init_zotero_db(db_path, "ABCD1234", "storage:linked.pdf", "10.1000/sym")
    assert fa.try_zotero_local(doi="10.1000/sym") is None

    # 4. fetch_to_staging must also reject file:// outside ZOTERO_DATA_DIR/storage
    dest = tmp_path / ".temp" / "fulltext" / "out.pdf"
    with pytest.raises(ValueError, match="Zotero storage root"):
        fa.fetch_to_staging(f"file://{outside_pdf}", dest)


def test_try_epmc_fulltext_prefers_xml_when_oa():
    rec = {
        "pmcid": "PMC1234567",
        "isOpenAccess": "Y",
        "inEPMC": "Y",
    }
    hit = fa.try_epmc_fulltext(rec)
    assert hit is not None
    url, ctype, note = hit
    assert url == "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1234567/fullTextXML"
    assert ctype == "application/xml"
    assert "PMC1234567" in note


def test_try_openalex_oa_extracts_best_pdf(monkeypatch):
    def fake_get_json(url: str, headers=None, timeout: int = 15):
        assert "api.openalex.org/works/" in url
        return {
            "best_oa_location": {
                "pdf_url": "https://escholarship.org/content/qt123/qt123.pdf",
                "host_type": "repository",
            }
        }

    monkeypatch.setattr(fa, "_http_get_json", fake_get_json)
    hit = fa.try_openalex_oa("10.1016/S0021-9258(19)41496-8")
    assert hit is not None
    url, note = hit
    assert url == "https://escholarship.org/content/qt123/qt123.pdf"
    assert "repository" in note


def test_try_osti_finds_doe_record(monkeypatch):
    def fake_get_json(url: str, headers=None, timeout: int = 15):
        assert "osti.gov/api/v1/records" in url
        return [
            {
                "osti_id": "1999999",
                "links": [
                    {"rel": "fulltext", "href": "https://www.osti.gov/servlets/purl/1999999"}
                ],
            }
        ]

    monkeypatch.setattr(fa, "_http_get_json", fake_get_json)
    hit = fa.try_osti(doi="10.1038/s41564-023-01345-x")
    assert hit is not None
    url, note = hit
    assert url == "https://www.osti.gov/servlets/purl/1999999"
    assert "1999999" in note


def test_try_crossref_tdm_skips_elsevier_without_key_and_uses_with_key(monkeypatch):
    cr_msg = {
        "link": [
            {
                "URL": "https://api.elsevier.com/content/article/PII:S0021925819414968?httpAccept=text/xml",
                "content-type": "text/xml",
                "intended-application": "text-mining",
            }
        ]
    }
    monkeypatch.delenv("ELSEVIER_API_KEY", raising=False)
    monkeypatch.delenv("ELS_API_KEY", raising=False)
    assert fa.try_crossref_tdm("10.1016/S0021-9258(19)41496-8", cr_msg=cr_msg) is None

    monkeypatch.setenv("ELSEVIER_API_KEY", "dummy-key")
    hit = fa.try_crossref_tdm("10.1016/S0021-9258(19)41496-8", cr_msg=cr_msg)
    assert hit is not None
    url, note = hit
    assert "api.elsevier.com/content/article/doi/" in url
    assert "ELSEVIER_API_KEY" in note


def test_try_lbnl_library_proxy_prefix(monkeypatch):
    monkeypatch.delenv("LBNL_LIBKEY_ID", raising=False)
    monkeypatch.delenv("LBNL_LIBKEY_TOKEN", raising=False)
    monkeypatch.setenv("LBNL_PROXY_PREFIX", "https://ezproxy.lbl.gov/login?url=")
    hit = fa.try_lbnl_library("10.1007/BF00408017")
    assert hit is not None
    url, note = hit
    assert url == "https://ezproxy.lbl.gov/login?url=/https://doi.org/10.1007/BF00408017"
    assert "LBNL_PROXY_PREFIX" in note


def test_fetch_to_staging_blocks_references_cache(tmp_path):
    bad_dest = tmp_path / "references_cache" / "pdfs" / "10.1038_test.pdf"
    with pytest.raises(ValueError, match="references_cache"):
        fa.fetch_to_staging("https://example.org/paper.pdf", bad_dest)


def test_stage_fulltext_for_curation_guards_symlink_root_and_path_escape(tmp_path):
    """Issue #28: stage_fulltext_for_curation rejects symlinked output roots and path escapes."""
    real_root = tmp_path / "real_root"
    real_root.mkdir()
    symlink_root = tmp_path / "symlink_root"
    symlink_root.symlink_to(real_root, target_is_directory=True)

    with pytest.raises(NotADirectoryError, match="Symlinked"):
        fa.stage_fulltext_for_curation(
            "https://example.org/paper.pdf",
            "paper.pdf",
            output_root=symlink_root,
        )

    staging_root = tmp_path / ".temp" / "fulltext"
    staging_root.mkdir(parents=True)
    with pytest.raises(ValueError, match="escapes staging output root"):
        fa.stage_fulltext_for_curation(
            "https://example.org/paper.pdf",
            "../escaped.pdf",
            output_root=staging_root,
        )

    # Also reject staging inside tracked repo paths such as REPO_ROOT / "src" / "bad.pdf"
    with pytest.raises(ValueError, match="use .temp/fulltext/"):
        fa.fetch_to_staging("https://example.org/paper.pdf", fa.REPO_ROOT / "src" / "bad.pdf")


@pytest.mark.parametrize("payload", [b"", b"<html>Article landing page</html>"])
def test_staging_rejects_invalid_local_pdf_without_replacing_a_prior_copy(
    tmp_path, monkeypatch, payload
):
    zotero = tmp_path / "Zotero"
    source = zotero / "storage" / "ABCD1234" / "article.pdf"
    source.parent.mkdir(parents=True)
    source.write_bytes(payload)
    monkeypatch.setenv("ZOTERO_DATA_DIR", str(zotero))
    target = tmp_path / "staging" / "article.pdf"
    target.parent.mkdir()
    target.write_bytes(b"%PDF-1.4 preserved copy")

    ok, _, staged = fa.stage_fulltext_for_curation(
        source.as_uri(), target.name, output_root=target.parent
    )

    assert not ok
    assert staged is None
    assert target.read_bytes() == b"%PDF-1.4 preserved copy"


def test_fetch_to_staging_writes_pdf_to_temp(tmp_path, monkeypatch):
    class FakeResp:
        headers = {"Content-Type": "application/pdf"}

        def read(self):
            return b"%PDF-1.5 fake pdf payload"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(fa.urllib.request, "urlopen", lambda req, timeout=30: FakeResp())
    dest = tmp_path / ".temp" / "fulltext" / "10.1038_test.pdf"
    ok, msg = fa.fetch_to_staging("https://example.org/paper.pdf", dest)
    assert ok is True
    assert dest.exists()
    assert dest.read_bytes().startswith(b"%PDF-1.5")
    assert "Saved PDF" in msg

    # Verify stage_fulltext_for_curation end-to-end
    ok2, msg2, staged = fa.stage_fulltext_for_curation(
        "https://example.org/paper.pdf",
        "10.1038_staged.pdf",
        output_root=tmp_path / ".temp" / "fulltext",
    )
    assert ok2 is True
    assert staged == tmp_path / ".temp" / "fulltext" / "10.1038_staged.pdf"
    assert staged.read_bytes().startswith(b"%PDF-1.5")
    assert "Saved PDF" in msg2


def test_try_acs_figshare_si_resolves_handle(monkeypatch):
    def fake_get_json(url: str, headers=None, timeout: int = 15):
        if "doi.org/api/handles/10.1021/acssynbio.5b00123.s001" in url:
            return {
                "responseCode": 1,
                "values": [
                    {
                        "type": "URL",
                        "data": {
                            "value": (
                                "https://figshare.com/articles/journal_contribution/"
                                "Supporting_Information/12345678"
                            )
                        },
                    }
                ],
            }
        if "api.figshare.com/v2/articles/12345678" in url:
            return {
                "files": [
                    {
                        "name": "sb5b00123_si_002.xlsx",
                        "download_url": "https://ndownloader.figshare.com/files/99999998",
                    },
                    {
                        "name": "sb5b00123_si_001.pdf",
                        "download_url": "https://ndownloader.figshare.com/files/99999999",
                    },
                ]
            }
        return {}

    monkeypatch.setattr(fa, "_http_get_json", fake_get_json)
    assert fa.try_acs_figshare_si("10.1038/s41586-024-00001-1") is None
    hit = fa.try_acs_figshare_si("https://doi.org/10.1021/acssynbio.5b00123")
    assert hit is not None
    assert hit[0] == "https://ndownloader.figshare.com/files/99999999"
    hit_si = fa.try_acs_figshare_si("10.1021/acssynbio.5b00123.s001")
    assert hit_si is not None
    assert hit_si[0] == "https://ndownloader.figshare.com/files/99999999"

