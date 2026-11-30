#!/usr/bin/env python3
"""Exercise bounded audit regressions in fresh, isolated offline pytest processes.

Purpose: INTAKE-LEASE-DEADLINE-076-001 and issue228 source/result provenance.
Inputs: exact local audit/receipt sources and their synthetic focused tests.
Outputs: exclusive private source copies, mutations, argv, logs, JUnit and result
below the owned repair tree. Date: 2026-11-29. No live intake or lease is run.
The legacy-wait control routes parsed options through the retained historical
1800-second command path; other controls remove one prospective protection.
Only isolated copies change. Original source and all historical receipts remain.
Issue266, 2026-11-30: retain incomplete-control diagnostics and stop before any
subsequent control; an infrastructure failure is never a meaningful negative.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from preparation_repair_audit_20261126 import (
    ROOT,
    WORK,
    checked_path,
    digest,
    directory,
    pin,
    read_regular,
    reserve,
    save,
    save_json,
)

SOURCE = "scripts/adhoc/preparation_repair_audit_20261126.py"
TEST = "tests/test_preparation_repair_audit_20261126.py"
INPUTS = (SOURCE, TEST, "scripts/adhoc/preparation_receipt_20261126.py")
CONTROLS = {
    "legacy_wait": (
        b"    options = bounded_options(timeout_seconds, deadline_monotonic_ns, "
        b"termination_grace_seconds)\n",
        b"    options = None  # Retained legacy unbounded-by-caller path.\n",
        "test_bounded_timeout_stops_writer_and_retains_partial_bytes[False]",
        "assert result.returncode == 124",
    ),
    "expired_start_allowed": (
        b"    if remaining <= 0:\n", b"    if False:  # Removed pre-launch refusal.\n",
        "test_absolute_deadline_reserves_cleanup_and_refuses_expired_start",
        'assert observed["outcome"] == "deadline_exhausted"',
    ),
    "direct_child_only": (
        b"                os.killpg(pgid, signum)\n",
        b"                process.send_signal(signum)\n",
        "test_same_group_child_is_stopped_and_reaped_before_receipt",
        "assert result.returncode == 124",
    ),
    "cleanup_failure_ignored": (
        b"            if process is not None and not close_command_group(process, grace, "
        b"observation):\n",
        b"            if process is not None and not close_command_group(process, grace, "
        b"observation) and False:\n",
        "test_cleanup_observation_failure_cannot_claim_release_evidence",
        "assert result.returncode == 125",
    ),
}


def evaluate_control(name, case, command, checkout, env, source_pins):
    """Retain one terminal control record, including incomplete executions."""
    exit_code, raw_stdout, raw_stderr = None, b"", b""
    outcome, diagnostics = "completed", []
    try:
        completed = subprocess.run(command, cwd=checkout, env=env, capture_output=True,
                                   timeout=120, check=False)
        exit_code, raw_stdout, raw_stderr = (
            completed.returncode, completed.stdout, completed.stderr)
    except subprocess.TimeoutExpired as exc:
        outcome = "timeout"
        raw_stdout, raw_stderr = exc.stdout or b"", exc.stderr or b""
        diagnostics.append(f"{type(exc).__name__}: {exc}")
    except OSError as exc:
        outcome = "spawn_failed"
        diagnostics.append(f"{type(exc).__name__}: {exc}")
    stdout = save(case / "stdout", raw_stdout)
    stderr = save(case / "stderr", raw_stderr)
    # An interrupted launch has no observed exit code; never invent a command status.
    if exit_code is not None:
        save(case / "exit-code", f"{exit_code}\n".encode())

    xml, cases, failed, errors, skipped = None, [], [], [], []
    try:
        xml = read_regular(case / "junit.xml")
    except (OSError, ValueError) as exc:
        if outcome == "completed":
            outcome = "junit_unavailable"
        diagnostics.append(f"JUnit read failed: {type(exc).__name__}: {exc}")
    else:
        try:
            report = ET.fromstring(xml)
            if report.tag not in {"testsuite", "testsuites"}:
                raise ValueError("Expected a JUnit testsuite or testsuites root")
            cases = report.findall(".//testcase")
            if any(not node.get("name") for node in cases):
                raise ValueError("JUnit testcase is missing its name")
            failed = [node for node in cases if node.find("failure") is not None]
            errors = [node.attrib["name"] for node in cases if node.find("error") is not None]
            skipped = [node.attrib["name"] for node in cases if node.find("skipped") is not None]
        except (ET.ParseError, ValueError) as exc:
            cases, failed, errors, skipped = [], [], [], []
            if outcome == "completed":
                outcome = "junit_invalid"
            diagnostics.append(f"JUnit parse failed: {type(exc).__name__}: {exc}")
    if name == "positive":
        meaningful = exit_code == 0 and len(cases) >= 26 and not failed
    else:
        _, _, expected, assertion = CONTROLS[name]
        meaningful = (exit_code == 1 and len(cases) == len(failed) == 1
                      and failed[0].attrib["name"] == expected
                      and assertion in (failed[0].find("failure").text or ""))
    result = {"name": name, "exit_code": exit_code, "outcome": outcome,
              "diagnostics": diagnostics, "tests": len(cases),
              "failures": [node.attrib["name"] for node in failed],
              "errors": errors, "skipped": skipped,
              "meaningful": outcome == "completed" and meaningful and not errors and not skipped,
              "sources": source_pins, "stdout": stdout, "stderr": stderr,
              "junit_sha256": None if xml is None else digest(xml)}
    save_json(case / "result.json", result)
    return result


def execute(output):
    originals = {name: read_regular(ROOT / name) for name in INPUTS}
    for old, _, _, _ in CONTROLS.values():
        if originals[SOURCE].count(old) != 1:
            raise ValueError("Each control anchor must occur exactly once before reservation")
    checked_path(output, "directory", base=WORK, absent=True)
    output = reserve(output)
    runs = []
    planned_runs = ["positive", *CONTROLS]
    for name in planned_runs:
        case = output / name
        checkout = case / "synthetic-checkout"
        source_pins = []
        for relative, raw in originals.items():
            if relative == SOURCE and name != "positive":
                old, new, _, _ = CONTROLS[name]
                raw = raw.replace(old, new)
            with directory((checkout / relative).parent, create=True):
                pass
            source_pins.append(save(checkout / relative, raw))
        env = {"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1",
               "PYTHONPYCACHEPREFIX": str(case / "pycache"), "TMPDIR": str(case / "tmp"),
               "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
        with directory(case / "tmp", create=True):
            pass
        target = TEST if name == "positive" else TEST + "::" + CONTROLS[name][2]
        command = [sys.executable, "-B", "-m", "pytest", "-q", "--tb=short", target,
                   "--basetemp=" + str(case / "fixtures"),
                   "--junitxml=" + str(case / "junit.xml"),
                   "-o", "cache_dir=" + str(case / "pytest-cache")]
        save_json(case / "command.json", command)
        run = evaluate_control(name, case, command, checkout, env, source_pins)
        runs.append(run)
        if not run["meaningful"]:
            break
    unchanged = all(read_regular(ROOT / name) == raw for name, raw in originals.items())
    result = {
        "classification": "SYNTHETIC_BOUNDED_AUDIT_CONTROLS_NOT_LIVE_INTAKE_OR_LEASE",
        "producer": pin(Path(__file__)),
        "original_inputs": {name: digest(raw) for name, raw in originals.items()},
        "original_inputs_unchanged": unchanged, "runs": runs,
        "planned_runs": planned_runs, "not_run": planned_runs[len(runs):],
        "passed": (unchanged and len(runs) == len(planned_runs)
                   and all(run["meaningful"] for run in runs)),
        "limit": "Component controls only; no enclosing lease deadline/release is certified.",
        "scientific_review_coverage": 0,
    }
    save_json(output / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    result = execute(args.output)
    print(json.dumps({"passed": result["passed"], "runs": [
        {key: run[key] for key in ("name", "exit_code", "tests", "meaningful")}
        for run in result["runs"]]}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
