"""Distinguish a DOI on a BacDive assertion from the LPSN DOI and PMID endpoints."""

import importlib
import sys
from pathlib import Path

import pytest


def test_doi_is_a_field_citation_or_a_publication_endpoint(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("trace_lewin_release_citations_20261210")
    field = {"subject": reader.STRAIN, "object": "CHEBI:85146", "predicate": "METPO:2000002",
             "publications": reader.DOI_NODE + "|https://bacdive.dsmz.de/strain/5499",
             "primary_knowledge_source": "infores:bacdive"}
    assert reader.citation_role(field) == "strain_assimilation_field"
    for paper_id in (reader.DOI_NODE, reader.PMID_NODE):
        endpoint = {"subject": "lpsn:775397", "object": paper_id, "predicate": "biolink:close_match",
                    "publications": "", "primary_knowledge_source": "infores:lpsn"}
        assert reader.citation_role(endpoint) == "lpsn_publication_endpoint"
    for changed in ({"publications": reader.DOI_NODE + "0"}, {"primary_knowledge_source": "infores:lpsn"}):
        with pytest.raises(ValueError):
            reader.citation_role({**field, **changed})


def test_refuse_changed_pilot_before_any_source_scan(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("trace_lewin_release_citations_20261210")
    pilot = tmp_path / "pilot.json"
    pilot.write_text("{}")
    out = tmp_path / "full.json"
    monkeypatch.setattr(sys, "argv", ["trace", "--data", str(tmp_path), "--root", str(tmp_path),
                                      "--verified-pilot", str(pilot), "--out", str(out)])
    monkeypatch.setattr(reader, "trace", lambda *args: pytest.fail("Expanded scan began before verification"))
    with pytest.raises(ValueError, match="Digest differs"):
        reader.main()
    assert not out.exists()


def test_refuse_permissive_existing_report_on_identical_retry(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("trace_lewin_release_citations_20261210")
    out = tmp_path / "pilot.json"
    out.write_bytes(b"{}\n")
    out.chmod(0o644)
    monkeypatch.setattr(sys, "argv", ["trace", "--data", str(tmp_path), "--root", str(tmp_path), "--out", str(out)])
    monkeypatch.setattr(reader, "trace", lambda *args: {})
    with pytest.raises(ValueError, match="private"):
        reader.main()
