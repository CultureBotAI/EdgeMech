"""Test DOI agency evidence without network access or inferred publication roles."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import replay_residual_doi_registration_agencies_20261211 as replay


def test_distinct_agencies_and_negative_statuses_are_preserved():
    ids = [f"10.9999/{i}" for i in range(6)]
    records = [{"DOI": ids[1], "RA": "JaLC"}, {"DOI": ids[0], "RA": "DataCite"},
               {"DOI": ids[2], "status": "DOI does not exist"}, {"DOI": ids[3], "status": "Invalid DOI"},
               {"DOI": ids[4], "status": "Service-specific unknown status"}]
    result = replay.read_rows(json.dumps(records), ids)
    assert [result[doi]["state"] for doi in ids] == [
        "agency_returned", "agency_returned", "doi_does_not_exist", "invalid_doi", "unknown_response", "not_returned"]
    assert [result[d]["agency"] for d in ids[:2]] == ["DataCite", "JaLC"]
    assert result[ids[4]]["raw_status"] == records[-1]["status"]
    assert result[ids[0]]["result_index"] == 1


@pytest.mark.parametrize("item", [
    {"DOI": "10.9999/other", "RA": "Crossref"}, {"DOI": "10.9999/unit", "RA": True},
    {"DOI": "10.9999/unit", "RA": "Crossref", "status": "DOI does not exist"},
])
def test_foreign_or_conflicting_items_reject(item):
    with pytest.raises(ValueError):
        replay.read_rows(json.dumps([item]), ["10.9999/unit"])


@pytest.mark.parametrize("pilot_item", [
    {"RA": "DataCite"}, {"status": "DOI does not exist"}, {"status": "Unknown"}, {},
])
def test_only_a_reopened_agency_control_can_unlock_full(monkeypatch, tmp_path, pilot_item):
    docs = {replay.PILOT: {"state": "not_returned"}}
    docs.update({f"10.9999/{i}": {"state": "not_returned"} for i in range(41)})
    docs.update({f"10.8888/{i}": {"state": "crossref_registered"} for i in range(45)})
    source = tmp_path / "source.json"
    source.write_bytes(replay.encoded({"by_doi": docs, "counts": {"crossref_registered": 45, "not_returned": 42},
                                      "outside_selection": []}))
    monkeypatch.setattr(replay, "SOURCE", replay.digest(source.read_bytes()))

    def run(phase, receipts=None):
        args = ["ra", phase, "--source", str(source), "--out", str(tmp_path)]
        if receipts is not None:
            path = tmp_path / "receipts.json"
            path.write_bytes(replay.encoded({"pages": receipts}))
            args += ["--receipts", str(path), "--receipts-sha256", replay.digest(path.read_bytes())]
        monkeypatch.setattr(sys, "argv", args)
        replay.main()

    run("plan")
    plan = json.loads((tmp_path / "plan.json").read_bytes())
    receipts = []
    for page in plan["pages"]:
        path = tmp_path / f"page-{page['page']}.json"
        raw = replay.encoded([{"DOI": doi, "RA": "DataCite"} for doi in page["requested"]])
        if page["page"] == 0:
            raw = replay.encoded([{"DOI": replay.PILOT, **pilot_item}])
        path.write_bytes(raw)
        receipts.append({"url": page["url"], "path": path.name, "sha256": replay.digest(raw)})
    assert [len(p["requested"]) for p in plan["pages"]] == [1, 8, 8, 8, 8, 8, 1]
    run("pilot", receipts[:1])
    if "RA" not in pilot_item:
        with pytest.raises(ValueError, match="did not return a registration agency"):
            run("full", receipts)
        assert not (tmp_path / "full.json").exists()
        return
    run("full", receipts)
    assert json.loads((tmp_path / "full.json").read_bytes())["registration_agencies"] == {"DataCite": 42}
    path = tmp_path / receipts[0]["path"]
    path.write_text(json.dumps([{"DOI": replay.PILOT, "RA": "other"}]))
    receipts[0]["sha256"] = replay.digest(path.read_bytes())
    with pytest.raises(ValueError, match="Saved pilot"):
        run("full", receipts)
