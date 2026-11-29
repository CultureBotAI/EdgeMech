"""Synthetic existing-worker readiness operation/finalization; issues220/228."""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_existing_worker_task_identity import encode, entries, expected
from test_m5_review_worker import production_worker as production_worker
from test_m5_review_worker import worker as worker
from test_occurrence_review import case as case

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import existing_worker_readiness_20261129 as existing  # noqa: E402
from plugins.lock_manager import LockManager  # noqa: E402


@pytest.fixture
def operation(production_worker, monkeypatch):
    module, args, controls = production_worker
    root = args.workdir
    monkeypatch.setattr(existing, "worker", module)
    monkeypatch.setattr(module.subprocess, "TimeoutExpired", subprocess.TimeoutExpired, raising=False)
    environment = module.child_environment(root)
    runtime = {"git_head": existing.git(root, "rev-parse", "HEAD"),
               "helper_sha256": module.digest(module.HELPER), "codex_path": str(args.codex),
               "codex_sha256": module.digest(args.codex), **module.runtime_bindings(root, environment),
               **module.repository_bindings(root)}
    original_runtime = copy.deepcopy(runtime)
    state = {"owner_calls": 0, "owner_fail_at": None, "factory_calls": 0, "runtime_change": False}
    locks = {"locks_dir": root / ".temp/locks", "my_id": "fixture-existing-worker"}

    def owner():
        state["owner_calls"] += 1
        if state["owner_fail_at"] is not None and state["owner_calls"] >= state["owner_fail_at"]:
            raise ValueError("fixture owner changed")

    def factory():
        state["factory_calls"] += 1
        return LockManager(locks)

    def measured(location, value):
        existing.require(location == root and value == original_runtime and not state["runtime_change"],
                         "fixture runtime changed")
        return environment

    # External runtime/coordination are isolated; canonical SAVE/CHECK below are real
    # native fixture operations. Full real-package/owner source review remains separate.
    monkeypatch.setattr(existing, "runtime", measured)
    monkeypatch.setattr(existing, "coordination", lambda config: (factory, owner))
    monkeypatch.setattr(existing.rounds, "verify",
                        lambda location, path: {"manifest_sha256": module.digest(location / path)})
    run = module.subprocess.run

    def execute(command, **kwargs):
        if command[-2:] == ["edgemech", "check-contracts"]:
            return subprocess.run(command, **kwargs)
        return run(command, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", execute)
    native_root = root / ".temp/native"
    native_root.mkdir()
    actor = expected()
    native = native_root / ("rollout-fixture-" + actor["session_id"] + ".jsonl")
    native.write_bytes(encode(entries()[:-1]))
    for name in ("task.md", "authorization.md"):
        (root / ".temp" / name).write_text("Synthetic reviewed fixture input; not campaign authority.\n")
    spec = module.production_spec(root, args.production_review, args.production_packet,
                                  args.production_proofs, args.package_manifest)
    config = {"schema": existing.CONFIG_SCHEMA, "scope": existing.SCOPE, "runtime": runtime,
              "actor": actor, "native_log": str(native), "sessions_root": str(native_root),
              "authorization": existing.pinned(root, ".temp/authorization.md"),
              "task": existing.pinned(root, ".temp/task.md"), "production": spec,
              "output": ".temp/existing-complete",
              "owner": {"root": str(root), "head": runtime["git_head"]},
              "coordination": {"fixture": "external owner resolver isolated"}}
    config_path = ".temp/existing-config.json"
    (root / config_path).write_bytes(existing.encoded(config))
    return existing, module, args, controls, state, locks, config, config_path, native


def invoke(value, action="run"):
    e, _, args, _, _, _, _, path, _ = value
    digest = e.sha((args.workdir / path).read_bytes())
    return e.run(args.workdir, path, digest, plan=action == "plan")


def terminal(value):
    e, module, _, _, _, _, _, _, native = value
    event = entries()[-1]
    event["timestamp"] = module.now()
    with native.open("ab") as stream:
        stream.write(encode([event]))


def finish(value):
    e, _, args, _, _, _, _, path, _ = value
    return e.finalize(args.workdir, path, e.sha((args.workdir / path).read_bytes()))


def test_read_only_plan_does_not_allocate_lock_output_or_run_command(operation):
    e, _, args, controls, state, _, config, _, _ = operation
    before = {str(p): p.read_bytes() for p in args.workdir.rglob("*") if p.is_file()}
    result = invoke(operation, "plan")
    assert result["mutation"] is False and result["mode"] == "plan_only"
    assert state["factory_calls"] == 0 and controls["production_commands"] == []
    assert not (args.workdir / config["output"]).exists()
    assert before == {str(p): p.read_bytes() for p in args.workdir.rglob("*") if p.is_file()}


def test_real_synthetic_one_save_then_later_readonly_terminal_finalization(operation, monkeypatch):
    e, module, args, controls, _, locks, config, _, _ = operation
    result = invoke(operation)
    output = args.workdir / config["output"]
    assert result["readiness"] is False and not (output / "readiness-receipt.json").exists()
    assert len(json.loads((output / "operation-result.json").read_text())["commands"]) == 6
    assert sum("save" in c for c in controls["production_commands"]) == 1
    assert sum("check" in c for c in controls["production_commands"]) == 1
    assert LockManager(locks).check_lock("edgemech") is None
    with pytest.raises(ValueError):
        finish(operation)  # No terminal native task yet.
    assert not (output / "readiness-receipt.json").exists()
    terminal(operation)
    commands = list(controls["production_commands"])

    def forbidden(*args, **kwargs):
        raise AssertionError("Finalization/replay must not execute a new SAVE/CHECK/bootstrap")

    monkeypatch.setattr(module.subprocess, "run", forbidden)
    replay = finish(operation)
    assert replay["scope"] == e.SCOPE and replay["unmeasured_capabilities"] == [
        "child_launch", "provider_access"]
    receipt = json.loads((output / "readiness-receipt.json").read_text())
    assert receipt["runtime"] == config["runtime"]
    assert receipt["actor"]["session_id"] == config["actor"]["session_id"]
    assert "exit_code" not in receipt["actor"]
    assert receipt["provider_access_measured"] is receipt["child_launch_measured"] is False
    assert controls["production_commands"] == commands
    assert LockManager(locks).check_lock("edgemech") is None
    pair = module.inspect_production_pair(args.workdir, config["production"])
    with pytest.raises(ValueError, match="already exists"):
        finish(operation)
    with pytest.raises(ValueError, match="target exists"):
        invoke(operation)
    assert module.inspect_production_pair(args.workdir, config["production"]) == pair


def test_lock_refusal_prevents_persistence_and_does_not_release_other_owner(operation):
    _, _, args, controls, _, locks, config, _, _ = operation
    other = LockManager({**locks, "my_id": "other-owner"})
    with other.lock("edgemech", "fixture", timeout=60):
        with pytest.raises(RuntimeError, match="acquire lock"):
            invoke(operation)
        assert other.check_lock("edgemech")["locked_by"] == "other-owner"
    assert not (args.workdir / config["output"]).exists()
    assert controls["production_commands"] == []


def test_owner_change_inside_lease_prevents_mutation_and_releases_context(operation):
    _, _, args, controls, state, locks, config, _, _ = operation
    state["owner_fail_at"] = 1
    with pytest.raises(ValueError, match="owner changed"):
        invoke(operation)
    assert not (args.workdir / config["output"]).exists()
    assert controls["production_commands"] == []
    assert LockManager(locks).check_lock("edgemech") is None


def test_copy_failure_releases_context_and_preserves_attempt(operation, monkeypatch):
    e, _, args, controls, _, locks, config, _, _ = operation
    original = e.exclusive

    def fail(path, raw):
        if path.name == "active-native.jsonl":
            raise OSError("injected copy failure")
        return original(path, raw)

    monkeypatch.setattr(e, "exclusive", fail)
    with pytest.raises(OSError, match="copy failure"):
        invoke(operation)
    output = args.workdir / config["output"]
    assert json.loads((output / "failure.json").read_text())["status"] == "failed_preserve_partial"
    assert controls["production_commands"] == []
    assert LockManager(locks).check_lock("edgemech") is None
    with pytest.raises(ValueError, match="target exists"):
        invoke(operation)


def test_post_save_check_failure_never_passes_and_preserves_pair(operation, monkeypatch):
    e, module, args, controls, _, locks, config, _, _ = operation
    run = module.subprocess.run

    def fail(command, **kwargs):
        if "edgemech.occurrence_review" in command and "check" in command:
            return subprocess.CompletedProcess(command, 9, b"{}", b"fixture failure")
        return run(command, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", fail)
    with pytest.raises(ValueError, match="Recorded production command failed"):
        invoke(operation)
    pair = module.inspect_production_pair(args.workdir, config["production"])
    output = args.workdir / config["output"]
    assert (output / "failure.json").is_file() and not (output / "operation-result.json").exists()
    assert not (output / "readiness-receipt.json").exists()
    terminal(operation)
    with pytest.raises(ValueError, match="Failed operation"):
        finish(operation)
    assert sum("save" in c for c in controls["production_commands"]) == 1
    assert module.inspect_production_pair(args.workdir, config["production"]) == pair
    assert LockManager(locks).check_lock("edgemech") is None


def test_complete_prefix_must_extend_active_bytes_even_with_valid_terminal(operation):
    e, _, args, _, _, locks, config, _, native = operation
    invoke(operation)
    terminal(operation)
    native.write_bytes(native.read_bytes().replace(b"DO_NOT_EMIT", b"CHANGED_TEXT"))
    with pytest.raises(ValueError, match="identity/prefix changed"):
        finish(operation)
    assert not (args.workdir / config["output"] / "readiness-receipt.json").exists()
    assert LockManager(locks).check_lock("edgemech") is None


def test_post_link_failure_keeps_complete_marker_and_cannot_retry(operation, monkeypatch):
    e, module, args, _, _, locks, config, _, _ = operation
    invoke(operation)
    terminal(operation)
    output = args.workdir / config["output"]
    flush = module.ExistingProductionCommands._flush_directory

    def fail(path):
        if path == output and (output / "readiness-receipt.json").exists():
            raise OSError("injected post-link flush")
        return flush(path)

    monkeypatch.setattr(module.ExistingProductionCommands, "_flush_directory", staticmethod(fail))
    with pytest.raises(OSError, match="post-link"):
        finish(operation)
    before = (output / "readiness-receipt.json").read_bytes()
    assert json.loads(before)["status"] == "passed"  # Bytes are complete; publication failed.
    with pytest.raises(ValueError, match="already exists"):
        finish(operation)
    assert (output / "readiness-receipt.json").read_bytes() == before
    assert LockManager(locks).check_lock("edgemech") is None


def test_retained_replay_uses_pinned_private_copies_not_original_native_log(operation, tmp_path):
    e, module, args, controls, _, _, config, _, native = operation
    invoke(operation)
    terminal(operation)
    finish(operation)
    original_calls = list(controls["production_commands"])
    retained = tmp_path.parent / (tmp_path.name + "-retained")
    shutil.copytree(args.workdir, retained)
    native.unlink()  # Later replay cannot require or execute the old live log.
    files = {str(p.relative_to(retained)): {
        "path": str(p.relative_to(retained)), "sha256": e.sha(p.read_bytes()),
        "role": "initial_readiness", "visibility": "hidden"}
        for p in retained.rglob("*") if p.is_file() and ".git" not in p.parts}
    path = config["output"] + "/readiness-receipt.json"
    result = e.verify(retained, path, files=files, before=module.now())
    assert result["production_replay"]["spec"]["workdir"] == str(args.workdir)
    assert controls["production_commands"] == original_calls
    private = config["output"] + "/completed-native.jsonl"
    files[private]["visibility"] = "reviewer"
    with pytest.raises(ValueError, match="privately package-pinned"):
        e.verify(retained, path, files=files)
