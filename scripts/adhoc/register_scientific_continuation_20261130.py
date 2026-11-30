#!/usr/bin/env python3
"""Register one existing scientific reviewer's next private case, #220/#228/#267.

2026-11-30. Inputs: exact private continuation request and original caller/input,
history, prompt and runtime pins. Outputs: a read-only plan, or an exclusive
private registration with the original native history beforeimage. No native
turn, source acquisition, canary, SAVE, seal, score or model override is executed.
The maintained original caller imports and existing-reservation validator remain
unchanged. Actual same-thread delivery and its terminal evidence are separate.
Trusted cooperating workspace; the registration is not a native writer lock.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

SCHEMA = "edgemech-scientific-continuation/v1"
CALLER = "4f11eabd73bcd839e20538fd94e73fd14fa372439cbf92bd71a88d516e312118"
TRANSPORT = "473779993ab114e1279699fccaa9102c7fb1c203826f110b5de0cc37bff5ffa0"
SHA = re.compile(r"[0-9a-f]{64}")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
HELPER = Path(__file__).resolve()


def require(value, message):
    if not value:
        raise ValueError(message)


def document(raw):
    def unique(items):
        result = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key")
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=unique)
    require(type(value) is dict, "Expected object")
    return value


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def read(path, expected):
    require(type(expected) is str and SHA.fullmatch(expected), "Exact hash required")
    path = Path(path)
    require(path.is_absolute() and ".." not in path.parts, "Absolute direct input required")
    for parent in path.parents:
        require(stat.S_ISDIR(parent.lstat().st_mode), "Indirect input ancestor")
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
            and before.st_size <= 64 * 1024 * 1024, "Invalid input file")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(stat.S_ISREG(opened.st_mode)
                and (opened.st_dev, opened.st_ino) == (before.st_dev, before.st_ino),
                "Input identity changed")
        raw = stream.read(64 * 1024 * 1024 + 1)
    after = path.lstat()
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_mode)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode)
            and len(raw) == before.st_size and sha(raw) == expected, "Input bytes changed")
    return raw


def pin_read(pin):
    require(type(pin) is dict and set(pin) == {"path", "sha256"}, "Invalid input pin")
    return read(Path(pin["path"]), pin["sha256"])


def load_caller(path):
    """Load only the previously reviewed caller and its exact maintained dependency."""
    path = Path(path)
    read(path, CALLER)
    read(path.with_name("stage_science_clone_intake_20261129.py"), TRANSPORT)
    require("stage_science_clone_intake_20261129" not in sys.modules,
            "Fresh process required")
    old = sys.path[0]
    try:
        sys.path[0] = str(path.parent)
        spec = importlib.util.spec_from_file_location("continuation_original_caller", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path[0] = old
    require(module.HELPER == path and module.TRANSPORT
            == path.with_name("stage_science_clone_intake_20261129.py"),
            "Wrong caller/dependency origin")
    return module


def terminal(raw, thread, expected_context, expected_terminal, root):
    require(type(thread) is str and UUID.fullmatch(thread), "Invalid native thread")
    events = [document(line) for line in raw.splitlines() if line]
    identities = [e["payload"] for e in events if e.get("type") == "session_meta"]
    require(len(identities) == 1 and identities[0].get("id") == thread
            and identities[0].get("cwd") == str(root), "Native identity/cwd differs")
    contexts = [e["payload"] for e in events if e.get("type") == "turn_context"]
    require(bool(contexts), "Missing actual native context")
    require(set(expected_context) == {"model", "effort", "approval_policy", "sandbox_policy"},
            "Incomplete expected native settings")
    require(all({k: c.get(k) for k in expected_context} == expected_context
                and c.get("cwd") == str(root) for c in contexts),
            "Native settings changed")
    lifecycle = [e for e in events if e.get("type") == "event_msg"
                 and e.get("payload", {}).get("type") in
                 {"task_started", "task_complete", "turn_aborted"}]
    require(bool(lifecycle), "Missing native lifecycle")
    last = lifecycle[-1]
    require(last["payload"].get("type") == "task_complete"
            and {"turn_id": last["payload"].get("turn_id"),
                 "timestamp": last.get("timestamp")} == expected_terminal
            and contexts[-1].get("turn_id") == expected_terminal["turn_id"],
            "Native turn is not the exact completed turn")
    return {"thread_id": thread, "context": expected_context, "terminal": expected_terminal}


def inventory(files, root):
    """Include ignored files; reject links and nonregular members."""
    rows = []
    for base, directories, names in os.walk(root, followlinks=False):
        for name in directories:
            files.directory(Path(base) / name)
        for name in names:
            path = Path(base) / name
            raw = files.read_regular(path)
            rows.append({"path": str(path), "sha256": sha(raw),
                         "mode": stat.S_IMODE(path.stat().st_mode)})
    return sorted(rows, key=lambda p: p["path"])


def prepare(args):
    request_raw = read(args.request, args.request_sha256)
    data = document(request_raw)
    require(set(data) == {"schema", "helper_sha256", "caller", "original_request",
                         "history", "native_thread", "native_context", "native_terminal",
                         "prompt", "next_case", "output"}, "Invalid continuation request")
    require(data["schema"] == SCHEMA, "Unknown continuation schema")
    read(HELPER, data["helper_sha256"])
    caller = load_caller(data["caller"])
    f = caller.files
    with f.bounded(120):
        original_raw = pin_read(data["original_request"])
        original = document(original_raw)
        require(original.get("schema") == caller.SCHEMA
                and original.get("action") == "reviewer_run", "Wrong original request")
        owner, root = f.directory(Path(original["owner"]["root"])), f.directory(Path(original["root"]))
        require(root != owner and root.is_relative_to(owner)
                and HELPER.is_relative_to(owner) and not HELPER.is_relative_to(root)
                and Path(data["caller"]).is_relative_to(owner),
                "Continuation/caller/clone ownership differs")
        for pin in (data["original_request"], data["prompt"]):
            require(Path(pin["path"]).is_relative_to(owner), "Private stage input outside owner")
        require(args.request.is_relative_to(owner), "Request outside owner")
        require(Path.cwd().resolve() == root and Path(sys.prefix).resolve() == root / ".venv",
                "Require original clone cwd/interpreter")
        old_args = SimpleNamespace(request=Path(data["original_request"]["path"]),
                                   request_sha256=data["original_request"]["sha256"])
        caller.check_static(original, owner, root, old_args)
        receipt = document(caller.original_pin(root, original["production_receipt"])[1])
        worker, invocation, normalized = caller.normalize_imports(
            root, original["sources"], receipt, original["expected_entry_sys_path"])
        contract = document(caller.original_pin(root, original["invocation"])[1])
        session = contract["session"]
        require(session["reviewer_id"] == original["reviewer_id"], "Reviewer differs")
        previous = f.directory(Path(session["output_root"]))
        require(previous.is_relative_to(root), "Prior output outside clone")
        metadata = document(f.read_regular(previous / "metadata.json"))
        require(metadata.get("status") == "completed" and metadata.get("exit_code") == 0
                and metadata.get("role") == "reviewer"
                and metadata.get("workdir") == str(root), "Prior launcher not completed")
        caller.require_runtime(worker, normalized["runtime"], metadata)
        require(metadata.get("scientific_invocation", {}).get("sha256")
                == original["invocation"]["sha256"], "Prior invocation differs")
        observed = terminal(pin_read(data["history"]), data["native_thread"],
                            data["native_context"], data["native_terminal"], root)
        threads = [document(line).get("thread_id") for line in
                   f.read_regular(previous / "events.jsonl").splitlines()
                   if document(line).get("type") == "thread.started"]
        require(threads == [data["native_thread"]], "Prior launcher/native identity differs")
        invocation_result = invocation.validate(
            root, original["invocation"]["path"], manifest_path=original["manifest"]["path"],
            runtime=normalized["runtime"], receipt_path=root / original["production_receipt"]["path"],
            output=previous, prompt=root / contract["prompt"]["path"], fresh=False)
        replay = worker.verify_receipt(root / original["production_receipt"]["path"],
                                       normalized["runtime"], root, worker.child_environment(root),
                                       reviewer_package=original["manifest"]["path"])
        manifest = document(caller.original_pin(root, original["manifest"])[1])
        input_pins = [{"path": str(f.confined(root, item["path"])),
                       "sha256": item["sha256"]} for item in manifest["files"]]
        input_pins += [{"path": str(f.confined(root, item["path"])),
                        "sha256": item["sha256"]}
                       for item in receipt["production"]["spec"]["execution_files"]]
        for pin in input_pins:
            pin_read(pin)
        require(data["next_case"] in {c["case_id"] for c in manifest["cases"]}
                and data["next_case"] != "fresh-47", "Not a remaining fixed case")
        output = f.confined(root, data["output"], missing=True)
        require(output.parent == Path(session["session_root"])
                and re.fullmatch(r"continuation-[a-z0-9-]+", output.name)
                and not os.path.lexists(output), "Continuation output occupied or misplaced")
        prompt = pin_read(data["prompt"])
        require(0 < len(prompt) <= 65536, "Invalid bounded stage prompt")
        caller.check_static(original, owner, root, old_args)
        caller.require_runtime(worker, caller.runtime(worker, root, receipt), receipt)
        require(list(sys.path) == original["expected_entry_sys_path"], "Import order changed")
        protected = inventory(f, previous) + inventory(f, root / "reviews/structured")
        result = {"schema": SCHEMA, "request_sha256": args.request_sha256,
                  "request": data, "original_request_sha256": sha(original_raw),
                  "runtime": normalized["runtime"], "existing_invocation": invocation_result,
                  "receipt_replay": replay, "native": observed, "protected_files": protected,
                  "input_pins": input_pins,
                  "output": str(output), "status": "preflight_only_no_dispatch",
                  "scientific_approval": False}
        return result, (caller, original, old_args, owner, root, receipt, worker,
                        output, protected, request_raw, prompt)


def register(args, plan, context):
    caller, original, old_args, owner, root, receipt, worker, output, protected, raw, prompt = context
    f = caller.files
    require(args.plan_sha256 is not None and sha(encoded(plan)) == args.plan_sha256,
            "Reviewed plan differs")
    with f.metadata_lease(args.claw), f.bounded(120):
        require(read(args.request, args.request_sha256) == raw, "Stage request changed")
        read(HELPER, plan["request"]["helper_sha256"])
        read(Path(plan["request"]["caller"]), CALLER)
        read(Path(plan["request"]["caller"]).with_name("stage_science_clone_intake_20261129.py"),
             TRANSPORT)
        caller.check_static(original, owner, root, old_args)
        caller.require_runtime(worker, caller.runtime(worker, root, receipt), receipt)
        for pin in plan["input_pins"]:
            pin_read(pin)
        require(inventory(f, Path(plan["existing_invocation"]["session"]["output_root"]))
                + inventory(f, root / "reviews/structured") == protected,
                "Prior outputs or canonical membership changed")
        history = pin_read(plan["request"]["history"])
        require(pin_read(plan["request"]["prompt"]) == prompt, "Stage prompt changed")
        require(not os.path.lexists(output), "Continuation output occupied")
        output.mkdir(mode=0o700, exist_ok=False)
        f.flush_directory(output.parent)
        f.exclusive_bytes(output / "native-history-before.jsonl", history, 0o400)
        f.exclusive_bytes(output / "request.json", raw, 0o400)
        f.exclusive_bytes(output / "TASK.md", prompt, 0o400)
        f.publish(output / "plan.json", plan)
        f.publish(output / "REGISTRATION.json", {
            "schema": SCHEMA, "registered_at_utc": f.utc(),
            "plan_sha256": args.plan_sha256, "request_sha256": args.request_sha256,
            "status": "registered_not_dispatched", "native_thread": plan["native"]["thread_id"],
            "scientific_approval": False})
        require(pin_read(plan["request"]["history"]) == history,
                "Native history changed during registration; preserve partial output")
        for pin in plan["input_pins"]:
            pin_read(pin)
        require(inventory(f, Path(plan["existing_invocation"]["session"]["output_root"]))
                + inventory(f, root / "reviews/structured") == protected,
                "Protected outputs changed during registration; preserve partial output")
    return {"output": str(output), "status": "registered_not_dispatched",
            "plan_sha256": args.plan_sha256}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--request-sha256", required=True)
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--plan-sha256")
    parser.add_argument("--claw", type=Path)
    args = parser.parse_args()
    plan, context = prepare(args)
    if args.register:
        require(args.claw is not None, "Configured CLAW lease root required")
        value = register(args, plan, context)
    else:
        require(args.plan_sha256 is None and args.claw is None, "Unexpected mutation options")
        value = plan
    sys.stdout.buffer.write(encoded(value))


if __name__ == "__main__":
    main()
