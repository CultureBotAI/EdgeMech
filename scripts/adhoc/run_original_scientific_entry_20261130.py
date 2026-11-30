#!/usr/bin/env python3
"""Run a separately pinned coordinator caller for original scientific entrypoints.

Purpose: #220/#228, 2026-11-30. Inputs: private hash-bound request, original
same-clone v3 receipt/package/plan, exact module/head/interpreter/path bindings.
Outputs: read-only deterministic plan or exclusive private intent/result records,
plus only the original entrypoint's authorized outputs. No package/source/receipt
rewrite, metadata filtering, function monkeypatch, model selection or new child
helper. An exact single prepended import path is removed; every original runtime
comparison, exclusive output/session gate and ending check remains operative.
The round and original view-adapter imports each have their own exact pinned
single-prepend boundary. All later read-only replay must preserve that runtime.
Requires independent source/tests/publication/exact-command review before use.
Trusted cooperating workspace, not a hostile filesystem-swap guarantee.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from pathlib import Path

import stage_science_clone_intake_20261129 as files

HELPER = Path(__file__).resolve()
TRANSPORT = Path(files.__file__).resolve()
SCHEMA = "edgemech-original-scientific-caller/v1"
SOURCES = {
    "launcher": "scripts/adhoc/run_m5_review_worker_20261116.py",
    "invocation": "scripts/adhoc/scientific_invocation_20261117.py",
    "round": "scripts/adhoc/calibration_round_20261116.py",
    "view_original": "scripts/adhoc/prepare_m5_reviewer_views_20261116.py",
    "view_prior": "scripts/adhoc/prepare_m5_round02_views_20261116.py",
    "view_future": "scripts/adhoc/prepare_m5_future_views_20261117.py",
}
MODULES = {
    "launcher": "run_m5_review_worker_20261116",
    "invocation": "scientific_invocation_20261117",
    "round": "calibration_round_20261116",
    "view_original": "prepare_m5_reviewer_views_20261116",
    "view_prior": "prepare_m5_round02_views_20261116",
    "view_future": "prepare_m5_future_views_20261117",
}
require = files.require


def exact(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), "Invalid " + label)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def original_pin(root, value):
    exact(value, ("path", "sha256"), "original pin")
    path = files.confined(root, value["path"])
    return path, files.read_regular(path, value["sha256"])


def restore_exact_prepend(before, after, source):
    """Remove only the introduced first entry; never deduplicate or reorder."""
    require(type(before) is list and type(after) is list
            and all(type(item) is str for item in before + after),
            "Invalid import path snapshot")
    require(before.count(source) == 1, "Original source path multiplicity differs")
    require(after == [source] + before, "Unexpected import path effect")
    restored = after[1:]
    require(restored == before, "Original import path order not restored")
    return restored


def runtime(worker, root, receipt):
    return {
        "git_head": files.git(root, "rev-parse", "HEAD").decode().strip(),
        "helper_sha256": worker.digest(worker.HELPER),
        "codex_path": receipt["codex_path"],
        "codex_sha256": worker.digest(receipt["codex_path"]),
        **worker.runtime_bindings(root, worker.child_environment(root)),
        **worker.repository_bindings(root),
    }


def require_runtime(worker, current, receipt):
    require(set(current) == set(worker.RUNTIME_KEYS), "Incomplete runtime binding")
    for key in worker.RUNTIME_KEYS:
        require(current[key] == receipt.get(key), "Original runtime differs: " + key)


def normalize_imports(root, source_pins, receipt, expected_path):
    """Fresh original modules, exact observed effect, then complete original order."""
    require(all(name not in sys.modules for name in MODULES.values()),
            "Original modules already loaded; fresh process required")
    # External script location is not a child helper. Emulate the original CLI's
    # entry directory, then require the separately pinned complete path sequence.
    sys.path[0] = str(root / "scripts/adhoc")
    before_path = list(sys.path)
    require(before_path == expected_path, "Original entry import path differs")
    worker = importlib.import_module(MODULES["launcher"])
    require(Path(worker.__file__).resolve() == root / SOURCES["launcher"],
            "Wrong original launcher origin")
    original_runtime = runtime(worker, root, receipt)
    require_runtime(worker, original_runtime, receipt)
    invocation = importlib.import_module(MODULES["invocation"])

    def verify_modules(names):
        for name in names:
            module = sys.modules.get(MODULES[name])
            require(module is not None
                    and Path(module.__file__).resolve() == root / SOURCES[name],
                    "Wrong original module origin")
            files.read_regular(root / SOURCES[name], source_pins[name]["sha256"])

    verify_modules(("launcher", "invocation", "round"))
    after_path = list(sys.path)
    restored = restore_exact_prepend(before_path, after_path, str(root / "src"))
    sys.path[:] = restored
    require_runtime(worker, runtime(worker, root, receipt), receipt)
    # The unchanged round verifier lazily imports the versioned view adapters.
    # Their original module adds one more src entry. Bind and normalize that
    # exact import separately, before any package/receipt replay or callback.
    importlib.import_module(MODULES["view_original"])
    view_after_path = list(sys.path)
    sys.path[:] = restore_exact_prepend(before_path, view_after_path, str(root / "src"))
    for name in ("view_prior", "view_future"):
        importlib.import_module(MODULES[name])
        require(list(sys.path) == before_path, "Unexpected versioned view import effect")
    verify_modules(MODULES)
    restored_runtime = runtime(worker, root, receipt)
    require_runtime(worker, restored_runtime, receipt)
    require(restored_runtime == original_runtime and list(sys.path) == before_path,
            "Import normalization changed original runtime or precedence")
    return worker, invocation, {
        "before_path": before_path, "after_import_path": after_path,
        "restored_path": restored, "view_after_import_path": view_after_path,
        "view_restored_path": list(sys.path), "runtime": restored_runtime,
    }


def request(args):
    raw = files.read_regular(args.request, args.request_sha256)
    require(len(raw) <= 1024 * 1024, "Caller request too large")
    data = files.document(raw)
    exact(data, ("schema", "owner", "root", "head", "helper_sha256",
                 "transport_sha256", "sources", "production_receipt", "manifest",
                 "instruction_plan", "reviewer_id", "invocation", "action",
                 "expected_entry_sys_path", "attempt"), "caller request")
    require(data["schema"] == SCHEMA, "Unknown caller request")
    require(data["action"] in {"prepare_invocation", "reviewer_plan", "reviewer_run"},
            "Unsupported original action")
    require(data["reviewer_id"] in {"reviewer-a", "reviewer-b"},
            "Only original initial reviewers are supported")
    exact(data["owner"], ("root", "state"), "caller owner")
    exact(data["owner"]["state"], ("head", "index_sha256", "status_sha256"),
          "caller owner state")
    owner = files.directory(Path(data["owner"]["root"]))
    root = files.directory(Path(data["root"]))
    require(root.is_relative_to(owner) and root != owner,
            "Original clone is outside owner")
    require(HELPER.is_relative_to(owner) and not HELPER.is_relative_to(root)
            and TRANSPORT.is_relative_to(owner) and not TRANSPORT.is_relative_to(root),
            "Caller sources must remain outside the frozen clone")
    require(args.request.is_absolute() and args.request.is_relative_to(owner),
            "Request is outside owner")
    files.confined(owner, str(args.request.relative_to(owner)))
    require(Path.cwd().resolve() == root and Path(sys.prefix).resolve() == root / ".venv",
            "Require original clone cwd and interpreter")
    require(type(data["head"]) is str and files.COMMIT.fullmatch(data["head"]),
            "Exact original head required")
    require(files.owner_state(owner, data["owner"]["state"]["head"]) == data["owner"]["state"],
            "Caller owner state differs")
    require(files.git(root, "rev-parse", "HEAD").decode().strip() == data["head"]
            and not files.git(root, "status", "--porcelain", "--untracked-files=no").strip(),
            "Original clone HEAD or tracked state differs")
    files.read_regular(HELPER, data["helper_sha256"])
    files.read_regular(TRANSPORT, data["transport_sha256"])
    exact(data["sources"], SOURCES, "original source set")
    for name, relative in SOURCES.items():
        require(data["sources"][name]["path"] == relative, "Original source path differs")
        original_pin(root, data["sources"][name])
    _, receipt_raw = original_pin(root, data["production_receipt"])
    receipt = files.document(receipt_raw)
    require(receipt.get("git_head") == data["head"], "Receipt head differs")
    for name in ("manifest", "instruction_plan"):
        original_pin(root, data[name])
    exact(data["invocation"], ("path", "sha256"), "invocation binding")
    invocation_path = files.confined(root, data["invocation"]["path"], missing=True)
    if data["action"] == "prepare_invocation":
        require(data["invocation"]["sha256"] is None
                and not os.path.lexists(invocation_path)
                and not os.path.lexists(str(invocation_path) + ".prompt.md"),
                "Invocation outputs occupied; preserve, never retry")
    else:
        original_pin(root, data["invocation"])
    rel = files.relative(data["attempt"])
    require(rel.parts[0] == ".temp" and len(rel.parts) > 1, "Durable caller attempt required")
    attempt = files.confined(owner, str(rel), missing=True)
    files.directory(attempt.parent)
    require(not os.path.lexists(attempt), "Caller attempt occupied; preserve, never retry")
    protected = (root, HELPER.parent.parent.parent, args.request)
    require(all(not attempt.is_relative_to(p) and not p.is_relative_to(attempt)
                for p in protected), "Caller output overlaps protected input")
    require(type(data["expected_entry_sys_path"]) is list
            and all(type(p) is str for p in data["expected_entry_sys_path"]),
            "Exact original entry path sequence required")
    return data, owner, root, receipt, attempt


def check_static(data, owner, root, args):
    files.read_regular(args.request, args.request_sha256)
    files.read_regular(HELPER, data["helper_sha256"])
    files.read_regular(TRANSPORT, data["transport_sha256"])
    for pin in [*data["sources"].values(), data["production_receipt"],
                data["manifest"], data["instruction_plan"]]:
        original_pin(root, pin)
    if data["action"] != "prepare_invocation":
        original_pin(root, data["invocation"])
    require(files.owner_state(owner, data["owner"]["state"]["head"]) == data["owner"]["state"],
            "Caller owner changed")
    require(files.git(root, "rev-parse", "HEAD").decode().strip() == data["head"]
            and not files.git(root, "status", "--porcelain", "--untracked-files=no").strip(),
            "Original head or tracked state changed")


def prepare(args):
    with files.bounded(120):
        data, owner, root, receipt, attempt = request(args)
        worker, invocation, normalized = normalize_imports(
            root, data["sources"], receipt, data["expected_entry_sys_path"])
        plan, _, _ = invocation.checked_plan(
            root, data["manifest"]["path"], data["instruction_plan"]["path"])
        matches = [item for item in plan["sessions"]
                   if item["reviewer_id"] == data["reviewer_id"]]
        require(len(matches) == 1 and matches[0]["workdir"] == str(root),
                "Original planned reviewer differs")
        session = matches[0]
        require(not os.path.lexists(session["session_root"]),
                "Original scientific session already exists")
        replay = worker.verify_receipt(
            root / data["production_receipt"]["path"], normalized["runtime"],
            root, worker.child_environment(root), reviewer_package=data["manifest"]["path"])
        launch_args = None
        if data["action"] != "prepare_invocation":
            contract = files.document(original_pin(root, data["invocation"])[1])
            launch_args = argparse.Namespace(
                workdir=str(root), codex=receipt["codex_path"], role="reviewer",
                prompt=str(root / contract["prompt"]["path"]),
                output_root=session["output_root"], add_dir=[],
                package_manifest=data["manifest"]["path"],
                canary_receipt=root / data["production_receipt"]["path"],
                scientific_invocation=data["invocation"]["path"],
                production_review=None, production_packet=None, production_proofs=None,
                plan=data["action"] == "reviewer_plan",
                run=data["action"] == "reviewer_run",
            )
            worker.scientific_context(root, launch_args, normalized["runtime"])
        check_static(data, owner, root, args)
        require(list(sys.path) == data["expected_entry_sys_path"],
                "Original replay changed import path")
        post_replay_runtime = runtime(worker, root, receipt)
        require_runtime(worker, post_replay_runtime, receipt)
        require(post_replay_runtime == normalized["runtime"],
                "Original replay changed runtime")
        result = {
            "schema": SCHEMA, "scope": "separate_coordinator_caller_not_original_child_helper",
            "request_sha256": args.request_sha256, "request": data,
            "normalization": normalized, "original_session": session,
            "original_receipt_replay": replay,
            "post_replay_runtime": post_replay_runtime,
            "post_replay_path": list(sys.path),
            "scientific_authorization": False,
        }
        return result, (data, owner, root, receipt, attempt, worker, invocation, launch_args)


def execute(args, plan, context):
    data, owner, root, receipt, attempt, worker, invocation, launch_args = context
    require(type(args.plan_sha256) is str and files.SHA.fullmatch(args.plan_sha256)
            and files.digest(encoded(plan)) == args.plan_sha256, "Reviewed caller plan differs")
    with files.bounded(120):
        check_static(data, owner, root, args)
        require_runtime(worker, runtime(worker, root, receipt), receipt)
        require(list(sys.path) == data["expected_entry_sys_path"], "Import order changed before entry")
        attempt.mkdir(mode=0o700, exist_ok=False)
        files.flush_directory(attempt.parent)
        files.publish(attempt / "plan.json", plan)
        started = files.utc()
        files.publish(attempt / "INTENT.json", {
            "schema": SCHEMA, "started_at_utc": started, "plan_sha256": args.plan_sha256,
            "action": data["action"], "status": "before_original_entry",
        })
    try:
        if data["action"] == "prepare_invocation":
            result = invocation.prepare(
                root, data["manifest"]["path"], data["instruction_plan"]["path"],
                data["reviewer_id"], data["production_receipt"]["path"],
                data["invocation"]["path"])
            exit_code = 0
        else:
            result = worker.launch(launch_args)
            exit_code = result
        with files.bounded(120):
            require(exit_code == 0, "Original entry returned nonzero")
            check_static(data, owner, root, args)
            require_runtime(worker, runtime(worker, root, receipt), receipt)
            require(list(sys.path) == data["expected_entry_sys_path"],
                    "Original entry changed import order")
            files.publish(attempt / "COMPLETED.json", {
                "schema": SCHEMA, "started_at_utc": started, "finished_at_utc": files.utc(),
                "plan_sha256": args.plan_sha256, "action": data["action"],
                "status": "original_entry_returned", "exit_code": exit_code,
                "original_result": result, "scope": "caller_completion_not_scientific_approval",
            })
        return result
    except BaseException as error:
        with files.bounded(120):
            files.publish(attempt / "FAILED.json", {
                "schema": SCHEMA, "started_at_utc": started, "finished_at_utc": files.utc(),
                "plan_sha256": args.plan_sha256, "action": data["action"],
                "status": "failed_partial_preserved", "error_type": type(error).__name__,
                "error": str(error), "retry_authorized": False,
            })
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--request-sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--run", action="store_true")
    parser.add_argument("--plan-sha256")
    args = parser.parse_args()
    plan, context = prepare(args)
    if args.plan:
        require(args.plan_sha256 is None, "Plan hash belongs only to actual execution")
        sys.stdout.buffer.write(encoded(plan))
    else:
        result = execute(args, plan, context)
        print(json.dumps({"original_result": result, "caller_attempt": str(context[4])},
                         sort_keys=True))


if __name__ == "__main__":
    main()
