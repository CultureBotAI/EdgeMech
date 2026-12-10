"""Guard the structured independent-review format in the nonblind census, 2026-12-10."""

import sys
from pathlib import Path, PurePosixPath

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verified_native_json_review_20261210 import (  # noqa: E402
    confirmed_terminal,
    core,
    measured_artifacts,
)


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
