"""Verify the boundaries between article identifiers and citation text."""

import io
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import read_ncbi_taxonomy_citation_identifiers_20261212 as audit


def citation(typed, old, url, text):
    return "\t|\t".join(["73", "key", typed, old, url, text, "1 \t|\n"]).encode()


def test_competing_numeric_roles_and_article_title_remain_separate():
    raw = citation("123", "456", "https://doi.org/10.1000/other", "Reference to a coastal study.")
    result = audit.search(
        io.BytesIO(raw), {"456", "123"}, [("999", "title", audit.title_key("Coastal—study"))]
    )
    assert [row["pmid"] for row in result["numeric"]] == ["123", "456"]
    (hit,) = result["titles"]
    assert (hit["pmid"], hit["pubmed_id"], hit["medline_id"]) == ("999", "123", "456")
    assert hit["line_sha256"] == audit.digest(raw)


def test_identifier_match_does_not_require_doi_and_title_needs_a_whole_word():
    raw = citation("0", "123", "", "First study") + citation(
        "0", "0", "doi:10.1234/x", "First study"
    )
    result = audit.search(io.BytesIO(raw), {"123"}, [("123", "title", audit.title_key("stud"))])
    assert len(result["numeric"]) == 1
    assert result["numeric"][0]["citation_url"] == ""
    assert result["doi_prefix_rows"] == 1
    assert result["titles"] == []


def test_modified_pilot_rejected_before_sources(tmp_path, monkeypatch):
    saved = tmp_path / "pilot.json"
    saved.write_bytes(b"{}")
    saved.chmod(0o600)
    monkeypatch.setattr(audit, "measure", lambda *args: pytest.fail("Population opened"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "reader",
            "--root",
            str(tmp_path),
            "--taxdump",
            "archive",
            "--out",
            str(tmp_path / "full.json"),
            "--verified-pilot",
            str(saved),
        ],
    )
    with pytest.raises(ValueError, match="digest"):
        audit.main()


@pytest.mark.parametrize(
    ("locator", "accepted"),
    [
        ("doi:10.1234/x", True),
        ("https://doi.org/10.123456789/y", True),
        ("110.1234/x", False),
        ("a10.1234/x", False),
        ("10.1234567890/x", False),
        ("10.１２３４/x", False),
        ("10.123/x", False),
    ],
)
def test_doi_prefix_boundary(locator, accepted):
    assert bool(audit.PREFIX.search(locator)) == accepted


def test_rejected_pilot_file_types(tmp_path, monkeypatch):
    data = b"{}"
    monkeypatch.setattr(audit, "PILOT_SHA", audit.digest(data))
    path = tmp_path / "pilot"
    path.write_bytes(data)
    path.chmod(0o600)
    assert audit.read_pilot(path) == data
    link = tmp_path / "symlink"
    link.symlink_to(path)
    with pytest.raises(OSError):
        audit.read_pilot(link)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private regular"):
        audit.read_pilot(path)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo, 0o600)
    with pytest.raises(ValueError, match="private regular"):
        audit.read_pilot(fifo)
