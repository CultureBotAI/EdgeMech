"""Scope and source-namespace checks for the offline work holdings audit."""

import importlib
from pathlib import Path

import pytest


def test_source_specific_identifier_routes(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("check_external_med_work_holdings_20261211")
    ids = {"identifiers": ["pmid:11", "DOI:10.1234/ABC", "source:pubmed:12", "doi:10.1234/xy"]}
    assert reader.catalog_routes(ids, "11", "10.1234/abc") == ["doi", "pmid"]
    assert reader.catalog_routes(ids, "12", "10.1234/different") == []
    with pytest.raises(ValueError, match="Invalid record pin"):
        reader.work_measurement("11", "10.1234/abc", {"bad": ids}, Path("."))


def test_invalid_control_prevents_remaining_payload_probes(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("check_external_med_work_holdings_20261211")
    probes = []

    def measure(pmid, doi, catalog, root):
        probes.append(pmid)
        return {"pmid": pmid, "doi": doi, "matches": []}

    monkeypatch.setattr(reader, "work_measurement", measure)
    stamp = "2026-12-11T00:00:00+00:00"
    expected = {"pmid": "2", "doi": "10.1234/control", "matches": []}
    path = tmp_path / "pilot.json"
    data = {"started": stamp, "finished": stamp, "scope": "pilot", "plan": "pin", "works": []}
    path.write_bytes(reader.encoded(data))
    args = (
        {"1": ("10.1234/other", []), "2": ("10.1234/control", [])},
        "2",
        {},
        tmp_path,
        "pin",
        path,
        stamp,
    )
    with pytest.raises(ValueError, match="Control differs before batch"):
        reader.measure_full(*args)
    assert probes == ["2"]
    probes.clear()
    data["works"] = [expected]
    path.write_bytes(reader.encoded(data))
    assert reader.measure_full(*args)[1] == expected
    assert probes == ["2", "1"]
