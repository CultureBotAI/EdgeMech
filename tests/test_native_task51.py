"""Synthetic independent native-Task51 disposition and output binding checks, 2026-12-10."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verified_native_task51_20261210 import (  # noqa: E402
    ALL_OUTPUTS,
    checked_bounded_observer,
    checked_observer,
)


def test_binds_ten_artifacts_separate_hold_and_terminal_clock():
    pins = {name: {"sha256": hashlib.sha256(name.encode()).hexdigest()} for name in ALL_OUTPUTS}
    samples = "\n".join(f"{name} {pins[name]['sha256']}" for name in sorted(pins))
    text = ("# Sample\n\nPASS for the actual own-case execution. HOLD at the page-reading scope. Root observed exit0."
            "\n\nSession test-session task_complete01:23:45.678Z\n\n" + samples)
    assert checked_observer(text, pins, "test-session", 68, 0) == "2026-12-10T01:23:45.678Z"
    for altered in [text.replace("PASS for", "HOLD for"), text.replace("own-case", "elsewhere"),
                    text.replace("execution", "proposal"), text.replace("HOLD", "PASS"), text.replace("exit0", "pending"),
                    text.replace("task_complete", "estimate"), text.replace("test-session", "different"),
                    text.replace(pins["ASSESSMENT.json"]["sha256"], pins["READBACK.json"]["sha256"])]:
        with pytest.raises(ValueError):
            checked_observer(altered, pins, "test-session", 68, 0)
    for count, failures in [(67, 0), (68, 1)]:
        with pytest.raises(ValueError):
            checked_observer(text, pins, "test-session", count, failures)


def test_short_role_table_binds_narrow_document_reads_and_preserves_one_failed_command():
    names = ("ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "EVIDENCE-PINS.sha256", "READBACK.json",
             "COMPLETION.json", "ISSUANCE.md", "NATIVE-FINAL.md", "events.jsonl", "cli.stderr")
    s = "a" * 64
    inspection = dict(file="example.pdf", sha256=s, group_evidence=True, formal_evidence=True, limit=True)
    inputs = {"example.pdf": s}
    pins = {n: {"sha256": hashlib.sha256(n.encode()).hexdigest()} for n in names}
    commands = [{"command": "pdftotext -f 2 -l 3 example.pdf -", "exit_code": 0} for _ in range(9)]
    commands += [{"command": "wc -c", "exit_code": 0} for _ in range(53)]
    commands += [{"command": "cmp first second", "exit_code": 1}]
    lines = [""] * 49
    lines[2] = "Scoped PASS for bounded artifact and source read."
    lines[4] = f"{s} session task_complete 01:34:56.789Z"
    lines[39:49] = [f"{name} {pins[name]['sha256']}" for name in names]
    def run(lines, commands):
        return checked_bounded_observer("\n".join(lines), pins, "session", commands, inspection, inputs)
    assert run(lines, commands) == "2026-12-10T01:34:56.789Z"
    duplicate = list(lines)
    duplicate[5] = "task_complete 01:34:56.790Z"
    with pytest.raises(ValueError, match="independent native terminal"):
        run(duplicate, commands)
    with pytest.raises(ValueError, match="inventory"):
        run(lines, commands[:-1])
    with pytest.raises(ValueError, match="page-selective"):
        run(lines, [{"exit_code": 0, "command": "pdftotext -f 3 other.pdf -"}] + commands[1:])
    lines[39], lines[40] = lines[40], lines[39]
    with pytest.raises(ValueError, match="role"):
        run(lines, commands)
