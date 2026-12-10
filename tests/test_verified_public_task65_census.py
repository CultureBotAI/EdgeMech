"""Synthetic controls for the five-original public metadata correspondence format."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("verified_public_task65_census_20261210")


def source_row(h, n):
    version, process, depth, line, _, first, second = h.PROFILES[n]
    base = f"reviewer-output-{n}-{version}"
    report = f"INDEPENDENT-TASK65-{n}-ACTUAL-FINAL-{version}.md"
    limits = dict(
        process_status=process,
        source_status="UNKNOWN",
        artifact_status="PASS",
        reading_depth=depth,
        outer_status="EXIT_0",
        strain_scope="UNRESOLVED",
        native_completion_utc="2026-01-01T01:02:03.111Z",
        original_outer_result_tool="abc",
        assessment_sha256="1" * 64,
        native_final_sha256="2" * 64,
    )
    row = dict(
        release_ordinal=n,
        cohort="Task65",
        assessment_path=f"case-{n}/{base}/ASSESSMENT.json",
        native_final_path=f"case-{n}/{base}/NATIVE-FINAL.md",
        independent_report=report,
        independent_report_sha256="3" * 64,
        **limits,
    )
    witness = dict(
        original=n,
        output_basename=base,
        report=report,
        report_sha256="3" * 64,
        qualification=second,
        assessment_pin_line=14,
        native_final_pin_line=19,
        **limits,
    )
    qualification = dict(original=n, qualification=first, source=f"index line{line}")
    return row, witness, qualification


@pytest.mark.parametrize("ordinal", [3278882, 295101, 295096, 295128, 295121])
def test_scoped_status(helper, ordinal):
    row, witness, qualification = source_row(helper, ordinal)
    result = helper.project_row(row, witness, qualification)
    assert (
        result["source_extent"] == row["reading_depth"]
        and result["process_status"] == row["process_status"]
    )
    assert result["scope_level"] == "UNRESOLVED" and "occurrence_id" not in result
    assert result["qualification_source_line"] == helper.PROFILES[ordinal][3]


@pytest.mark.parametrize(
    "change",
    [
        "report_pair",
        "version",
        "own_role",
        "swapped_pin",
        "line_order",
        "ordinal",
        "outer",
        "clock",
        "process",
        "qualification",
        "source_line",
        "unknown_source",
        "scope",
    ],
)
def test_false_bindings(helper, change):
    row, w, q = source_row(helper, 3278882)
    if change == "report_pair":
        w["report_sha256"] = "4" * 64
    if change == "version":
        w["output_basename"] = w["output_basename"][:-2] + "03"
    if change == "own_role":
        row["assessment_path"] = row["native_final_path"]
    if change == "swapped_pin":
        w["native_final_sha256"] = w["assessment_sha256"]
    if change == "line_order":
        w["native_final_pin_line"] = w["assessment_pin_line"]
    if change == "ordinal":
        w["original"] = 295101
    if change == "outer":
        w["original_outer_result_tool"] = "123"
    if change == "clock":
        w["native_completion_utc"] = w["native_completion_utc"].replace(".111", ".112")
    if change == "process":
        row["process_status"] = w["process_status"] = "PASS"
    if change == "qualification":
        q["qualification"] = "unrelated"
    if change == "source_line":
        q["source"] = "index line31"
    if change == "unknown_source":
        row["source_status"] = w["source_status"] = "PASS"
    if change == "scope":
        row["strain_scope"] = w["strain_scope"] = "EXACT"
    with pytest.raises(ValueError):
        helper.project_row(row, w, q)


def context(h):
    precedents = [
        dict(path=name, sha256=sha, hash_matches=True) for name, sha in h.PRECEDENTS.items()
    ]
    p = dict(
        version=1,
        record_type="public_finite_completed_original_metadata_projection",
        metadata_source_root="/example",
        cohort_sources=[dict(cohort="Task65", index=h.INDEX, sha256=h.INDEX_SHA)],
        prior_projection=dict(
            path=precedents[0]["path"],
            sha256=precedents[0]["sha256"],
            unchanged=True,
            these_five_are_not_in_prior_nineteen=True,
        ),
        first_row_qualification=dict(
            projection_sha256=precedents[2]["sha256"], independent_sha256=precedents[3]["sha256"]
        ),
        preservation=dict(original_outputs_unchanged=True, **dict.fromkeys(h.PRESERVATION, 0)),
    )
    r = dict(
        version=1,
        record_type="public_independent_finite_metadata_readback",
        status="PASS_WITH_PUBLIC_METADATA_SCOPE_ONLY",
        corrections_required=[],
        projection=dict(
            path="CENSUS-TASK65-FIVE-PUBLIC-PROJECTION-446-01.json",
            sha256=h.PROJECTION,
            bytes=50,
            mode="0400",
        ),
        checks=dict(
            distinct_originals=5,
            prior_nineteen_count=19,
            exact_historical_pair_tokens=10,
            projection_changed_by_reviewer=False,
            fields=sorted(h.FIELDS),
            originals=list(h.PROFILES),
            **dict.fromkeys(h.CHECKS, True),
        ),
        sources=dict(
            root="/example",
            report_hashes_verified=5,
            total_named_source_hashes_verified=6,
            index=dict(
                path=h.INDEX,
                sha256=h.INDEX_SHA,
                permitted_lines=["9-17", "25-31"],
                hash_matches=True,
            ),
        ),
        retained_precedents=precedents,
        actions=dict.fromkeys(h.ACTIONS, 0),
    )
    return p, r


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "missing_check",
        "version",
        "line_scope",
        "wrong_index",
        "count",
        "new_reads",
        "precedent",
    ],
)
def test_independent_scope(helper, change):
    p, r = context(helper)
    if change == "none":
        helper.verify_context(p, r, 50)
        return
    if change == "version":
        p["version"] = True
    if change == "missing_check":
        del r["checks"]["native_completion_is_not_outer_finish"]
    if change == "line_scope":
        r["sources"]["index"]["permitted_lines"] = ["9-31"]
    if change == "wrong_index":
        r["sources"]["index"]["path"] = "other.md"
    if change == "count":
        r["checks"]["exact_historical_pair_tokens"] = 9
    if change == "new_reads":
        r["actions"]["private_case_artifact_reads"] = 1
    if change == "precedent":
        r["retained_precedents"][3]["sha256"] = r["retained_precedents"][1]["sha256"]
    with pytest.raises(ValueError):
        helper.verify_context(p, r, 50)


def test_unauthenticated_pair(helper):
    with pytest.raises(ValueError, match="Unenrolled"):
        helper.project_task65(b"{}", b"{}")
