"""Regression checks for the private December lower-bound census."""

import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def census(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("nonblind_six_axis_coverage_20261209")


def vector():
    return {
        "claim": "SUPPORTED_AS_STATED",
        "literature": "PARTIAL",
        "relation": "CORRECT",
        "subject_node": "UNRESOLVED",
        "object_node": "INCORRECT",
        "source_fidelity": "NOT_ASSESSABLE",
    }


def test_native_increment_preserves_endpoint_roles_and_native_readback(census):
    increment = importlib.import_module("extend_nonblind_six_axis_coverage_20261209")
    values = vector()
    aliases = {"subject_node": "subject", "object_node": "object"}
    native = [
        {"axis": aliases.get(k, k), "category": v, "evidence": "source", "scope": "original"}
        for k, v in values.items()
    ]
    dispositions = [[a["axis"], a["category"]] for a in native]
    assert increment.native_axes({"axes": native}, {"parsed_dispositions": dispositions}) == values
    with pytest.raises(ValueError, match="discordant"):
        increment.native_axes({"axes": native}, {"parsed_dispositions": dispositions[::-1]})
    with pytest.raises(ValueError, match="duplicate"):
        twice = [native[0]] + native[:-1]
        increment.native_axes({"axes": twice}, {"parsed_dispositions": dispositions})


@pytest.mark.parametrize("collision", ["ordinal", "occurrence_id", "historical", "calibration"])
def test_duplicate_prior_and_scope_overlap_refuse_increment(census, collision):
    increment = importlib.import_module("extend_nonblind_six_axis_coverage_20261209")
    prior_row = {"ordinal": 1, "occurrence_id": "a"}
    extra = {
        "ordinal": 2,
        "occurrence_id": "b",
        "historical_488_overlap": False,
        "frozen_ten_identity_overlap": False,
    }
    if collision in prior_row:
        extra[collision] = prior_row[collision]
    else:
        key = (
            "historical_488_overlap" if collision == "historical" else "frozen_ten_identity_overlap"
        )
        extra[key] = True
    with pytest.raises(ValueError, match="Duplicate|overlaps"):
        increment.extend({"rows": [prior_row]}, {"rows": [extra]})


@pytest.mark.parametrize("bad", [None, "UNASSESSED", "CORRECT", [], ["PARTIAL", ""], {}])
def test_literature_null_unassessed_or_wrong_axis_refused(census, bad):
    data = vector() | {"literature": bad}
    with pytest.raises(ValueError):
        census.categories(data)


def test_categorical_string_reason_pair_and_named_field_agree(census):
    raw = vector()
    varied = {
        **raw,
        "subject_node": [raw["subject_node"], "Written finding"],
        "object_node": {"category": raw["object_node"], "scope": "Substantive reasoning"},
    }
    assert census.categories(varied) == raw


def test_missing_axis_does_not_count_as_a_six_axis_case(census):
    axes = vector()
    del axes["subject_node"]
    with pytest.raises(ValueError, match="Missing"):
        census.categories(axes)


def test_conflicting_case_requires_current_authored_predecessor(census):
    ledger = {}
    row = {
        "release_ordinal": 12,
        "release_occurrence_id": "urn:kg-microbe:occurrence:v1:" + "a" * 64,
    }
    old = vector()
    new = {**old, "source_fidelity": "SUPPORTED"}
    census.add(ledger, row, old, "old", "a", "/axes")
    census.add(ledger, row, old, "copy", "b", "/axes")
    with pytest.raises(ValueError, match="no successor"):
        census.add(ledger, row, new, "new", "c", "/axes")
    census.add(ledger, row, new, "new", "c", "/axes", "a")
    with pytest.raises(ValueError, match="current decisions"):
        census.add(ledger, row, old, "bad", "d", "/axes", "a")
    with pytest.raises(ValueError, match="competing"):
        census.add(
            ledger,
            {**row, "release_occurrence_id": row["release_occurrence_id"][:-1] + "b"},
            old,
            "wrong",
            "e",
            "/axes",
        )


def test_physical_occurrence_identity_counts_duplicates_and_newlines(census, tmp_path):
    raw = b"header\r\nA\r\nA\r\nB\n"
    table = tmp_path / "edges.tsv"
    table.write_bytes(raw)
    got = census.physical_rows(table, {1, 2}, hashlib.sha256(raw).hexdigest(), 3)
    assert got[1] == got[2] == hashlib.sha256(b"A\r\n").hexdigest()
    table.write_bytes(raw + b"changed\n")
    with pytest.raises(ValueError, match="Physical release"):
        census.physical_rows(table, {1}, hashlib.sha256(raw).hexdigest(), 4)


def test_private_repeat_rejects_exposed_or_conflicting_output(census, tmp_path):
    output = tmp_path / "private.json"
    census.save_once(output, b"stable")
    census.private_readback(output, b"stable")
    census.save_once(output, b"stable")
    with pytest.raises(ValueError):
        census.save_once(output, b"different")
    output.chmod(0o640)
    with pytest.raises(ValueError, match="private"):
        census.private_readback(output, b"stable")
    assert output.read_bytes() == b"stable"


def test_json_pointer_root_and_empty_member_are_distinct(census):
    doc = {"": "empty member", "a/b": [{"~": "nested"}]}
    assert census.at_pointer(doc, "") is doc
    assert census.at_pointer(doc, "/") == "empty member"
    assert census.at_pointer(doc, "/a~1b/0/~0") == "nested"
    with pytest.raises(KeyError):
        census.at_pointer(vector(), "/")


def test_source_replay_resolves_component_and_preserves_five_axes(census, tmp_path):
    import json

    ledger = {}
    row = {"ordinal": 7, "occurrence_id": "urn:kg-microbe:occurrence:v1:" + "a" * 64}
    old = vector()
    new = old | {"source_fidelity": "SUPPORTED"}
    files = {
        "old.json": old,
        "new.json": {
            "source_fidelity": {
                "category": new["source_fidelity"],
                "previous_category": old["source_fidelity"],
            }
        },
    }
    pins = {}
    for name, value in files.items():
        raw = json.dumps(value).encode()
        (tmp_path / name).write_bytes(raw)
        pins[name] = census.sha(raw)
    census.add(ledger, row, old, "old.json", pins["old.json"], "")
    census.add(ledger, row, new, "new.json", pins["new.json"], "/source_fidelity", pins["old.json"])
    census.verify_version_sources(ledger, tmp_path, None, None)
    ledger[7]["versions"][-1]["categories"]["relation"] = "INCORRECT"
    with pytest.raises(ValueError, match="axis pointer differs"):
        census.verify_version_sources(ledger, tmp_path, None, None)
    ledger[7]["versions"][0]["axis_pointer"] = "/"
    with pytest.raises(KeyError):
        census.verify_version_sources(ledger, tmp_path, None, None)
