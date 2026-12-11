import importlib
from pathlib import Path

import pytest


def test_external_fields_preserve_observations_and_ambiguity(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    audit = importlib.import_module("resolve_bacdive_pmid_only_med_20261211")
    evidence = {
        "1": {"a": " 10.1234/X "},
        "2": {"b": False, "c": "10.4321/Z"},
        "3": {"d": "10.1234/x", "e": "10.4321/Z"},
        "4": {"f": None, "g": "   "},
    }
    rows, counts = audit.summarize(set("12345"), evidence, {"10.1234/x"}, {})
    assert rows["1"]["med_doi_by_response_sha256"] == {"a": " 10.1234/X "}
    assert rows["2"]["malformed_doi_response_sha256"] == ["b"]
    assert [rows[str(i)]["status"] for i in range(1, 6)] == [
        "one_reported_doi",
        "malformed_reported_doi",
        "multiple_reported_doi_keys",
        "med_without_reported_doi",
        "no_returned_med_record",
    ]
    assert counts["distinct_unambiguous_reported_keys"] == 1
    assert counts["distinct_unambiguous_keys_in_literal_roster"] == 1
    assert counts["distinct_unambiguous_keys_outside_literal_roster"] == 0


@pytest.mark.parametrize("value", [0, [], {}, "not-an-identifier"])
def test_malformed_provider_value_is_replayable(monkeypatch, value):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    audit = importlib.import_module("resolve_bacdive_pmid_only_med_20261211")
    rows, _ = audit.summarize({"1"}, {"1": {"x": value}}, set(), {})
    assert rows["1"]["status"] == "malformed_reported_doi"
    assert rows["1"]["med_doi_by_response_sha256"] == {"x": value}
