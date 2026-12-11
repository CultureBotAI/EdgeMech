"""Finite PMC metadata replay checks for EdgeMech #321, 2026-12-11."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from replay_residual_pmc_converter_20261211 import parse_response, require_pilot


def body(ids, records):
    return json.dumps({"status": "ok", "request": {"ids": ids, "idtype": "pmcid"}, "records": records})


def test_returned_without_doi_differs_from_absent_identifier_and_error():
    expected = {"PMC10": "11", "PMC20": "22", "PMC30": "33", "PMC40": "44", "PMC50": "55"}
    raw = body(list(expected), [
        {"pmcid": "PMC10", "pmid": 11},
        {"requested-id": "PMC30", "status": "error", "errmsg": "invalid"},
        {"pmcid": "PMC40", "pmid": "99", "doi": "10.1234/example"},
        {"pmcid": "PMC50", "pmid": "55", "doi": "10.1234/example"},
    ])
    rows = parse_response(raw, expected)
    assert [rows[k]["state"] for k in expected] == [
        "pair_without_doi", "not_returned", "identifier_error", "pmid_missing_or_differs", "pair_with_doi"]
    assert require_pilot({"rows": {"PMC10": rows["PMC10"]}})["doi_field_present"] is False
    with pytest.raises(ValueError, match="both be returned"):
        require_pilot({"rows": {"PMC40": rows["PMC40"]}})


def test_foreign_echo_and_duplicate_records_are_rejected():
    expected = {"PMC10": "11"}
    with pytest.raises(ValueError, match="Echoed request IDs"):
        parse_response(body(["PMC20"], []), expected)
    record = {"pmcid": "PMC10", "pmid": "11"}
    with pytest.raises(ValueError, match="duplicate"):
        parse_response(body(["PMC10"], [record, record]), expected)


@pytest.mark.parametrize("malformed", [False, 0, [], ""])
def test_error_record_does_not_hide_malformed_doi(malformed):
    raw = body(["PMC10"], [{"requested-id": "PMC10", "status": "error", "doi": malformed}])
    with pytest.raises(ValueError, match="DOI value on an identifier error"):
        parse_response(raw, {"PMC10": "11"})


def test_full_requires_separately_reopened_external_positive_when_pilot_lacks_doi(tmp_path, monkeypatch):
    import replay_residual_pmc_converter_20261211 as replay

    def save(name, content):
        path = tmp_path / name
        path.write_text(json.dumps(content))
        return path, replay.digest(path.read_bytes())

    def response(name, pmc, pmid, doi=None):
        record = {"pmcid": pmc, "pmid": pmid}
        if doi:
            record["doi"] = doi
        return save(name, json.loads(body([pmc], [record])))

    plan, pin = save("plan.json", {"rows": [{"pmcid": "PMC10", "pmid": "11"}, {"pmcid": "PMC20", "pmid": "22"}],
                                    "converter_pilot_pmcid": "PMC10", "remainder_pmcids": ["PMC20"]})
    monkeypatch.setattr(replay, "PLAN", pin)
    pilot, first_sha = response("first.json", "PMC10", "11")
    other, next_sha = response("last.json", "PMC20", "22")
    pos = replay.POSITIVE
    separate, pos_sha = response("separate.json", pos["pmcid"], pos["pmid"], pos["doi"])

    def run(phase, extra):
        argv = ["replay", phase, "--plan", str(plan), "--out", str(tmp_path),
                "--pilot-response", str(pilot), "--pilot-sha256", first_sha, *extra]
        monkeypatch.setattr(sys, "argv", argv)
        replay.main()

    run("pilot", [])
    last = ["--remaining-response", str(other), "--remaining-sha256", next_sha]
    with pytest.raises(ValueError, match="Response path"):
        run("full", last)
    control = ["--positive-response", str(separate), "--positive-sha256", pos_sha]
    run("positive", control)
    run("full", last + control)
    report = json.loads((tmp_path / "converter-full.json").read_bytes())
    assert set(report["rows"]) == {"PMC10", "PMC20"}
    assert report["counts"] == {"pair_without_doi": 2}
    assert report["external_positive_receipt_sha256"] == replay.digest((tmp_path / "converter-external-positive.json").read_bytes())
