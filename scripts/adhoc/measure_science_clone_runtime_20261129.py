#!/usr/bin/env python3
"""Measure an existing science clone in a distinct, bounded private attempt.

Purpose: #220/#228/#206, UTC2026-11-29. Inputs: owned root, hash-bound private
request, preserved failed setup, frozen clone/source and reviewed producer pins.
Outputs: read-only plan, or exclusive measurement plan/streams/receipt and result.
Reuses the maintained inspector and process runner; never retries provisioning,
installs, copies evidence, launches reviewers, saves, checks or scores science.
Original setup remains failed even if this current observation succeeds.
Exact source/test/plan/invocation review is required before --measure.
Trusted cooperating workspace, not a hostile filesystem-swap guarantee.
"""
from __future__ import annotations

import argparse
import os
import stat
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_science_clone_runtime_20261129 as provision  # noqa: E402

files = provision.files
require = files.require
HELPER = Path(__file__).resolve()
SCHEMA = "edgemech-current-science-runtime-measurement-input/v1"
RESULT = "edgemech-current-science-runtime-measurement/v1"
STEPS = ("clone", "fetch", "checkout", "sync", "pip-check", "probe")


def input_pin(root, binding):
    provision.exact_keys(binding, {"path", "sha256"}, "retained input")
    path = files.confined(root, binding["path"])
    raw = files.read_regular(path, binding["sha256"])
    return path, raw


def pin(path):
    raw = files.read_regular(path)
    return {"sha256": files.digest(raw), "bytes": len(raw),
            "mode": stat.S_IMODE(path.stat().st_mode)}


def preserved_setup(root, plan, failure, plan_path, failure_path):
    """Read only the named retained attempt evidence, never its caches/full bodies."""
    original = files.directory(provision.absolute(plan["attempt"]))
    require(original.is_relative_to(root), "Original attempt outside owner")
    require(plan_path == original / "plan.json" and failure_path == original / "failure.json",
            "Original plan/failure locators differ")
    require(not os.path.lexists(original / "completion.json"),
            "Original completion marker exists; preserve and inspect")
    require(failure.get("schema") == provision.RESULT
            and failure.get("status") == "failed_partial_preserved"
            and failure.get("completion_marker_may_exist") is False,
            "Original failed setup disposition differs")
    completed = failure.get("completed_steps")
    require(type(completed) is list and [row.get("name") for row in completed] == list(STEPS[:5])
            and all(type(row.get("exit_code")) is int and row["exit_code"] == 0
                    for row in completed), "Original successful-step boundary differs")
    pins = {str(plan_path): pin(plan_path), str(failure_path): pin(failure_path)}
    for number, name in enumerate(STEPS):
        folder = files.directory(files.confined(original, "steps/" + name))
        receipt_path = files.confined(folder, "receipt.json")
        raw = files.read_regular(receipt_path)
        receipt = files.document(raw)
        require(receipt.get("name") == name and receipt.get("termination") == "exited"
                and type(receipt.get("exit_code")) is int
                and ((receipt["exit_code"] == 0) if number < 5
                     else (receipt["exit_code"] != 0)),
                "Original child exit/termination is not the retained failed-probe boundary")
        if number < 5:
            reference = completed[number]["receipt"]
            require(reference == {"path": str(receipt_path), "bytes": len(raw),
                                  "sha256": files.digest(raw)},
                    "Original completed-step receipt binding differs")
        pins[str(receipt_path)] = pin(receipt_path)
        invocation = files.confined(folder, "invocation.json")
        invoked = files.document(files.read_regular(invocation))
        provision.exact_keys(invoked, {"name", "argv", "cwd", "started_at_utc", "exit_code",
                                       "termination", "environment"}, "original invocation")
        require(invoked["exit_code"] is None and invoked["termination"] == "not_started"
                and all(invoked[key] == receipt.get(key) for key in
                        ("name", "argv", "cwd", "started_at_utc", "environment")),
                "Original invocation differs from terminal receipt")
        pins[str(invocation)] = pin(invocation)
        for stream in ("stdout", "stderr"):
            path = files.confined(folder, stream)
            require(provision.stream_pin(path) == receipt.get(stream),
                    "Original stream binding differs")
            pins[str(path)] = pin(path)
    return pins


def _prepare(args, *, occupied=False):
    root = files.directory(args.owned_root)
    request = provision.absolute(str(args.request))
    require(request.is_relative_to(root), "Request outside owned root")
    data = files.document(files.read_regular(
        files.confined(root, str(request.relative_to(root))), args.request_sha256))
    provision.exact_keys(data, {"schema", "owner", "original_plan", "original_failure", "original_probe",
                               "retained_inputs", "attempt", "helper_sha256",
                               "provisioning_sha256", "transport_sha256",
                               "timeout_seconds", "output_bytes"}, "measurement request")
    require(data["schema"] == SCHEMA, "Unknown measurement schema")
    for key, path in (("helper_sha256", HELPER),
                      ("provisioning_sha256", provision.HELPER),
                      ("transport_sha256", provision.TRANSPORT)):
        files.read_regular(path, data[key])
    require(type(data["timeout_seconds"]) is int and 0 < data["timeout_seconds"] <= 120
            and type(data["output_bytes"]) is int and 0 < data["output_bytes"] <= 8 * 1024 * 1024,
            "Invalid measurement limits")
    old_path, raw = input_pin(root, data["original_plan"])
    old = files.document(raw)
    failure_path, raw = input_pin(root, data["original_failure"])
    failure = files.document(raw)
    probe_path, _ = input_pin(root, data["original_probe"])
    require(probe_path == Path(old["attempt"]) / "steps/probe/receipt.json",
            "Original probe receipt locator differs")
    require(old.get("schema") == provision.RESULT
            and old.get("scientific_authorization") is False
            and old.get("authorizes_reviewer_launch") is False
            and type(old.get("production_coverage")) is int and old["production_coverage"] == 0,
            "Original setup classification differs")
    provision.exact_keys(old["tools"], {"git", "uv", "python", "codex"}, "tools")
    for binding in old["tools"].values():
        provision.executable(binding)
    git = old["tools"]["git"]["path"]
    require(data["owner"] == old["owner"] == provision.owner_state(root, git),
            "Owner state changed")
    require(old["owner_root"] == str(root), "Original owner differs")
    source, destination, original = (files.directory(provision.absolute(old[key]))
                                     for key in ("source", "destination", "attempt"))
    require(all(path.is_relative_to(root) for path in (source, destination, original)),
            "Original source/destination/attempt outside owner")
    rel = files.relative(data["attempt"])
    require(rel.parts[0] == ".temp" and len(rel.parts) > 1, "Durable private attempt required")
    attempt = files.confined(root, str(rel), missing=True)
    files.directory(attempt.parent)
    protected = (source, destination, original, request, HELPER,
                 provision.HELPER, provision.TRANSPORT)
    require(all(not attempt.is_relative_to(path) and not path.is_relative_to(attempt)
                for path in protected), "Measurement output overlaps protected input")
    if occupied:
        files.directory(attempt)
    else:
        require(not os.path.lexists(attempt), "Occupied measurement attempt; preserve, never retry")
    pins = preserved_setup(root, old, failure, old_path, failure_path)
    require(type(data["retained_inputs"]) is list, "Retained input list required")
    for binding in data["retained_inputs"]:
        path, _ = input_pin(root, binding)
        require(not path.is_relative_to(attempt), "Retained input overlaps output")
        require(str(path) not in pins, "Duplicate retained input")
        pins[str(path)] = pin(path)
    for location in (source, destination):
        require(provision.inspect_checkout(location, git, old["revision"], old["tree"])
                == old["files"], "Frozen source/clone inventory differs")
    require(provision.runtime_keys(files.read_regular(source / provision.LAUNCHER))
            == old["runtime_keys"], "Runtime key contract differs")
    for name, key in ((provision.PROBE, "probe_sha256"),
                      (provision.LAUNCHER, "launcher_sha256")):
        require(old["files"][name]["sha256"] == old[key], "Maintained input pin differs")
    contract = files.document(files.read_regular(source / "src/edgemech/contract-pins.json"))
    require(contract["commit"] == old["contract_commit"]
            and sum(len(value) for value in contract["packages"].values()) == old["contract_files"],
            "Contract description differs")
    files.directory(destination / ".venv/bin")
    python = destination / ".venv/bin/python"
    provision.executable({"path": str(python), "resolved": str(python.resolve(strict=True)),
                          "sha256": old["tools"]["python"]["sha256"]})
    require(python.resolve(strict=True) == Path(old["tools"]["python"]["resolved"]),
            "Clone interpreter target changed")
    plan = {key: old[key] for key in ("owner_root", "owner", "source", "destination", "revision",
                                    "tree", "tools", "files", "runtime_keys", "contract_commit",
                                    "contract_files", "probe_sha256", "launcher_sha256")}
    plan.update(schema=provision.RESULT, scope="distinct_current_runtime_measurement",
                request=str(request), request_sha256=args.request_sha256,
                measurement_helper_sha256=data["helper_sha256"],
                producer_sha256=data["provisioning_sha256"],
                transport_sha256=data["transport_sha256"], attempt=str(attempt),
                timeouts={"total": 120, "probe": data["timeout_seconds"],
                          "output_bytes": data["output_bytes"]},
                original_setup={"status": "FAILED", "attempt": str(original),
                                "plan": data["original_plan"], "failure": data["original_failure"],
                                "probe": data["original_probe"],
                                "termination_scope": "Five successful steps; failed exited probe"},
                preserved_inputs=pins, scientific_authorization=False,
                authorizes_reviewer_launch=False, production_coverage=0)
    plan["environment"] = provision.child_environment(plan)
    plan["commands"] = [measurement_command(plan, "<reviewed-measurement-plan-sha256>")]
    return plan


def prepare(args):
    with files.bounded(120):
        return _prepare(args)


def measurement_command(plan, plan_sha256):
    return {"name": "probe",
            "argv": [str(Path(plan["destination"]) / ".venv/bin/python"), "-B",
                     str(provision.HELPER), "--inspect-plan", str(Path(plan["attempt"]) / "plan.json"),
                     "--inspect-plan-sha256", plan_sha256],
            "cwd": plan["destination"], "timeout_seconds": plan["timeouts"]["probe"]}


def measure(args):
    attempt, identity = None, None
    started = files.utc()
    deadline = time.monotonic() + 120
    try:
        with files.bounded(120):
            plan = _prepare(args)
            raw = provision.encoded(plan)
            require(type(args.plan_sha256) is str and files.SHA.fullmatch(args.plan_sha256)
                    and files.digest(raw) == args.plan_sha256, "Reviewed measurement plan differs")
            require(_prepare(args) == plan, "Inputs changed before reservation")
            attempt = Path(plan["attempt"])
            attempt.mkdir(mode=0o700)
            identity = (attempt.stat().st_dev, attempt.stat().st_ino)
            files.flush_directory(attempt.parent)
            files.publish(attempt / "plan.json", plan)
            for name in ("home", "tmp", "cache/uv", "steps"):
                files.ensure_parents(attempt, Path(name))
            require(_prepare(args, occupied=True) == plan, "Inputs changed before measurement")
            receipt = provision.run_step(plan, measurement_command(plan, args.plan_sha256),
                                         deadline=deadline)
            require(_prepare(args, occupied=True) == plan, "Inputs changed after measurement")
            require((attempt.stat().st_dev, attempt.stat().st_ino) == identity,
                    "Measurement attempt identity changed")
            for name in ("stdout", "stderr"):
                path = attempt / "steps/probe" / name
                require(provision.stream_pin(path) == receipt[name], "Measured stream changed")
            probe = files.document(files.read_regular(attempt / "steps/probe/stdout",
                                                      receipt["stdout"]["sha256"],
                                                      receipt["stdout"]["bytes"]))
            provision.validate_probe_result(plan, probe)
            result = {"schema": RESULT, "status": "current_runtime_measured_not_scientific_ready",
                      "started_at_utc": started, "finished_at_utc": files.utc(),
                      "plan_sha256": args.plan_sha256,
                      "measurement_helper_sha256": plan["measurement_helper_sha256"],
                      "step": provision.stream_pin(attempt / "steps/probe/receipt.json"),
                      "probe": probe, "original_setup_status": "FAILED",
                      "original_setup_reclassified": False, "scientific_authorization": False,
                      "authorizes_reviewer_launch": False, "production_coverage": 0,
                      "retry_or_cleanup_authorized": False}
            files.publish(attempt / "completion.json", result)
            return result
    except BaseException as error:
        if identity is not None:
            try:
                files.directory(attempt)
                require((attempt.stat().st_dev, attempt.stat().st_ino) == identity,
                        "Measurement attempt identity changed")
                files.publish(attempt / "failure.json", {
                    "schema": RESULT, "status": "measurement_failed_partial_preserved",
                    "started_at_utc": started, "finished_at_utc": files.utc(),
                    "error_type": type(error).__name__, "original_setup_status": "FAILED",
                    "completion_marker_may_exist": os.path.lexists(attempt / "completion.json"),
                    "retry_or_cleanup_authorized": False, "scientific_authorization": False})
            except BaseException:
                pass  # Keep pending/completed/failed evidence and propagate the real failure.
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owned-root", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--request-sha256", required=True)
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--plan-sha256")
    args = parser.parse_args()
    require(bool(args.plan_sha256) == args.measure, "Only --measure accepts/requires a reviewed plan")
    os.umask(0o077)
    result = measure(args) if args.measure else prepare(args)
    sys.stdout.buffer.write(provision.encoded(result))


if __name__ == "__main__":
    main()
