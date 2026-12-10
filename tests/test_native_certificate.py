"""Exercise artifact identity, complete acceptance hashes and native message conventions, 2026-12-10."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import nonblind_six_axis_coverage_20261209 as core  # noqa: E402
from verified_native_certificate_20261210 import (  # noqa: E402
    check_controls,
    check_startup,
    check_terminal,
    confirm_observer_caller,
    observed_outer_399,
    verify_pins,
)


@pytest.mark.parametrize("layout", ["pending", "instant", "interval", "structured"])
def test_later_root_checkpoint_agrees_with_each_available_earlier_caller_field(layout):
    t0, t1 = "2026-12-10T01:02:03Z", "2026-12-10T01:02:04Z"
    later = {"handle": 4, "tool": "abc123", "exit_code": 0, "observed_from_utc": t0,
             "observed_through_utc": t1 if layout in ("pending", "interval") else t0}
    if layout == "structured":
        details = {"independent_scope": {"/outer_terminal_attributed_to_Root": {
            "handle": 4, "tool": "abc123", "exit_code": 0, "observed_utc": t0}}}
    else:
        pending = layout == "pending"
        statement = {"pending": "later exit observation is separate",
                     "instant": "exit0 toolabc123 observed01:02:03Z, exact outer finish unknown",
                     "interval": "exit0 in toolabc123 observed within01:02:03–01:02:04Z; no exact finish"}[layout]
        details = {"observer_scope": {"outer_handle": 4, "outer_statement": statement,
                  "outer_status": "pending_at_independent_cutoff" if pending else "coordinator_reported_exit_zero"}}
    confirm_observer_caller(details, later)
    with pytest.raises(ValueError, match="handle"):
        confirm_observer_caller(details, later | {"handle": 5})
    if layout != "pending":
        with pytest.raises(ValueError, match="tool"):
            confirm_observer_caller(details, later | {"tool": "bbb111"})
        for key in ("observed_from_utc", "observed_through_utc"):
            with pytest.raises(ValueError, match="window"):
                confirm_observer_caller(details, later | {key: "2026-12-10T01:05:00Z"})


@pytest.mark.parametrize("original,expected", [
    (1, (10, "aaa111", "01:02:03", "01:02:03")), (2, (20, "bbb222", "01:02:03", "01:03:04")),
    (3, (30, "ccc333", "01:02:03", "01:03:04")), (4, (40, "ddd444", "01:07:00", "01:07:00")),
])
def test_checkpoint_restricts_shared_observation_interval_to_its_named_callers(original, expected):
    source = ("All four Root outer calls have now exited0:1/10 toolaaa111 observed01:02:03;"
              "2/20 toolbbb222 and3/30 toolccc333 observed in the01:02:03–01:03:04 interval;"
              "4/40 toolddd444 observed01:07:00. These observation clocks are not invented exact process-finish times.")
    value = observed_outer_399(source.encode(), {}, original)
    handle, tool, start, end = expected
    assert (value["handle"], value["tool"], value["observed_from_utc"], value["observed_through_utc"]) == (
        handle, tool, "2026-12-10T" + start + "Z", "2026-12-10T" + end + "Z")
    assert value["exact_outer_finish_timestamp"] is None
    with pytest.raises(ValueError, match="Repeated caller"):
        observed_outer_399(source.replace("3/30", "2/30").encode(), {}, original)
    with pytest.raises(ValueError, match="No caller observation"):
        observed_outer_399(source.encode(), {}, 5)


@pytest.mark.parametrize("layout", ["digest", "named"])
@pytest.mark.parametrize("field", ["prior", "reviewer", "session", "turn", "disposition", "issued", "acceptance"])
def test_startup_matches_prospective_evidence_actual_acceptance_and_final_identity(layout, field):
    refs = {name: {"sha256": core.sha(name.encode())} for name in ["prep", "ISSUANCE.md", "ACCEPTANCE.json"]}
    spec = {"prior": "/prior", "session": "/session", "turn": "/turn", "issuance": "/issued",
            "decision": ["/disposition", "startup passed at its own scope"]}
    prior = refs["prep"]["sha256"] if layout == "digest" else refs["prep"] | {"path": "/somewhere/prep"}
    startup = {"prior": prior, "reviewer": "observer", "session": "session one", "turn": "turn one",
               "disposition": spec["decision"][1], "issued": refs["ISSUANCE.md"]["sha256"],
               "acceptance": refs["ACCEPTANCE.json"].copy()}
    args = (spec, startup, "prep", refs, "observer", "session one", "turn one")
    check_startup(*args)
    if field == "acceptance":
        startup[field]["sha256"] = refs["ISSUANCE.md"]["sha256"]
    else:
        startup[field] = "different"
    with pytest.raises(ValueError):
        check_startup(*args)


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
    split = {"expected_sha256_from_caller": controls.copy(), "measured_sha256": controls.copy()}
    check_controls(split, reg, task, registration, {"one"}, docs, refs)
    if field == "match":
        split["controls"] = bound
    else:
        key = "expected_sha256_from_caller" if field == "expected" else "measured_sha256"
        split[key]["control/" + registration] = "0" * 64
    with pytest.raises(ValueError, match="controls|declarations"):
        check_controls(split, reg, task, registration, {"one"}, docs, refs)
    bound["control/" + registration][field] = False if field == "match" else "0" * 64
    with pytest.raises(ValueError, match="accepted control"):
        check_controls({"controls": bound}, reg, task, registration, {"one"}, docs, refs)
