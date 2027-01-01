"""Endpoint counts use their own role, including when a case also cites a paper."""

import csv
import gzip
import hashlib
import importlib
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("compare_release_doi_endpoints_20261212")


def identifier(field, key):
    return {"field": field, "kind": "doi", "literal": key, "key": key, "span": [4, 4 + len(key)]}


def test_endpoints_preserve_positions_without_promoting_publication_cells(helper):
    case = {
        "ordinal": 17,
        "occurrence_id": "example",
        "row_sha256": "example-row",
        "census_role": "reported_only",
        "primary_knowledge_source": "example-source",
        "release_literal_identifiers": [
            identifier("publications", "10.1/p"),
            identifier("subject", "10.1/a"),
            identifier("object", "10.1/a"),
            identifier("object", "10.1/b"),
        ],
    }
    rows = helper.projection([case], {"10.1/a"}, {"10.1/a"})
    assert [(r["field"], r["doi_key"]) for r in rows] == [
        ("object", "10.1/a"), ("object", "10.1/b"), ("subject", "10.1/a")
    ]
    assert [r["on_roster"] for r in rows] == [True, False, True]
    assert all(r["census_role"] == "reported_only" for r in rows)


def test_duplicate_keys_cannot_hide_a_missing_unlinked_key(tmp_path: Path, helper):
    table = tmp_path / "coverage.tsv.gz"
    with gzip.open(table, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(["doi", "authored_any_saved_link", "historical_only_any_saved_link", "reported_only_any_saved_link"])
        writer.writerows([["10.1/a", 0, 0, 0], ["10.1/a", 0, 0, 0]])
    with pytest.raises(ValueError, match="repeated DOI"):
        helper.coverage_sets(table.read_bytes(), {"lookup_keys": 2, "keys_with_any_case_link": 0})


def test_pilot_bytes_distinguish_boolean_and_number(helper):
    assert helper.encode_report({"on_roster": True}) != helper.encode_report({"on_roster": 1})


def test_sealed_inputs_and_exact_pilot_replay(tmp_path, monkeypatch, helper):
    coverage = tmp_path / "coverage.tsv.gz"
    coverage.write_bytes(gzip.compress(
        b"doi\tauthored_any_saved_link\thistorical_only_any_saved_link\treported_only_any_saved_link\n10.1/a\t0\t0\t0\n"
    ))
    index = tmp_path / "index.json"
    case = dict(ordinal=17, census_role="authored", occurrence_id="original", row_sha256="row",
                primary_knowledge_source="source", release_literal_identifiers=[identifier("object", "10.1/a")])
    index.write_bytes(helper.encode_report({"originals": [case]}))
    summary = tmp_path / "summary.json"
    facts = {"source_sha256": {"cases": hashlib.sha256(index.read_bytes()).hexdigest()}, "documented_originals": 1,
             "lookup_keys": 1, "keys_with_any_case_link": 0}
    summary.write_bytes(helper.encode_report(facts))
    args = ["compare", str(index), str(coverage), str(summary), "--coverage-sha256",
            hashlib.sha256(coverage.read_bytes()).hexdigest(), "--summary-sha256",
            hashlib.sha256(summary.read_bytes()).hexdigest()]
    monkeypatch.setattr(sys, "argv", [*args, "--pilot-ordinal", "17"])
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(helper.encode_report(helper.main()))
    monkeypatch.setattr(sys, "argv", [*args, "--verified-pilot", str(pilot)])
    assert helper.main()["standard_or_endpoint_linked_work_keys_on_roster"] == 1
    changed = json.loads(pilot.read_bytes())
    changed["rows"][0]["on_roster"] = 1
    pilot.write_bytes(helper.encode_report(changed))
    with pytest.raises(ValueError, match="saved pilot"):
        helper.main()
    case["occurrence_id"] = "different-original"
    index.write_bytes(helper.encode_report({"originals": [case]}))
    facts["source_sha256"]["cases"] = hashlib.sha256(index.read_bytes()).hexdigest()
    summary.write_bytes(helper.encode_report(facts))
    with pytest.raises(ValueError, match="sealed digest"):
        helper.main()
