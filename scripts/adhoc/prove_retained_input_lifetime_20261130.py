#!/usr/bin/env python3
"""Fresh-process positive and negative controls for the sole-writer intake.

Purpose: M80-C1..C6/OWNER-BRANCH-001 and issues220/228; UTC2026-11-30.
Inputs: exact helper, synthetic probe and focused tests. Outputs: exclusive
private source copies, commands/logs/JUnit/results in this owned repair tree.
Mutations affect isolated copies only. The EOF control reproduces the old
holder loop with a separate synthetic writer, not the historical full CLI.
No real input/lease/compiler, scientific SAVE or source mutation is performed.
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

SOURCE = "scripts/adhoc/stage_retained_science_inputs_20261129.py"
PROBE = "scripts/adhoc/probe_retained_input_lifetime_20261129.py"
TEST = "tests/test_retained_science_input_intake_20261129.py"
CONTROLS = {
    "timer_removed": (
        b"            signal.setitimer(signal.ITIMER_REAL, self.seconds)\n",
        b"            signal.setitimer(signal.ITIMER_REAL, 0)\n",
        "test_actual_timer_latches_cancellation_and_restores_control", "< 0.5"),
    "cancellation_latch_removed": (
        b"        if self.cancelled is not None:\n            raise Cancelled(self.cancelled)\n",
        b"        if False:\n            raise Cancelled(self.cancelled)\n",
        "test_early_cancellation_is_latched_even_before_time_budget_expires", "DID NOT RAISE"),
    "captured_expiry_replaced_by_default": (
        b"        self.expiry = before + expires.timestamp() - self.wall - args.clock_tolerance\n",
        b"        self.expiry = before + 3600  # Incorrect default replaces actual expiry.\n",
        "test_short_captured_expiry_refuses_before_attempt", "DID NOT RAISE"),
    "release_result_ignored": (
        b"    guard.released()\n", b"    pass  # Incorrectly ignore release evidence.\n",
        "test_failed_release_cannot_be_reported_as_success", "DID NOT RAISE"),
    "owner_branch_omitted": (
        b'                "branch": git(Path(value["owner"]["root"]), budget,\n'
        b'                              "branch", "--show-current").decode().strip(),\n',
        b"", "test_owner_same_head_branch_change_under_lease_is_detected", "DID NOT RAISE"),
    "detached_branch_admitted": (
        b'        require(type(pin["branch"]) is str and bool(pin["branch"])\n'
        b'                and pin["branch"] not in {"main", "master"}\n'
        b'                and git(root, budget, "branch", "--show-current").decode().strip() == pin["branch"],\n'
        b'                "Feature branch changed")\n'
        b'        require(git(root, budget, "symbolic-ref", "--quiet", "HEAD").decode().strip()\n'
        b'                == "refs/heads/" + pin["branch"], "Attached feature branch required")\n',
        b'        require(pin["branch"] not in {"main", "master"}\n'
        b'                and git(root, budget, "branch", "--show-current").decode().strip() == pin["branch"],\n'
        b'                "Feature branch changed")\n',
        "test_detached_or_invalid_branch_cannot_be_planned_or_derived[destination]", "DID NOT RAISE"),
    "terminal_response_outside_timer": (
        b'            terminal_output(encoded(result), budget)\n            budget.check()\n',
        b'        print(encoded(result).decode(), end="", flush=True)\n',
        "test_terminal_serializer_stays_in_child_budget", "Terminal serialization exceeded budget"),
    "blocking_error_diagnostic": (
        b'        diagnostic(error)\n',
        b'        print("synthetic error", file=sys.stderr, flush=True)\n',
        "test_main_terminal_channels_are_bounded_without_buffered_shutdown[stderr-backpressure]",
        "Terminal channel did not exit within bounded test allowance"),
}


def execute(output):
    originals = {name: read_regular(ROOT / name) for name in (SOURCE, PROBE, TEST)}
    for old, _, _, _ in CONTROLS.values():
        if originals[SOURCE].count(old) != 1:
            raise ValueError("Each mutation anchor must occur exactly once")
    checked_path(output, "directory", base=WORK, absent=True)
    output = reserve(output)
    runs = []
    for name in ("positive", *CONTROLS, "separate_holder_eof"):
        case = output / name
        checkout = case / "synthetic-checkout"
        sources = []
        for relative, raw in originals.items():
            if relative == SOURCE and name in CONTROLS:
                old, new, _, _ = CONTROLS[name]
                raw = raw.replace(old, new)
            with directory((checkout / relative).parent, create=True):
                pass
            sources.append(save(checkout / relative, raw))
        with directory(case / "tmp", create=True):
            pass
        env = {"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1",
               "PYTHONPATH": str(ROOT / "src"), "PYTHONPYCACHEPREFIX": str(case / "pycache"),
               "TMPDIR": str(case / "tmp"), "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
        if name == "positive":
            target, assertion = TEST, None
        elif name == "separate_holder_eof":
            target = TEST + "::test_stdin_eof_does_not_release_active_sole_writer"
            assertion = "Active writer lost lease on EOF"
            env["EDGE_RETAINED_EOF_VARIANT"] = "legacy-eof"
        else:
            _, _, selected, assertion = CONTROLS[name]
            target = TEST + "::" + selected
        command = [sys.executable, "-B", "-m", "pytest", "-q", "--tb=short", target,
                   "--basetemp=" + str(case / "fixtures"), "--junitxml=" + str(case / "junit.xml"),
                   "-p", "no:cacheprovider"]
        save_json(case / "command.json", command)
        result = subprocess.run(command, cwd=checkout, env=env, capture_output=True,
                                timeout=180, check=False)
        stdout = save(case / "stdout", result.stdout)
        stderr = save(case / "stderr", result.stderr)
        save(case / "exit-code", str(result.returncode).encode() + b"\n")
        xml = read_regular(case / "junit.xml")
        cases = ET.fromstring(xml).findall(".//testcase")
        failed = [node for node in cases if node.find("failure") is not None]
        errors = [node.attrib["name"] for node in cases if node.find("error") is not None]
        skipped = [node.attrib["name"] for node in cases if node.find("skipped") is not None]
        if name == "positive":
            meaningful = result.returncode == 0 and len(cases) >= 66 and not failed
        else:
            expected = target.partition("::")[2]
            meaningful = (result.returncode == 1 and len(cases) == len(failed) == 1
                          and failed[0].attrib["name"] == expected
                          and assertion in (failed[0].find("failure").text or ""))
        runs.append({"name": name, "exit_code": result.returncode, "tests": len(cases),
                     "failures": [node.attrib["name"] for node in failed], "errors": errors,
                     "skips": skipped, "meaningful": meaningful and not errors and not skipped,
                     "sources": sources, "stdout": stdout, "stderr": stderr,
                     "junit_sha256": digest(xml)})
    unchanged = all(read_regular(ROOT / name) == raw for name, raw in originals.items())
    result = {"classification": "SYNTHETIC_SOLE_WRITER_CONTROLS_NOT_LIVE_INTAKE",
              "producer": pin(Path(__file__)),
              "original_inputs": {name: digest(raw) for name, raw in originals.items()},
              "original_inputs_unchanged": unchanged, "runs": runs,
              "passed": unchanged and all(run["meaningful"] for run in runs),
              "scientific_review_coverage": 0,
              "limit": "Finite synthetic tests, not unconditional process/host or live-data acceptance."}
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
