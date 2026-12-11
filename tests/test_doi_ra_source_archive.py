"""Check that only successful transfers for the planned URL can enter the archive."""

import json
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import archive_doi_ra_responses_20261211 as archive
import replay_residual_doi_registration_agencies_20261211 as replay


@pytest.mark.parametrize("alteration", [
    {}, {"method": "POST"}, {"http_code": 200.0}, {"exitcode": False},
    {"url_effective": "https://example.org"}, {"url": "https://example.org"},
    {"num_redirects": 1}, {"size_download": -1},
])
def test_transfer_binding(tmp_path, alteration):
    unit = {"page": 0, "requested": [archive.PILOT], "url": "https://doi.org/doiRA/" + archive.PILOT}
    body = json.dumps([{"DOI": archive.PILOT, "RA": "DataCite"}]).encode()
    (tmp_path / "responses").mkdir()
    (tmp_path / "responses/0.json").write_bytes(body)
    meta = {"url": unit["url"], "url_effective": unit["url"], "method": "GET",
            "num_redirects": 0, "http_code": 200,
            "size_download": len(body), "exitcode": 0, **alteration}
    (tmp_path / "transfer-0.json").write_text(json.dumps(meta))
    (tmp_path / "started-0.utc").write_text("2026-12-11T00:01:00Z\n")
    (tmp_path / "ended-0.utc").write_text("2026-12-11T00:01:02Z\n")
    if alteration:
        with pytest.raises(ValueError, match="Transfer receipt"):
            archive.read_page(tmp_path, unit)
        return
    record, saved, rows = archive.read_page(tmp_path, unit)
    assert saved == body and record["sha256"] == archive.digest(body)
    assert rows[archive.PILOT]["agency"] == "DataCite"


def test_archive_contains_only_exact_source_pages_and_manifest(tmp_path, monkeypatch):
    omitted = [archive.PILOT] + [f"10.9999/a{i}" for i in range(41)]
    states = {doi: {"state": "not_returned"} for doi in omitted}
    states.update({f"10.9999/b{i}": {"state": "crossref_registered"} for i in range(45)})
    source = tmp_path / "source.json"
    source.write_bytes(archive.encoded({"by_doi": states, "outside_selection": [],
                                        "counts": {"crossref_registered": 45, "not_returned": 42}}))
    monkeypatch.setattr(replay, "SOURCE", archive.digest(source.read_bytes()))
    plan = replay.make_plan(source.read_bytes())
    (tmp_path / "plan.json").write_bytes(archive.encoded(plan))
    monkeypatch.setattr(archive, "PLAN", archive.digest(archive.encoded(plan)))
    (tmp_path / "responses").mkdir()
    for page in plan["pages"]:
        i = page["page"]
        raw = archive.encoded([{"DOI": doi, "RA": "Test"} for doi in page["requested"]])
        (tmp_path / f"responses/{i}.json").write_bytes(raw)
        (tmp_path / f"started-{i}.utc").write_text("2026-12-11T23:12:01Z")
        (tmp_path / f"ended-{i}.utc").write_text("2026-12-11T23:12:01Z")
        (tmp_path / f"transfer-{i}.json").write_bytes(archive.encoded({
            "url": page["url"], "url_effective": page["url"], "method": "GET",
            "num_redirects": 0, "http_code": 200,
            "size_download": len(raw), "exitcode": 0}))
    for phase in ("pilot", "full"):
        archive.run(phase, tmp_path)
        receipt = tmp_path / f"{phase}-receipts.json"
        monkeypatch.setattr(sys, "argv", ["replay", phase, "--source", str(source), "--out",
                            str(tmp_path), "--receipts", str(receipt), "--receipts-sha256",
                            archive.digest(receipt.read_bytes())])
        replay.main()
    archive.run("archive", tmp_path)
    with ZipFile(tmp_path / "doi-ra-responses.zip") as saved:
        assert saved.namelist() == ["manifest.json"] + [f"responses/{i}.json" for i in range(7)]
        assert saved.read("manifest.json") == (tmp_path / "full-receipts.json").read_bytes()
    result = json.loads((tmp_path / "full.json").read_bytes())
    result["states"]["agency_returned"] = 1
    (tmp_path / "full.json").write_bytes(archive.encoded(result))
    with pytest.raises(ValueError, match="full replay"):
        archive.run("archive", tmp_path)
    (tmp_path / "started-1.utc").write_text("2026-12-11T23:11:00Z")
    with pytest.raises(ValueError, match="out of order"):
        archive.run("full", tmp_path)
