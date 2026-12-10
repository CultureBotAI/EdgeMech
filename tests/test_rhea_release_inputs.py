"""Regress directed coverage, multiplicity, endpoint and preserved-pilot boundaries."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import audit_rhea_release_inputs_20261210 as audit  # noqa: E402


def example():
    subject, obj = key = ("RHEA:8", "CHEBI:9")
    positions = [(11, key, "RO:0002233", "1" * 64), (12, key, "RO:0002233", "1" * 64)]
    directions = {subject: ["RHEA:3", "RL", 7]}
    cache = {"141": ({}, {}), "142": ({key: [4, 6]}, directions)}
    paths = [["reactive_part_chebi", "rheav:Compound_1", "ref1", "part1"],
             ["reactive_part_chebi", "rheav:Compound_1", "ref1", "part2"]]
    rdf = {key: ("RHEA:3", "RL", paths)}
    return positions, {key: [[7, "RO:0002233"]]}, cache, rdf, {subject: "eq"}, {
        subject: [["biolink:MolecularActivity", "eq", 1, "1" * 64]],
        obj: [["biolink:ChemicalEntity", "test", 2, "2" * 64]]}


def test_roles_multiplicity_and_earlier_missing_source():
    report = audit.product(*example(), False)
    first, second = report["rows"]
    assert first["occurrence_id"] != second["occurrence_id"]
    assert len(first["rdf"][2]) == 2
    assert report["summary"]["release_key_multiplicity"] == {"2": 2}
    assert report["summary"]["rdf_route_sets"] == {"reactive_part_chebi": 2}
    assert report["summary"]["pyobo_141_count"] == {"0": 2}
    assert report["summary"]["pyobo_142_count"] == {"2": 2}
    assert report["summary"]["direction_141_142"] == {"missing_141": 2}
    assert report["summary"]["endpoint_status"] == {"present/present": 2}


def test_native_side_and_version_owned_direction_are_separate():
    args = example()
    args[2]["142"][1]["RHEA:8"][1] = "LR"
    with pytest.raises(ValueError, match="directions disagree"):
        audit.product(*args, False)


def test_missing_and_ambiguous_endpoints_survive():
    args = example()
    del args[5]["RHEA:8"]
    args[5]["CHEBI:9"] *= 2
    report = audit.product(*args, False)
    assert report["summary"]["endpoint_status"] == {"missing/ambiguous": 2}


def test_reference_order_is_separate_from_membership():
    assert audit.order_comparison(dict.fromkeys("abc"), dict.fromkeys("bad")) == {
        "common": 2, "at_same_position": 0, "release_only": 1, "supplier_only": 1}


def test_saved_pilot_matches_whole_payload(tmp_path):
    value = {"rows": [1], "scope": "finite"}
    path = tmp_path / "pilot.json"
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    path.chmod(0o600)
    assert audit.same_pilot(path, value)
    with pytest.raises(ValueError):
        audit.same_pilot(path, value | {"scope": "broader"})


def test_output_selector_rejects_the_input_pilot_before_reading(monkeypatch, tmp_path):
    args = ["audit", "--side", "output", "--one", str(audit.INPUT.pilot)]
    for flag in ("release", "producer-edges", "cache", "kg-python", "kg-source", "out"):
        args.extend(["--" + flag, str(tmp_path / flag)])
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as error:
        audit.main()
    assert error.value.code == 2
    assert not (tmp_path / "out").exists()
