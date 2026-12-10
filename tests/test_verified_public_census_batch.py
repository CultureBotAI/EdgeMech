"""Verify the finite public correspondence reader with synthetic source identities."""

import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("verified_public_census_batch_20261210")


def declarations(helper):
    return {"version": 1}, {
        "version": 1,
        "structural_checks": dict.fromkeys(helper.STRUCTURAL_CHECKS, True),
        "path_checks": dict.fromkeys(helper.PATH_CHECKS, True),
    }


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "missing_structure",
        "missing_path",
        "empty",
        "false_check",
        "wrong_version",
        "boolean_version",
    ],
)
def test_declarations(helper, change):
    p, r = declarations(helper)
    if change == "none":
        helper.check_declarations(p, r)
        return
    if change == "missing_structure":
        del r["structural_checks"]["all_digests_lower_hex64"]
    if change == "missing_path":
        del r["path_checks"]["38distinct"]
    if change == "empty":
        r["path_checks"] = {}
    if change == "false_check":
        r["structural_checks"]["unknowns_preserved"] = 1
    if change == "wrong_version":
        p["version"] = 2
    if change == "boolean_version":
        r["version"] = True
    with pytest.raises(ValueError):
        helper.check_declarations(p, r)


def historical_pair():
    limits = dict(
        process_status="UNKNOWN",
        source_status="UNKNOWN",
        reading_depth="UNKNOWN",
        strain_scope="UNRESOLVED",
    )
    row = dict(
        release_ordinal=42,
        assessment_sha256="1" * 64,
        native_final_sha256="2" * 64,
        independent_report_sha256="3" * 64,
        native_completion_utc="2026-01-01T01:02:03Z",
        original_outer_result_tool="f9",
        artifact_status="PASS",
        outer_status="EXIT_0",
        **limits,
    )
    base = "reviewer-output-42-01"
    witness = dict(
        original=42,
        output_directory=base,
        chronology_source_lines=[9],
        native_completion_clock_corresponds=True,
        original_outer_tool_corresponds=True,
        historical_pin_lines=[],
        **limits,
    )
    for role, filename in (("assessment", "ASSESSMENT.json"), ("native_final", "NATIVE-FINAL.md")):
        row[role + "_path"] = f"case-42/{base}/{filename}"
        witness[role + "_pin"] = row[role + "_sha256"]
        witness["historical_pin_lines"].append(
            dict(artifact=filename, lines=[7], exact_token_match=True)
        )
    return row, witness


def test_historical_metadata(helper):
    row, witness = historical_pair()
    result = helper.historical(row, witness)
    assert result["native_task_complete_utc"] == row["native_completion_utc"]
    assert (
        result["native_final_sha256"] == "2" * 64 and result["independent_final_sha256"] == "3" * 64
    )
    assert result["scope_level"] == "UNRESOLVED" and "occurrence_id" not in result


@pytest.mark.parametrize(
    "change",
    [
        "pin_roles",
        "row_path",
        "wrong_ordinal",
        "double_pin",
        "missing_line",
        "wrong_clock",
        "unconfirmed_clock",
        "outer",
        "source",
        "cleared_process",
    ],
)
def test_false_historical_binding(helper, change):
    row, witness = historical_pair()
    if change == "pin_roles":
        witness["assessment_pin"], witness["native_final_pin"] = (
            witness["native_final_pin"],
            witness["assessment_pin"],
        )
    if change == "row_path":
        row["assessment_path"] = row["native_final_path"]
    if change == "wrong_ordinal":
        witness["original"] = 24
    if change == "double_pin":
        witness["historical_pin_lines"] *= 2
    if change == "missing_line":
        witness["historical_pin_lines"][0]["lines"] = [True]
    if change == "wrong_clock":
        row["native_completion_utc"] = "2026-01-01T25:00:00Z"
    if change == "unconfirmed_clock":
        witness["native_completion_clock_corresponds"] = False
    if change == "outer":
        witness["original_outer_tool_corresponds"] = False
    if change == "source":
        row["source_status"] = witness["source_status"] = "PASS"
    if change == "cleared_process":
        row["process_status"] = witness["process_status"] = "PASS"
    with pytest.raises(ValueError):
        helper.historical(row, witness)


def source_entries(helper):
    projection = dict(
        first_row_qualification={}, cohort_sources={}, cases=[], path_binding_exception={}
    )
    readback = dict(projection={"path": "/public/input.json"}, source_identities=[])

    def source(role, path):
        digest = hashlib.sha256(role.encode()).hexdigest()
        readback["source_identities"].append(
            dict(
                kind=role,
                path="/public/" + path,
                sha256=digest,
                bytes=64,
                mode="0400",
                hash_matches=True,
            )
        )
        return digest

    for key in ("source", "projection", "independent_receipt"):
        projection["first_row_qualification"][key] = key + ".txt"
        projection["first_row_qualification"][key + "_sha256"] = source(
            "first_row_" + key, key + ".txt"
        )
    for cohort in helper.COHORTS:
        projection["cohort_sources"][cohort] = dict(
            path=cohort + ".md", sha256=source(cohort, cohort + ".md")
        )
    for n in range(1, 20):
        name = f"INDEPENDENT-TASK60-{n}-ACTUAL-FINAL-01.md"
        projection["cases"].append(
            dict(
                release_ordinal=n,
                cohort="Task60",
                independent_report=name,
                independent_report_sha256=source(f"report_{n}", name),
            )
        )
    projection["cases"][0].update(
        preserved_addendum="correction.txt",
        preserved_addendum_sha256=source("correction_1", "correction.txt"),
    )
    projection["path_binding_exception"] = dict(
        caller_relative_to_metadata_root="caller.sh",
        caller_sha256=source("caller_path_exception", "caller.sh"),
    )
    return projection, readback


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "report_swap",
        "bad_report_name",
        "wrong_kind",
        "missing",
        "size_bool",
        "wrong_path",
        "unmatched_hash",
    ],
)
def test_source_measurement(helper, change):
    p, r = source_entries(helper)
    entries = r["source_identities"]
    if change == "none":
        assert len(helper.measured_sources(p, r)) == 31
        return
    if change == "report_swap":
        p["cases"][0]["independent_report_sha256"] = p["cases"][1]["independent_report_sha256"]
    if change == "bad_report_name":
        p["cases"][0]["independent_report"] = p["cases"][1]["independent_report"]
    if change == "wrong_kind":
        entries[1]["kind"] = entries[0]["kind"]
    if change == "missing":
        entries.pop()
    if change == "size_bool":
        entries[0]["bytes"] = True
    if change == "wrong_path":
        entries[0]["path"] = entries[1]["path"]
    if change == "unmatched_hash":
        entries[0]["hash_matches"] = False
    with pytest.raises(ValueError):
        helper.measured_sources(p, r)


@pytest.mark.parametrize("which", [0, 1, 2])
def test_batch_requires_all_three_enrollments(helper, which):
    inputs = [b"projection", b"readback", b"wording qualification"]
    inputs[which] += b"-substituted"
    with pytest.raises(ValueError, match="Unenrolled"):
        helper.project_batch(*inputs)


@pytest.mark.parametrize("change", ["none", "wrong_cohort_pin", "wrong_line", "missing_hold"])
def test_retained_hold(helper, change):
    pin = "a" * 64
    source = {"path": "index.md", "sha256": pin}
    hold = {
        "source": "index.md",
        "source_sha256": pin,
        "line": 7,
        "projected": "HOLD",
        "explicit_PROCESS_ISSUE228_HOLD_match": True,
    }
    witness = {
        "chronology_source_lines": [7],
        "output_directory_source": "named own report metadata token",
    }
    inputs = (
        {"cohort_sources": {"Task55": source}},
        {"retained_exceptions": {"process_hold_5965733": hold}},
        {"cohort": "Task55"},
        witness,
        {"ordinal": 5965733},
    )
    if change == "none":
        helper.exceptions(*inputs)
        assert inputs[-1]["process_hold_source_sha256"] == pin
        return
    if change == "wrong_cohort_pin":
        hold["source_sha256"] = "b" * 64
    if change == "wrong_line":
        hold["line"] = 8
    if change == "missing_hold":
        hold["explicit_PROCESS_ISSUE228_HOLD_match"] = False
    with pytest.raises(ValueError):
        helper.exceptions(*inputs)


def test_correction_uses_its_own_report_digest(helper):
    proof = {"path": "correction.md", "sha256": "a" * 64, "pointer_and_hash_preserved": True}
    row = {"preserved_addendum": proof["path"], "preserved_addendum_sha256": proof["sha256"]}
    args = (
        {},
        {"retained_exceptions": {"correction_5951384": proof}},
        row,
        {"output_directory_source": "named own report metadata token"},
        {"ordinal": 5951384},
    )
    helper.exceptions(*args)
    assert args[-1]["preserved_addendum_sha256"] == proof["sha256"]
    row["preserved_addendum_sha256"] = "b" * 64
    with pytest.raises(ValueError):
        helper.exceptions(*args)
