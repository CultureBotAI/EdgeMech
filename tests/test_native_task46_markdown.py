"""Check Task 46's Markdown output and identity attestations, 2026-12-10.

The optional EDGEMECH_NATIVE_TASK46_MANIFEST runs one genuine locally retained case.
No original data or publication details are bundled with the tests.
"""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import nonblind_six_axis_coverage_20261209 as core  # noqa: E402
from task18_deposit_assessments_20261210 import members  # noqa: E402
from verified_native_task46_markdown_20261210 import (  # noqa: E402
    AXES,
    check_labeled_hash,
    check_md_table,
    check_observed_axes,
    check_startup_decision,
    observer_extent,
    observer_terminal,
    verify,
)

S = "01234567-0123-4123-8123-0123456789ab"
T = "89abcdef-0123-4123-8123-abcdef012345"
START = f"Actual UUID{S}, turn{T}. A separately bound startup."
FINAL = f"Observed 2026-12-10 08:25:19 UTC.\nNative UUID{S}, turn{T}. Actual native task_complete08:24:58.451Z is saved."


def test_labeled_startup_hash_rejects_swap_and_repeated_name():
    a, b = "a" * 64, "b" * 64
    for label in (r"ISSUANCE\.md SHA", r"ACCEPTANCE\.json SHA"):
        text = f"ISSUANCE.md SHA{a} and ACCEPTANCE.json SHA {b}"
        digest = a if label.startswith("ISSUANCE") else b
        check_labeled_hash(text, label, digest, "original")
        for wrong in (f"ISSUANCE.md SHA{b} and ACCEPTANCE.json SHA{a}", text + " " + text):
            with pytest.raises(ValueError):
                check_labeled_hash(wrong, label, digest, "original")


def test_named_hash_table_keeps_rows_and_identifies_a_shared_digest():
    a, b = "a" * 64, "b" * 64
    report = f"- A.json {a}\n- EVIDENCE.sha256 / control/INPUTS.sha256 {b}"
    expected = {"A.json": a, "EVIDENCE.sha256": b}
    check_md_table(report, expected)
    for bad in (report.replace("A.json", "B.json"), report + "\n- A.json " + a, report.replace(a, b)):
        with pytest.raises(ValueError):
            check_md_table(bad, expected)


def test_distinct_native_and_outer_clocks_and_session():
    completed = "2026-12-10T08:24:36Z"
    assert observer_terminal(FINAL, START, completed) == (S, T, "2026-12-10T08:24:58.451Z")
    for bad in (FINAL.replace("native task_complete", "outer close"), FINAL + "\n" + FINAL,
                FINAL.replace(S, T), FINAL.replace("08:24", "08:21"), FINAL.replace("08:25", "08:23")):
        with pytest.raises(ValueError):
            observer_terminal(bad, START, completed)


@pytest.mark.parametrize("decision", [
    "PASS for the bounded observed startup/acceptance sequence; final scientific/artifact/terminal readback remains pending.",
    "Bounded startup/acceptance PASS, final result/terminal still pending.",
    "Bounded startup/acceptance PASS; final result/terminal pending.",
])
def test_observer_requires_case_bound_prospective_pass(decision):
    startup = f"# Task46 42 actual startup\n\nObserved 2026-12-10 08:00:00 UTC. {decision} Root owns its caller."
    check_startup_decision(startup, 42)
    for wrong in (startup.replace("PASS", "FAIL"), startup.replace("46 42", "46 43"),
                  startup.replace("pending", "accepted"), startup + "\n" + startup):
        with pytest.raises(ValueError):
            check_startup_decision(wrong, 42)


@pytest.mark.parametrize("additional", [f"Actual native UUID{T}, turn{S}.", START])
def test_second_actual_startup_pair_is_rejected(additional):
    completed = "2026-12-10T08:24:36Z"
    with pytest.raises(ValueError):
        observer_terminal(FINAL, START + "\n" + additional, completed)


def test_initial_caller_scope_and_reported_exit_remain_distinct():
    extent = "Actual PDF-reading qualification: bounded text extraction only."
    start = "Root owns outer781; no polling."
    pending = "Root outer781 was not polled by this reviewer and its later exit observation is separate."
    closed = "Root reports outer781 exit0 toolabc123 observed within a window; I did not poll it."
    assert observer_extent(extent + "\n\n" + pending, start)["outer_status"] == "pending_at_independent_cutoff"
    actual = observer_extent(extent + "\n\n" + closed, start)
    assert actual["source_extent"] == extent
    assert actual["outer_status"] == "coordinator_reported_exit_zero"
    for bad in (closed.replace("781", "182"), closed.replace("exit0", "exit1"), closed.replace("did not poll", "polled")):
        with pytest.raises(ValueError):
            observer_extent(extent + "\n\n" + bad, start)


def test_saved_axis_vector_requires_exact_named_roles_and_order():
    axes = dict(zip(AXES, ("SUPPORTED_AS_STATED", "SUPPORTS", "CORRECT", "CORRECT", "CORRECT", "SUPPORTED"), strict=True))
    report = "Saved categories are " + ", ".join(axes.values()) + " in claim/literature/relation/subject/object/fidelity order."
    check_observed_axes(report, axes)
    for bad in (report.replace("SUPPORTED_AS_STATED", "CONFLICTING_EVIDENCE"), report.replace("subject/object", "object/subject"),
                report + "\n" + report):
        with pytest.raises(ValueError):
            check_observed_axes(bad, axes)


if os.getenv("EDGEMECH_NATIVE_TASK46_MANIFEST"):
    def test_locally_retained_original():
        manifest = Path(os.environ["EDGEMECH_NATIVE_TASK46_MANIFEST"])
        refs, data = {}, {}
        for relative, digest in members(manifest.read_bytes()).items():
            path = manifest.parent / relative
            payload = path.read_bytes()
            assert not path.is_symlink() and path.is_file() and core.sha(payload) == digest
            assert path.name not in refs
            refs[path.name] = {"path": relative, "sha256": digest}
            data[path.name] = payload
        row = json.loads(data["ASSESSMENT.json"])
        details = {}
        original = {"ordinal": row["ordinal"], "occurrence_id": row["occurrence_id"]}
        assert verify({}, data, refs, original, row, details) == (refs["RELEASE-ROW.tsv"]["sha256"], core.categories(row["axes"]))
        assert details["independent_disposition"]["native_task_complete_utc"]
