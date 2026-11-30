#!/usr/bin/env python3
"""Existing-native-worker persistence lineage, prospective UTC2026-11-29.

Issues220/228. Inputs: an exact private reviewed config/task/authorization, actual
native log, complete runtime and production spec, explicit owner/CLAW bindings.
Outputs: exclusive private invocation, native snapshots, command records, pending
operation result, then a separate no-replace final receipt after native completion.
No child/client/provider/credential operation, model change or scientific approval.
Run is one-shot; finalization reads retained bytes and never repeats SAVE/CHECK.
Historical v3 remains a distinct contract. Do not use before complete review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import time
from pathlib import Path

import calibration_round_20261116 as rounds
import identify_m5_worker_20261116 as identity
import run_m5_review_worker_20261116 as worker

from edgemech.census import _json, _read_handle
from edgemech.occurrence_review import validate_occurrence_review
from edgemech.pins import check_contracts

SCHEMA = "edgemech-existing-worker-readiness/v1"
CONFIG_SCHEMA = "edgemech-existing-worker-readiness-plan/v1"
OPERATION_SCHEMA = "edgemech-existing-worker-operation/v1"
SCOPE = "same_clone_existing_worker_save_check_only_not_provider_child_or_scientific_approval"
MODE = "existing_native_worker"
MAX_DOCUMENT = 16 * 1024 * 1024
MAX_ARTIFACT = 64 * 1024 * 1024
LEASE_SECONDS = 300
OPERATION_SECONDS = 240
RECEIPT_KEYS = {"schema", "scope", "status", "execution_mode", "runtime", "workdir",
                "config", "operation", "completed_native", "actor", "finished_at",
                "provider_access_measured", "child_launch_measured"}
CONFIG_KEYS = {"schema", "scope", "runtime", "actor", "native_log", "sessions_root",
               "authorization", "task", "production", "output", "owner", "coordination"}
OPERATION_KEYS = {"schema", "scope", "status", "execution_mode", "runtime", "workdir",
                  "config", "authorization", "task", "active_native", "active_actor",
                  "native_source", "production", "commands", "started_at", "finished_at"}
SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


def require(value, message):
    worker.require(value, message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, limit=MAX_DOCUMENT):
    with _read_handle(Path(path)) as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, "Readiness artifact exceeds its bound")
    return raw


def document(raw):
    value = _json(raw)
    require(isinstance(value, dict), "Readiness document must be an object")
    return value


def canonical_directory(path):
    require(isinstance(path, (str, Path)), "Invalid explicit directory")
    value = Path(path)
    require(value.is_absolute() and not str(value).startswith("//")
            and ".." not in value.parts and value.resolve() == value
            and all(not p.is_symlink() and p.is_dir() for p in (value, *value.parents)),
            "Canonical existing nonsymlink directory required")
    return value


def private_path(root, relative, *, exists=True):
    require(isinstance(relative, str) and str(Path(relative)) == relative,
            "Canonical private relative path required")
    path = rounds.safe(root, relative, exists=exists)
    require(Path(relative).parts[0] == ".temp", "Readiness mechanics must stay private")
    return path


def pinned(root, relative):
    return {"path": relative, "sha256": sha(read(rounds.safe(root, relative)))}


def read_pin(root, pin, *, private=False, files=None, limit=MAX_ARTIFACT):
    require(isinstance(pin, dict) and set(pin) == {"path", "sha256"}
            and isinstance(pin["path"], str) and isinstance(pin["sha256"], str)
            and SHA.fullmatch(pin["sha256"]) and str(Path(pin["path"])) == pin["path"],
            "Malformed exact readiness pin")
    path = private_path(root, pin["path"]) if private else rounds.safe(root, pin["path"])
    if files is not None:
        item = files.get(pin["path"], {})
        require(item.get("sha256") == pin["sha256"]
                and (not private or (item.get("role") == "initial_readiness"
                                     and item.get("visibility") != "reviewer")),
                "Original readiness dependency must be privately package-pinned")
    raw = read(path, limit)
    require(sha(raw) == pin["sha256"], "Readiness pin changed")
    return raw


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def exclusive(path, raw):
    worker.ExistingProductionCommands._exclusive_bytes(path, raw)
    require(read(path, max(MAX_DOCUMENT, len(raw))) == raw, "Readiness write readback differs")


def publish(path, value, *, guard=None):
    """Keep complete pending bytes, then link atomically without replacing a marker."""
    pending = path.with_name("." + path.name + ".pending")
    raw = encoded(value)
    if guard is not None:
        guard()
    exclusive(pending, raw)
    worker.ExistingProductionCommands._flush_directory(path.parent)
    if guard is not None:
        guard()
    os.link(pending, path, follow_symlinks=False)
    worker.ExistingProductionCommands._flush_directory(path.parent)
    require(read(path) == raw, "Published readiness marker readback differs")
    if guard is not None:
        guard()
    # Pending bytes and any complete post-link marker are retained even on error.


def lease_guard(manager, deadline):
    """Capture this lease once; owner Git identity is a separate invariant."""
    lease = manager.check_lock("edgemech")
    require(lease and lease.get("locked_by") == manager.my_id
            and isinstance(lease.get("lease_token"), str), "Owner lease not observed")

    def check():
        require(time.monotonic() < deadline, "Existing operation deadline elapsed")
        current = manager.check_lock("edgemech")
        require(current and current.get("lease_token") == lease["lease_token"]
                and current.get("locked_by") == manager.my_id, "Owner lease changed")
        require(time.monotonic() < deadline, "Existing operation deadline elapsed")

    check()
    return check


def git(root, *arguments):
    return subprocess.check_output(["git", "-C", str(root), *arguments],
                                   text=True, timeout=30).strip()


def runtime_shape(expected):
    require(isinstance(expected, dict) and set(expected) == set(worker.RUNTIME_KEYS),
            "All fourteen exact runtime bindings are required")
    require(all(isinstance(value, str) and value.strip() for value in expected.values())
            and COMMIT.fullmatch(expected["git_head"])
            and all(SHA.fullmatch(value) for key, value in expected.items()
                    if key.endswith("_sha256"))
            and all(Path(expected[key]).is_absolute() for key in (
                "codex_path", "python_executable", "python_prefix"))
            and expected["repository_identity"].casefold() == worker.REPOSITORY.casefold(),
            "Malformed complete runtime bindings")


def runtime(root, expected):
    runtime_shape(expected)
    require(worker.HELPER == root / "scripts/adhoc/run_m5_review_worker_20261116.py"
            and Path(__file__).absolute() == root / "scripts/adhoc/existing_worker_readiness_20261129.py",
            "Readiness helpers must execute from the explicit science clone")
    environment = worker.child_environment(root)
    codex = Path(expected["codex_path"])
    require(codex.is_absolute() and codex.is_file() and os.access(codex, os.X_OK),
            "Actual native executable binding required")
    actual = {"git_head": git(root, "rev-parse", "HEAD"),
              "helper_sha256": worker.digest(worker.HELPER),
              "codex_path": str(codex), "codex_sha256": worker.digest(codex),
              **worker.runtime_bindings(root, environment), **worker.repository_bindings(root)}
    require(actual == expected, "Readiness runtime differs from reviewed bindings")
    worker.assert_immutable_execution(root, expected, environment, "Existing worker")
    return environment


def coordination(config):
    """Resolve the actual configured owner and lease; never print environment contents."""
    from plugins import lock_manager, repository_settings

    c = config["coordination"]
    require(isinstance(c, dict) and set(c) == {
        "claw", "lock_sha256", "settings_sha256", "canonical_root", "canonical_head"},
        "Exact coordination source/owner bindings required")
    claw = canonical_directory(c["claw"])
    require(Path(lock_manager.__file__).resolve() == claw / "plugins/lock_manager.py"
            and Path(repository_settings.__file__).resolve() == claw / "plugins/repository_settings.py"
            and worker.digest(lock_manager.__file__) == c["lock_sha256"]
            and worker.digest(repository_settings.__file__) == c["settings_sha256"],
            "Coordination implementation differs from reviewed source")
    env = repository_settings.merged_repository_environment(claw / ".env")
    workspace = canonical_directory(env.get("OPENCLAW_WORKSPACE", ""))
    target = repository_settings.RepositorySettings.from_environment(environ=env).get_target("edgemech")
    require(str(target.path) == c["canonical_root"], "Configured canonical owner changed")
    owner = config["owner"]
    require(isinstance(owner, dict) and set(owner) == {"root", "head"}
            and isinstance(owner["head"], str) and COMMIT.fullmatch(owner["head"]),
            "Exact original owner binding required")
    owner_root = canonical_directory(owner["root"])
    clone = canonical_directory(config["production"]["workdir"])
    require(clone.is_relative_to(owner_root / ".temp"), "Science clone is outside the owned subtree")
    require((clone / git(clone, "rev-parse", "--git-common-dir")).resolve()
            == (owner_root / git(owner_root, "rev-parse", "--git-common-dir")).resolve(),
            "Science clone is not a worktree of the explicit owner")

    def verify():
        require(target.open().head.commit.hexsha == c["canonical_head"],
                "Canonical owner state changed")
        require(git(owner_root, "remote", "get-url", "origin").removesuffix(".git")
                == "https://github.com/CultureBotAI/EdgeMech"
                and git(owner_root, "rev-parse", "HEAD") == owner["head"],
                "Original owner identity or state changed")

    verify()
    locks = {"locks_dir": workspace / "locks", "my_id": f"existing-readiness-{os.getpid()}"}
    lock_manager.check_lock_setup(locks, "edgemech")
    return lambda: lock_manager.LockManager(locks), verify


def config_document(root, path, expected_sha):
    require(isinstance(expected_sha, str) and SHA.fullmatch(expected_sha),
            "Exact reviewed config hash required")
    raw = read(private_path(root, path))
    require(sha(raw) == expected_sha, "Reviewed config bytes changed")
    value = document(raw)
    require(set(value) == CONFIG_KEYS and value["schema"] == CONFIG_SCHEMA
            and value["scope"] == SCOPE, "Unknown or malformed existing readiness plan")
    require(isinstance(value["runtime"], dict)
            and set(value["runtime"]) == set(worker.RUNTIME_KEYS)
            and all(isinstance(v, str) and v for v in value["runtime"].values()),
            "Complete runtime object required")
    runtime_shape(value["runtime"])
    require(isinstance(value["actor"], dict) and set(value["actor"]) == identity.TASK_FIELDS,
            "Exact private actor binding required")
    for name in ("task", "authorization"):
        require(read_pin(root, value[name], private=True), "Empty task or authorization")
    output = private_path(root, value["output"], exists=False)
    require(output != root / ".temp" and output.parent.is_dir()
            and not (root / path).is_relative_to(output),
            "Attempt output must have an existing private parent, outside its config")
    return value


def expected_commands(clone, spec, executable):
    commands = {
        "runtime-contracts": [executable, "-B", "-m", "edgemech", "check-contracts"],
        "production-package": [executable, "-B",
            str(clone / "scripts/adhoc/calibration_round_20261116.py"),
            "--root", str(clone), "verify", "--manifest", spec["package"]["path"]]}
    for name, action in (("production-input", "validate"), ("production-save", "save"),
                         ("production-check", "check")):
        commands[name] = [executable, "-B", "-m", "edgemech.occurrence_review", action,
                         "--root", str(clone), "--review",
                         spec["review"] if action == "check" else spec["inputs"]["review"]["path"],
                         "--packet", spec["inputs"]["packet"]["path"],
                         "--proofs", spec["inputs"]["proofs"]["path"]]
    return commands


def validate_operation(root, operation, config, *, files=None):
    """Pure retained-byte replay; never executes a historical or new command."""
    require(set(operation) == OPERATION_KEYS
            and operation["schema"] == OPERATION_SCHEMA and operation["scope"] == SCOPE
            and operation["status"] == "operation_complete_pending_native_task"
            and operation["execution_mode"] == MODE and operation["runtime"] == config["runtime"],
            "Invalid pending operation/runtime")
    spec, runtime_pin = config["production"], config["runtime"]
    clone = Path(spec["workdir"])
    require(clone.is_absolute() and operation["workdir"] == str(clone),
            "Operation clone binding differs")
    require(operation["authorization"] == config["authorization"]
            and operation["task"] == config["task"], "Task/authorization binding differs")
    for name in ("authorization", "task"):
        read_pin(root, config[name], private=True, files=files)
    invocation = {"schema": OPERATION_SCHEMA, "config": operation["config"],
                  "started_at": operation["started_at"], "status": "attempted"}
    read_pin(root, {"path": str(Path(config["output"]) / "invocation.json"),
                    "sha256": sha(encoded(invocation))}, private=True, files=files)
    active = read_pin(root, operation["active_native"], private=True, files=files,
                      limit=identity.MAX_NATIVE_PREFIX)
    actor = identity.identify_existing_task(active, config["actor"], completed=False)
    require(actor == operation["active_actor"], "Recorded active actor differs")
    source = operation["native_source"]
    require(isinstance(source, dict) and set(source) == {
        "path", "sessions_root", "captured_fd_size", "device", "inode", "uid"}
        and source["path"] == config["native_log"]
        and source["sessions_root"] == config["sessions_root"]
        and all(type(source[k]) is int and source[k] >= 0
                for k in ("captured_fd_size", "device", "inode", "uid"))
        and source["captured_fd_size"] >= len(active), "Native source custody differs")
    start, finish = identity._native_time(operation["started_at"]), identity._native_time(
        operation["finished_at"])
    require(identity._native_time(actor["started_at"]) <= start <= finish
            and max(identity._native_time(v["timestamp"]) for v in actor["records"]) <= start,
            "Operation precedes its active task preflight")
    for item in [spec["package"], *spec["inputs"].values(), *spec["source_inputs"]]:
        read_pin(root, item, files=files)
    current = worker.production_spec(root, *(spec["inputs"][name]["path"]
                                             for name in ("review", "packet", "proofs")),
                                     spec["package"]["path"])
    require(current == {**spec, "workdir": str(root)},
            "Retained operation input/package/execution inventory differs")
    production = operation["production"]
    require(isinstance(production, dict) and set(production) == {"spec", "outputs", "validators"}
            and production["spec"] == spec, "Production result differs from plan")
    for item in production["outputs"].values():
        read_pin(root, item, private=False, files=files)
    require(worker.inspect_production_pair(root, spec) == production["outputs"],
            "Canonical pair differs from retained authored review")
    authored = worker.load_document(read_pin(root, spec["inputs"]["review"], files=files))
    checked = validate_occurrence_review(root, authored, spec["inputs"]["packet"]["path"],
                                        spec["inputs"]["proofs"]["path"])
    expected_results = {
        "runtime-contracts": check_contracts(),
        "production-package": rounds.verify(root, spec["package"]["path"]),
        "production-input": checked, "production-check": checked,
        "production-save": {**checked, "review": spec["review"],
                            "review_sha256": production["outputs"]["review"]["sha256"]}}
    order = ("runtime-contracts",) + worker.ExistingProductionCommands.ORDER
    commands = expected_commands(clone, spec, runtime_pin["python_executable"])
    records = operation["commands"]
    require(isinstance(records, list) and len(records) == len(order),
            "Missing complete command sequence")
    previous = start
    for index, (name, record) in enumerate(zip(order, records, strict=True), 1):
        base = str(Path(config["output"]) / "commands" / f"command-{index:02d}")
        request_keys = {"schema", "index", "name", "command", "cwd", "started_at", "timeout_seconds"}
        require(isinstance(record, dict) and set(record) == request_keys | {
            "finished_at", "exit_code", "error", "stdout_sha256", "stderr_sha256"}
            and record["schema"] == "edgemech-existing-production-command/v1"
            and type(record["index"]) is int and record["index"] == index
            and record["name"] == name and record["command"] == commands[name]
            and record["cwd"] == str(clone) and type(record["exit_code"]) is int
            and record["exit_code"] == 0 and record["error"] is None,
            "Command identity, order or measured exit differs")
        timeout = record["timeout_seconds"]
        require(type(timeout) in (int, float) and math.isfinite(timeout) and 0 < timeout <= 300,
                "Invalid recorded command deadline")
        request = {key: record[key] for key in request_keys}
        for filename, expected in (("invocation.json", request), ("result.json", record)):
            pin = {"path": base + "/" + filename, "sha256": sha(encoded(expected))}
            require(document(read_pin(root, pin, private=True, files=files)) == expected,
                    "Command request/result bytes differ")
        began, ended = identity._native_time(record["started_at"]), identity._native_time(
            record["finished_at"])
        require(previous <= began <= ended <= finish, "Command chronology differs")
        previous = ended
        for stream in ("stdout", "stderr"):
            raw = read_pin(root, {"path": base + "/" + stream,
                                 "sha256": record[stream + "_sha256"]}, private=True, files=files)
            if stream == "stdout":
                require(document(raw) == expected_results[name],
                        "Recorded command output differs from independent retained replay")
    require(production["validators"] == records[3:], "Production validator records differ")
    return {"spec": spec, "outputs": production["outputs"], "actor": actor,
            "active": active, "operation_finished_at": finish}


def run(root, config_path, expected_sha, *, plan=False):
    root = canonical_directory(root)
    config = config_document(root, config_path, expected_sha)
    environment = runtime(root, config["runtime"])
    manager_factory, owner = coordination(config)
    worker.production_current(root, config["production"])
    target = (root / config["production"]["review"]).parent
    output = private_path(root, config["output"], exists=False)
    require(not output.exists() and not output.is_symlink()
            and not target.exists() and not target.is_symlink(), "Attempt or canonical target exists")
    if plan:
        # Active provenance is inspected but never retained or converted to readiness.
        identity.capture_existing_task(config["native_log"], config["sessions_root"],
                                       config["actor"], completed=False)
        return {"mode": "plan_only", "config_sha256": expected_sha, "mutation": False}
    manager = manager_factory()
    with manager.lock("edgemech", "existing-worker-persistence", timeout=LEASE_SECONDS):
        deadline = time.monotonic() + OPERATION_SECONDS
        lease_check = lease_guard(manager, deadline)
        owner()
        require(config_document(root, config_path, expected_sha) == config,
                "Config changed before owner lease")
        require(runtime(root, config["runtime"]) == environment, "Runtime changed before lease")
        def guard():
            lease_check()
            owner()
            require(config_document(root, config_path, expected_sha) == config,
                    "Operation config changed")
            runtime(root, config["runtime"])
            worker.production_current(root, config["production"])
            lease_check()

        guard()
        raw, actor, source = identity.capture_existing_task(
            config["native_log"], config["sessions_root"], config["actor"], completed=False)
        began = worker.now()
        output.mkdir(mode=0o700, exist_ok=False)
        worker.ExistingProductionCommands._flush_directory(output.parent)
        try:
            exclusive(output / "active-native.jsonl", raw)
            exclusive(output / "config.json", read(private_path(root, config_path)))
            config_pin = pinned(root, str((output / "config.json").relative_to(root)))
            invocation = {"schema": OPERATION_SCHEMA, "config": config_pin,
                          "started_at": began, "status": "attempted"}
            exclusive(output / "invocation.json", encoded(invocation))
            commands = worker.ExistingProductionCommands(
                root, config["production"], environment, output / "commands",
                runtime_check=True, deadline=deadline, guard=guard)
            commands("runtime-contracts", commands.commands["runtime-contracts"], root, environment)
            production = worker.save_production(
                root, config["production"], environment, output / "commands", validator=commands)
            guard()
            result = {"schema": OPERATION_SCHEMA, "scope": SCOPE,
                      "status": "operation_complete_pending_native_task", "execution_mode": MODE,
                      "runtime": config["runtime"], "workdir": str(root), "config": config_pin,
                      "authorization": config["authorization"], "task": config["task"],
                      "active_native": {"path": str((output / "active-native.jsonl").relative_to(root)),
                                        "sha256": sha(raw)},
                      "active_actor": actor, "native_source": source, "production": production,
                      "commands": commands.records, "started_at": began, "finished_at": worker.now()}
            validate_operation(root, result, config)
            guard()
            publish(output / "operation-result.json", result, guard=lease_check)
            response = {"status": result["status"], "operation": pinned(
                root, str((output / "operation-result.json").relative_to(root))), "readiness": False}
            lease_check()
            return response
        except BaseException as error:
            exclusive(output / "failure.json", encoded({
                "schema": OPERATION_SCHEMA, "status": "failed_preserve_partial",
                "error_type": type(error).__name__, "finished_at": worker.now()}))
            raise


def verify(root, receipt_path, *, bindings=None, manifest_path=None, files=None, before=None):
    """One implementation for current and later retained-original consumers."""
    root = canonical_directory(root)
    receipt = document(read(private_path(root, receipt_path)))
    require(set(receipt) == RECEIPT_KEYS and receipt["schema"] == SCHEMA
            and receipt["scope"] == SCOPE and receipt["status"] == "passed"
            and receipt["execution_mode"] == MODE
            and receipt["provider_access_measured"] is False
            and receipt["child_launch_measured"] is False,
            "Unknown or malformed existing-worker readiness receipt")
    if files is not None:
        read_pin(root, pinned(root, receipt_path), private=True, files=files)
    config = document(read_pin(root, receipt["config"], private=True, files=files))
    require(set(config) == CONFIG_KEYS and config["schema"] == CONFIG_SCHEMA
            and config["scope"] == SCOPE and receipt["runtime"] == config["runtime"]
            and receipt["workdir"] == config["production"]["workdir"]
            and set(receipt["runtime"]) == set(worker.RUNTIME_KEYS),
            "Receipt config/runtime binding differs")
    runtime_shape(receipt["runtime"])
    require(Path(receipt_path) == Path(config["output"]) / "readiness-receipt.json"
            and receipt["config"]["path"] == str(Path(config["output"]) / "config.json")
            and receipt["operation"]["path"] == str(Path(config["output"]) / "operation-result.json")
            and receipt["completed_native"]["path"] == str(Path(config["output"]) / "completed-native.jsonl"),
            "Receipt mechanics belong to another attempt")
    failure = private_path(root, str(Path(config["output"]) / "failure.json"), exists=False)
    require(not failure.exists() and not failure.is_symlink(), "Failed attempt cannot pass readiness")
    if bindings is not None:
        require(receipt["runtime"] == bindings and receipt["workdir"] == str(root),
                "Current readiness belongs to another runtime or clone")
    if manifest_path is not None:
        require(config["production"]["package"] == pinned(root, manifest_path),
                "Current package differs from readiness")
    operation = document(read_pin(root, receipt["operation"], private=True, files=files))
    require(operation["config"] == receipt["config"], "Operation config pin differs")
    replay = validate_operation(root, operation, config, files=files)
    completed = read_pin(root, receipt["completed_native"], private=True, files=files,
                         limit=identity.MAX_NATIVE_PREFIX)
    require(completed.startswith(replay["active"]), "Completed native prefix changed earlier bytes")
    actor = identity.identify_existing_task(completed, config["actor"], completed=True)
    require(actor == receipt["actor"], "Completed native actor differs")
    ended = identity._native_time(actor["completed_at"])
    finalized = identity._native_time(receipt["finished_at"])
    require(replay["operation_finished_at"] <= ended <= finalized,
            "Native completion/finalization chronology differs")
    if before is not None:
        require(finalized <= identity._native_time(before),
                "Readiness must complete before scientific invocation")
    return {"path": str(root / receipt_path), "sha256": sha(read(root / receipt_path)),
            "scope": SCOPE, "execution_mode": MODE,
            "unmeasured_capabilities": ["child_launch", "provider_access"],
            "current_replay": {"actor": actor, "completed_native": receipt["completed_native"]},
            "production_replay": {"spec": replay["spec"], "outputs": replay["outputs"]}}


def finalize(root, config_path, expected_sha):
    root = canonical_directory(root)
    config = config_document(root, config_path, expected_sha)
    environment = runtime(root, config["runtime"])
    manager_factory, owner = coordination(config)
    output = canonical_directory(private_path(root, config["output"], exists=False))
    require(not (output / "failure.json").exists() and not (output / "failure.json").is_symlink(),
            "Failed operation cannot be finalized")
    manager = manager_factory()
    with manager.lock("edgemech", "finalize-existing-worker-readiness", timeout=LEASE_SECONDS):
        deadline = time.monotonic() + OPERATION_SECONDS
        lease_check = lease_guard(manager, deadline)

        def guard():
            lease_check()
            owner()
            require(runtime(root, config["runtime"]) == environment
                    and config_document(root, config_path, expected_sha) == config,
                    "Runtime or config changed before finalization")
            lease_check()

        guard()
        destination = output / "readiness-receipt.json"
        require(not destination.exists() and not destination.is_symlink(),
                "Final receipt already exists; preserve and inspect")
        operation_path = str((output / "operation-result.json").relative_to(root))
        operation = document(read(root / operation_path))
        require(document(read_pin(root, operation["config"], private=True)) == config,
                "Executed operation used another config")
        replay = validate_operation(root, operation, config)
        raw, actor, source = identity.capture_existing_task(
            config["native_log"], config["sessions_root"], config["actor"], completed=True)
        require(raw.startswith(replay["active"]) and all(source[key] == operation["native_source"][key]
                for key in ("path", "sessions_root", "device", "inode", "uid")),
                "Completed native source identity/prefix changed")
        require(replay["operation_finished_at"] <= identity._native_time(actor["completed_at"]),
                "Native task ended before its recorded operation")
        guard()
        exclusive(output / "completed-native.jsonl", raw)
        receipt = {"schema": SCHEMA, "scope": SCOPE, "status": "passed",
                   "execution_mode": MODE, "runtime": config["runtime"], "workdir": str(root),
                   "config": operation["config"], "operation": pinned(root, operation_path),
                   "completed_native": {"path": str((output / "completed-native.jsonl").relative_to(root)),
                                        "sha256": sha(raw)},
                   "actor": actor, "finished_at": worker.now(),
                   "provider_access_measured": False, "child_launch_measured": False}
        guard()
        worker.assert_immutable_execution(root, config["runtime"], environment, "Finalization")
        publish(destination, receipt, guard=lease_check)
        result = verify(root, str(destination.relative_to(root)), bindings=config["runtime"],
                        manifest_path=config["production"]["package"]["path"])
        lease_check()
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "run", "finalize"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--expected-config-sha256", required=True)
    args = parser.parse_args(argv)
    os.umask(0o077)
    if args.action == "finalize":
        result = finalize(args.root, args.config, args.expected_config_sha256)
    else:
        result = run(args.root, args.config, args.expected_config_sha256, plan=args.action == "plan")
    print(json.dumps(result, sort_keys=True))
    return 0
