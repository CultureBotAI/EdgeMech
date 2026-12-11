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
