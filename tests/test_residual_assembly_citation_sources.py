"""Check qualified GSS status handling in the September residual citation lookup."""

import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("VL; synonym, not recommended for medical use", "direct_synonym_to_correct_name"),
        ("VP; synonym of its species", "direct_gss_link_other_status"),
        ("VP; misspelling, not recommended for medical use", "direct_gss_link_other_status"),
    ],
)
def test_source_status_preserves_its_distinctions(monkeypatch, status, expected):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    module = importlib.import_module("triage_assembly_source_mismatches_20261209")
    source = {"status": status, "record_lnk": "2"}
    target = {"status": "VP; correct name, recommended for medical use", "record_lnk": ""}
    records = {"1": source, "2": target}
    assert module.gss_route("1", "2", records) == expected
    assert module.gss_route("2", "2", records) == "same_id"
    assert module.gss_route("3", "3", records) == "missing_gss_id"
    source["record_lnk"] = "3"
    assert module.gss_route("1", "2", records) == "no_direct_gss_link"
