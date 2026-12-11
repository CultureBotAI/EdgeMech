"""Test bibliographic page and holdings boundaries for the native citation join."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("join_pmid_only_citation_items_20261211")


def test_outside_roster_has_unmeasured_holdings(reader):
    assert reader.held("10.1234/outside", {"10.1234/inside"}, {}) is None
    assert reader.held("10.1234/inside", {"10.1234/inside"}, {}) == {"m1": [], "m5": []}


def test_page_pointer_belongs_to_same_med_identity(reader, tmp_path):
    records = [
        {"source": "PPR", "id": "12", "pmid": "12", "doi": "10.1234/foreign"},
        {"source": "MED", "id": "12", "pmid": "12", "doi": "10.1234/own"},
    ]
    path = tmp_path / "page.json"
    path.write_text(json.dumps({"resultList": {"result": records}}))
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    provider = {
        "pages": [{"sha256": pin, "file": path.name}],
        "by_pmid": {"12": {"med_doi_by_response_sha256": {pin: "10.1234/own"}}},
    }
    evidence, _ = reader.page_index(provider, tmp_path, "")
    assert evidence["12"][pin]["result_pointer"] == "/resultList/result/1"
    provider["by_pmid"]["12"]["med_doi_by_response_sha256"][pin] = "10.1234/foreign"
    with pytest.raises(ValueError, match="MED page evidence differs"):
        reader.page_index(provider, tmp_path, "")


@pytest.mark.parametrize(
    "field", ["distinct_pmids", "distinct_native_records", "items_by_role_and_med_status"]
)
def test_saved_pilot_summary_is_checked(reader, field):
    row = {
        "pmid": reader.PILOT,
        "source_role": "bibliography",
        "med_status": "one_reported_doi",
        "bacdive_id": 12,
        "med_results_by_page_sha256": {"page": {}},
    }
    full = reader.report("full", {"provider": "full-pin"}, [row], {"page": "source"})
    pilot = reader.report(
        "pilot", {"provider": reader.PROVIDER["pilot"]}, [row], {"page": "source"}
    )
    reader.verify_pilot(pilot, full)
    if field == "items_by_role_and_med_status":
        pilot[field]["bibliography"]["one_reported_doi"] = True
    else:
        pilot[field] = 1.0
    with pytest.raises(ValueError, match="Saved control differs"):
        reader.verify_pilot(pilot, full)
