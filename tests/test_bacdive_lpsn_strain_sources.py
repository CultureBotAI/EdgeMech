"""Preserve original, accepted and list-level publication roles on the September nomenclature replay."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import bacdive_lpsn_bibliography_20261211 as bibliography  # noqa: E402
import trace_bacdive_lpsn_strain_sources_20261211 as trace  # noqa: E402


def source(block, names):
    records = {"1": {"status": "synonym", "record_lnk": "2"},
               "2": {"status": "correct name", "record_lnk": ""}}
    raw = {"Name and taxonomic classification": {"LPSN": block},
           "General": {"doi": "10.1234/v1"}, "External links": {"literature": {"DOI": "10.1234/paper"}},
           "Reference": [{"@id": 7, "doi/url": "10.1234/database"},
                         {"@id": 7, "doi/url": "10.1234/unresolved"}]}
    return bibliography.source_record(19, raw, "2", names, records)


def test_source_field_fallback_and_unresolved_ref_items():
    r = source({"full scientific name": "<i>G s</i> Author 1920", "@ref": [7, 8]}, {"G s": ["1"]})
    assert r["name_field"] == "/19/Name and taxonomic classification/LPSN/full scientific name"
    assert r["disposition"] == "redirected_correct" and r["gss_matches"][0]["chain"] == ["1", "2"]
    assert [len(v["candidates"]) for v in r["field_references"]] == [2, 0]
    assert sorted(v["role"] for v in r["record_doi_occurrences"]) == [
        "bibliography_doi", "record_doi", "reference_doi", "reference_doi"]


def test_distinct_name_rows_converging_remain_ambiguous_and_missing_name_stays_unknown():
    names = {"G s": ["1", "2"]}
    assert source({"species": "G s"}, names)["disposition"] == "ambiguous_name"
    assert source({"species": "G unknown", "full scientific name": "G s"}, names)["disposition"] == "no_name_match"
    assert source({}, names)["name_field"] is None


def test_dead_end_is_retained_under_its_original_id():
    records = {"1": {"status": "", "record_lnk": "2"}, "2": {"status": "", "record_lnk": "1"}}
    assert bibliography.lineage("1", records) == ("1", ["1", "2"], "retained_noncurrent")


def test_original_list_and_emendation_remain_distinct():
    result = bibliography.authority_record(
        {"id": 123, "publication_text": "A citation without DOI",
         "ijsem_list_doi": "10.1234/list", "emendations": [{"publication_doi": "10.1234/change"}]}, "123")
    assert "publication_doi" not in result
    assert result["ijsem_list_doi"] == "10.1234/list"
    assert result["emendations"] == [{"index": 0, "publication_doi": "10.1234/change"}]
    with pytest.raises(ValueError, match="different taxon"):
        bibliography.authority_record({"id": 123}, "13")


def test_wrong_pilot_bytes_raise_before_source_expansion(tmp_path, monkeypatch):
    pilot = tmp_path / "pilot"
    pilot.write_bytes(b"changed")
    monkeypatch.setattr(trace, "run", lambda *_: pytest.fail("entered expansion"))
    args = ["audit", "--kg", ".", "--scope", ".", "--archive", ".", "--publications", "none",
            "--out", "unused", "--ordinal", "1", "--verified-pilot", str(pilot)]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(ValueError, match="SHA-256"):
        trace.main()
