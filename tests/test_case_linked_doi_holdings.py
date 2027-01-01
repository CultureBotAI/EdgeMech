"""Regression tests for the dated case/holdings intersection, 2026-12-12."""

import importlib
import sys
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("case_linked_doi_holdings_20261212")


def test_external_negative_is_dated_and_outside_native_scan(reader):
    key = "10.1000/example"
    times = {host: {"external": "earlier", "native": "later"} for host in reader.HOSTS}
    source = {key: ("1", "journal", {})}
    row = reader.work_row(key, {}, {key: {"authored": 2}}, set(), source, {}, times)
    assert row["authored_endpoint_mentions"] == 2
    assert row["standard_link"] == 0
    assert row["external_pair_pmid"] == "1"
    for host in reader.HOSTS:
        assert row[f"{host}_verified"] == row[f"{host}_body"] == 0
        assert row[f"{host}_native_scan_verified"] == "unknown"
        assert row[f"{host}_observation_utc"] == "earlier"


@pytest.mark.parametrize(
    "keys",
    [
        ["10.1000/example", "10.1000/example"],
        ["10.1000/example "],
        ["DOI:10.1000/example"],
    ],
)
def test_duplicate_or_malformed_doi_refused(reader, keys):
    with pytest.raises(ValueError):
        reader.distinct(keys)


def test_reports_cannot_cross_hosts(reader):
    with pytest.raises(ValueError, match="host or work table"):
        reader.external_pairs({"node": "m5", "table_sha256": "same"}, "m1", set(), "same")


def test_saved_pilot_is_checked_before_opening_population_inputs(reader, tmp_path, monkeypatch):
    (tmp_path / "pilot.json").write_bytes(b"{}")
    monkeypatch.setattr(
        sys,
        "argv",
        ["reader", "full", "--inputs", str(tmp_path / "absent"), "--out", str(tmp_path)],
    )
    with pytest.raises(ValueError, match="digest mismatch"):
        reader.main()
    assert not (tmp_path / "works.tsv").exists()
