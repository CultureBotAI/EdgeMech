"""Adversarial controls for reusable native case verification, December 2026."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_batch_20261210 as batch  # noqa: E402


@pytest.mark.parametrize(
    ("accept", "rb", "end"),
    [
        ({"state": "refused", "accepted": True}, {"status": "verified"}, {}),
        ({"accepted": 1}, {"status": "verified"}, {}),
        ({"accepted": True}, {"result": "fail"}, {}),
        ({"state": "accepted"}, {"checks": {"release": False}}, {}),
        ({"accepted": True}, {"status": "verified"}, {"new_sources": 1}),
        ({"accepted": True}, {"status": "verified"}, {"readback": {"result": "failed"}}),
    ],
)
def test_contradictory_author_status_cannot_be_admitted(accept, rb, end):
    with pytest.raises(ValueError):
        batch.check_native_status(accept, rb, end)


def caller_data():
    authority = {"caller": 811, "exit_tool": "abc", "completed": "01:02:03.004Z"}
    axes = {name: name.upper() for name in batch.AXES}
    final = (
        "# Independent final\n\nPASS at actual case-only input / source-bound artifact / native-terminal scope."
        "\nrecord-id row-digest 01:02:03.004Z\n" + " / ".join(axes.values())
    )
    case = "01:02:03.004Z Root caller811 exit0/abc. review.md final-digest"
    return authority, axes, final, case


@pytest.mark.parametrize(
    "fault", ["wrong-case", "repeated-case", "failed-caller", "different-final", "category"]
)
def test_index_binds_only_named_case(fault):
    authority, axes, final, case = caller_data()
    index = "7:\n" + case + "\n\n8:\nother case"
    args = ("review.md", "final-digest", 7, "record-id", "row-digest", axes)
    batch.check_terminal(authority, final, index, *args)
    if fault == "wrong-case":
        index = "7:\nother case\n\n8:\n" + case
    elif fault == "repeated-case":
        index += "\n7:\n" + case
    elif fault == "failed-caller":
        index = index.replace("exit0", "exit1")
    elif fault == "different-final":
        index = index.replace("final-digest", "prior")
    else:
        final = final.replace("SOURCE_FIDELITY", "OTHER")
    with pytest.raises(ValueError):
        batch.check_terminal(authority, final, index, *args)


def test_individual_exit_addendum_cannot_infer_success_from_native_completion():
    authority, axes, final, _ = caller_data()
    index = "review.md final-digest 01:02:03.004Z Root: caller811 closed with exit0, tool abc."
    args = ("review.md", "final-digest", 7, "record-id", "row-digest", axes)
    batch.check_terminal(authority, final, index, *args)
    with pytest.raises(ValueError):
        batch.check_terminal(
            authority, final, index.replace("closed with exit0", "still pending"), *args
        )


def test_corrected_review_requires_both_immutable_versions():
    correction = {
        "file": "fix",
        "event": "report patch",
        "original": "old-time",
        "corrected": "new-time",
    }
    args = (
        correction,
        "final old-time",
        "final-sha",
        "fix fix-sha new-time",
        {"fix": {"sha256": "fix-sha"}},
    )
    batch.check_correction(*args, {"fix": b"final-sha old-time changed to new-time"})
    with pytest.raises(ValueError):
        batch.check_correction(*args, {"fix": b"some other final old-time changed to new-time"})


def test_file_alias_cannot_drop_a_registered_input():
    inputs = {"evidence": "sha"}
    rb = {"reviewer_input_sha256": inputs}
    batch.check_research({"files_sha256": inputs}, rb, inputs)
    entry = {"file": "evidence", "sha256": "sha"}
    with pytest.raises(ValueError):
        batch.check_research({"pins": {"first": entry, "second": entry}}, rb, inputs)


@pytest.mark.parametrize(
    "fault", ["extra-listed", "duplicate-listed", "wrong-hash", "wrong-bytes", "wrong-axis"]
)
def test_completion_can_enumerate_itself_but_must_bind_actual_reopened_outputs(fault):
    data = {"assessment": b"a", "READBACK.json": b"rb"}
    refs = {name: {"sha256": batch.core.sha(body)} for name, body in data.items()}
    axes = {"claim": "value"}
    actual = {"assessment": {"sha256": refs["assessment"]["sha256"], "bytes": 1}}
    rb = {
        "reopened_outputs": actual,
        "checks": {"validated_enum_paths": {"axes.claim.category": "value"}},
    }
    end = {
        "artifacts": ["assessment", "READBACK.json", "completion.json"],
        "readback": {
            "file": "READBACK.json",
            "bytes": 2,
            "sha256": refs["READBACK.json"]["sha256"],
        },
    }
    batch.check_outputs(data, refs, rb, end, {"assessment"}, axes)
    if fault == "extra-listed":
        end["artifacts"].append("another")
    elif fault == "duplicate-listed":
        end["artifacts"].append("assessment")
    elif fault == "wrong-hash":
        end["readback"]["sha256"] = "0" * 64
    elif fault == "wrong-bytes":
        actual["assessment"]["bytes"] = 100
    else:
        axes["claim"] = "different"
    with pytest.raises(ValueError):
        batch.check_outputs(data, refs, rb, end, {"assessment"}, axes)
