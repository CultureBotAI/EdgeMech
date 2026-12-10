"""Guard the structured independent-review format in the nonblind census, 2026-12-10."""

import json
import sys
from pathlib import Path, PurePosixPath

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verified_native_json_review_20261210 import (  # noqa: E402
    confirmed_terminal,
    core,
    measured_artifacts,
    verify_observer_checks,
)
from verified_native_table_20261210 import verify_authored_axis_evidence  # noqa: E402


@pytest.mark.parametrize("key,invalid", [
    ("reason", None), ("reason", " "), ("uncertainty", ""), ("uncertainty", False),
    ("locators", []), ("locators", ["  "]), ("locators", "note"), ("locators", [{}]),
])
def test_structured_axes_require_authored_scope_and_locators(key, invalid):
    item = {"reason": "interpretation", "uncertainty": "limited", "locators": ["file#position"],
            "primary_basis": "independent relation convention"}
    verify_authored_axis_evidence("relation", item, structured=True)
    with pytest.raises(ValueError):
        verify_authored_axis_evidence("relation", {**item, key: invalid}, structured=True)


@pytest.mark.parametrize("ordinal,expected_count", [(6916620, 25), (7174344, 26)])
@pytest.mark.parametrize("mutation", [None, "start", "final", "minimal", "replacement", "failed", "count"])
def test_registered_observer_and_complete_case_checks(ordinal, expected_count, mutation):
    source = Path(__file__).resolve().parents[1] / "docs/reviews/nonblind-native-table-authorities-20261210.json"
    authority = json.loads(source.read_text())["cases"][str(ordinal)]
    required = authority["receipt_table"]["independent_check_names"]
    assert len(required) == expected_count
    owner = authority["independent_owner"]
    start = {"reviewer": owner}
    checks = dict.fromkeys(required, True)
    final = {"owner": owner, "independent_checks": {"all_pass": True, "checks": checks, "count": len(checks)}}
    if mutation == "start":
        start["reviewer"] = "other"
    elif mutation == "final":
        final["owner"] = "other"
    elif mutation == "minimal":
        final["independent_checks"].update(checks={"unrelated": True}, count=1)
    elif mutation == "replacement":
        checks["unrelated"] = checks.pop("reasons_uncertainties_locators")
    elif mutation == "failed":
        checks["reasons_uncertainties_locators"] = 1
    elif mutation == "count":
        final["independent_checks"]["count"] -= 1
    if mutation:
        with pytest.raises(ValueError):
            verify_observer_checks(authority, start, final)
    else:
        verify_observer_checks(authority, start, final)


@pytest.mark.parametrize("mutation", [None, "caller", "tool", "failed", "thread", "turn", "provenance"])
def test_native_terminal_and_outer_caller_are_distinct_bindings(mutation):
    authority = {"caller": 3, "exit_tool": "tool", "completed": "when"}
    case = {"context": {"turn_id": "turn"}, "thread_id": "thread"}
    caller = {"handle": 3, "terminal_tool": "tool", "exit_code": 0, "provenance": "Root observed"}
    terminal = {
        "turn_id": "turn", "recorded_at": "when", "rollout_snapshot": {"path": "/native/at-thread.jsonl"},
        "saved_final_matches_native_last_agent_message_bytes": True, "root_outer_process": caller,
        "native_task_complete_count": 1, "native_turn_completed_count": 1,
    }
    final = {"terminal": terminal, "recorded_context": {"turn_id": "turn"}}
    if mutation == "caller":
        caller["handle"] = 4
    elif mutation == "tool":
        caller["terminal_tool"] = "other"
    elif mutation == "failed":
        caller["exit_code"] = False
    elif mutation == "thread":
        terminal["rollout_snapshot"]["path"] = "/native/at-thread-b.jsonl"
    elif mutation == "turn":
        terminal["turn_id"] = "other"
    elif mutation == "provenance":
        caller["provenance"] = ""
    if mutation:
        with pytest.raises(ValueError):
            confirmed_terminal(authority, case, final)
    else:
        assert confirmed_terminal(authority, case, final) == (terminal, caller)


@pytest.mark.parametrize("mutation", [None, "name", "mode", "hash", "size", "extra", "stderr"])
def test_complete_case_artifact_inventory_and_original_files(mutation):
    out = PurePosixPath("/case/output")
    data = {"ASSESSMENT.json": b"saved"}
    refs = {"ASSESSMENT.json": {"sha256": core.sha(b"saved")}}
    inputs = {**data, "events.jsonl": b"event", "cli.stderr": b""}
    artifacts = {n: {"path": str(out / n), "bytes": len(v), "mode": "0600", "sha256": core.sha(v)}
                 for n, v in inputs.items()}
    final = {"saved_artifacts": artifacts,
             "terminal": {"events": artifacts["events.jsonl"].copy(), "cli_stderr": artifacts["cli.stderr"].copy()}}
    item = artifacts["ASSESSMENT.json"]
    if mutation == "name":
        item["path"] = "/another/output/ASSESSMENT.json"
    elif mutation == "mode":
        item["mode"] = "0644"
    elif mutation == "hash":
        item["sha256"] = "0" * 64
    elif mutation == "size":
        item["bytes"] += 1
    elif mutation == "extra":
        artifacts["extra"] = item
    elif mutation == "stderr":
        final["terminal"]["cli_stderr"]["bytes"] = 1
    if mutation:
        with pytest.raises(ValueError):
            measured_artifacts(final, out, set(data), data, refs)
    else:
        assert measured_artifacts(final, out, set(data), data, refs) == {
            "ASSESSMENT.json": {"bytes": 5, "sha256": core.sha(b"saved")}}
