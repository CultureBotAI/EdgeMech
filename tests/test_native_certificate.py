"""Exercise artifact identity, complete acceptance hashes and native message conventions, 2026-12-10."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import nonblind_six_axis_coverage_20261209 as core  # noqa: E402
from verified_native_certificate_20261210 import (  # noqa: E402
    check_controls,
    check_terminal,
    verify_pins,
)


@pytest.mark.parametrize("final", [b"finished", b"finished\n"])
def test_preserve_saved_native_terminal_conventions(final):
    events = [{"type": "thread.started", "thread_id": "t"},
              {"type": "item.completed", "item": {"type": "error", "message": "retained startup notice"}},
              {"type": "turn.started"},
              {"type": "item.completed", "item": {"type": "agent_message", "text": "finished"}},
              {"type": "turn.completed"}]
    stream = b"\n".join(json.dumps(e).encode() for e in events)
    check_terminal(stream, final, "t")
    with pytest.raises(ValueError, match="final agent message"):
        check_terminal(stream, b"changed", "t")
    with pytest.raises(ValueError, match="CLI thread"):
        check_terminal(stream, final, "other")


@pytest.mark.parametrize("additional", [
    [{"type": "turn.failed"}, {"type": "thread.started", "thread_id": "different"}, {"type": "turn.started"}],
    [{"type": "thread.started", "thread_id": "t"}], [{"type": "turn.started"}],
    [{"type": "turn.completed"}], [{"type": "error"}],
])
def test_other_lifecycle_cannot_supply_the_saved_message(additional):
    records = [{"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"}, *additional,
               {"type": "item.completed", "item": {"type": "agent_message", "text": "same bytes"}},
               {"type": "turn.completed"}]
    stream = b"\n".join(json.dumps(record).encode() for record in records)
    with pytest.raises(ValueError, match="lifecycle"):
        check_terminal(stream, b"same bytes", "t")


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "swapped", "size"])
def test_observer_table_binds_every_named_original(mutation):
    docs = {"accept": b"x", "assessment": b"xyz"}
    refs = {n: {"sha256": core.sha(b)} for n, b in docs.items()}
    observed = [{"file": n, "bytes": len(docs[n]), **r} for n, r in refs.items()]
    verify_pins(observed, docs, refs, set(docs))
    if mutation == "duplicate":
        observed.append(observed[0])
    elif mutation == "missing":
        observed.pop()
    elif mutation == "swapped":
        observed[0]["sha256"], observed[1]["sha256"] = observed[1]["sha256"], observed[0]["sha256"]
    else:
        observed[0]["bytes"] += 1
    with pytest.raises(ValueError):
        verify_pins(observed, docs, refs, set(docs))


@pytest.mark.parametrize("field", ["expected", "actual", "match"])
def test_accepted_controls_include_both_measured_and_expected_values(field):
    task = "TASK-1-01.md"
    registration = "REGISTRATION-1-01.json"
    docs = {task: b"one neutral task\n", registration: b"{}", "INPUTS.sha256": b"input"}
    refs = {n: {"sha256": core.sha(b)} for n, b in docs.items()}
    controls = {"control/" + n: r["sha256"] for n, r in refs.items()}
    issued = docs[task] + b"\nIndependent caller-issued SHA256 bindings for this unchanged case task:\n"
    issued += "\n".join(f"{n} {digest}" for n, digest in controls.items()).encode()
    docs["ISSUANCE.md"] = issued + (b"\nVerify these exact expected values before saved acceptance and scientific "
                                      b"inspection. This binding block adds no evidence, rating, quotation allowance or credit.\n")
    reg = {"task_sha256": refs[task]["sha256"], "manifest_sha256": refs["INPUTS.sha256"]["sha256"],
           "research_files": 1, "assessment_targets": 1, "readable_controls": list(controls)}
    bound = {n: {"expected": v, "actual": v, "match": True} for n, v in controls.items()}
    check_controls({"controls": bound}, reg, task, registration, {"one"}, docs, refs)
    bound["control/" + registration][field] = False if field == "match" else "0" * 64
    with pytest.raises(ValueError, match="accepted control"):
        check_controls({"controls": bound}, reg, task, registration, {"one"}, docs, refs)
