"""Verify the boundaries between article identifiers and citation text."""

import io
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
