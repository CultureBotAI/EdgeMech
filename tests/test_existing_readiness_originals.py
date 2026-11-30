"""Full two-original #209 replay with explicitly synthetic native lineage.

The inherited fixture performs real offline authored seals and canonical saves.
This file constructs synthetic recorded command/native observations; it never
executes historical commands or claims a live worker, provider or readiness pass.
"""
from __future__ import annotations

import copy
import importlib
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_existing_worker_task_identity import encode, entries, expected
from test_m5_adjudication_invocation import adjudication as legacy_fixture
from test_m5_adjudication_invocation import check, invocation, repin, worker
from test_round03_initial_seal import authored_round as authored_round

existing = importlib.import_module("existing_worker_readiness_20261129")

@pytest.fixture
def retained_existing(authored_round, monkeypatch):
    root, _, put_initial = authored_round
    rounds = invocation.rounds
    config = rounds.read(root, "package-2.json")
    for name in ("existing_worker_readiness_20261129.py", "identify_m5_worker_20261116.py"):
        path = "scripts/adhoc/" + name
        shutil.copyfile(Path(__file__).parents[1] / path, root / path)
        config["files"].append({"path": path, "role": "proof_adapter"})
    put_initial("package-2.json", config)
    value = legacy_fixture.__wrapped__(authored_round, monkeypatch)
    root, plan, manifest, put = value
    rounds = invocation.rounds
    monkeypatch.setattr(existing, "rounds", rounds)
    pinned = {p["path"]: p for p in manifest["files"]}

    def remember(path, value=None, *, raw=None):
        target = root / path
        if value is not None:
            put(path, value)
        elif raw is not None:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                target.chmod(0o600)
            target.write_bytes(raw)
        pin = invocation.pin(root, path)
        if path not in pinned:
            item = {**pin, "role": "initial_readiness"}
            manifest["files"].append(item)
            pinned[path] = item
        else:
            pinned[path]["sha256"] = pin["sha256"]
        return pin

    for entry in plan["adjudication"]["reviewers"]:
        original = rounds.read(root, entry["invocation"]["path"])
        metadata = rounds.read(root, entry["metadata"]["path"])
        oldpin = original["production_receipt"]
        old = rounds.read(root, oldpin["path"])
        state_path = str(Path(oldpin["path"]).parent / "metadata.json")
        state = rounds.read(root, state_path)
        production = copy.deepcopy(old["production"])
        runtime, spec = original["runtime"], production["spec"]
        clone, start, finish = Path(spec["workdir"]), state["started_at"], state["finished_at"]
        output = f".temp/{original['session']['reviewer_id']}/existing-readiness"
        actor = expected()
        native_events = entries()
        for index, event in enumerate(native_events[:-1]):
            event["timestamp"] = (datetime.fromisoformat(start) - timedelta(seconds=10-index)).isoformat()
        native_events[-1]["timestamp"] = finish
        active, completed = encode(native_events[:-1]), encode(native_events)
        task = remember(output + "/task.md", raw=b"Synthetic existing-worker fixture task.\n")
        authorization = remember(output + "/authorization.md", raw=b"Synthetic fixture authority only.\n")
        c = {"schema": existing.CONFIG_SCHEMA, "scope": existing.SCOPE, "runtime": runtime,
             "actor": actor, "native_log": "/fixture/native/retained.jsonl",
             "sessions_root": "/fixture/native", "task": task, "authorization": authorization,
             "production": spec, "output": output,
             "owner": {"root": str(clone.parent), "head": runtime["git_head"]},
             "coordination": {"fixture": "retained only; never resolve or execute"}}
        config_pin = remember(output + "/config.json", c)
        remember(output + "/invocation.json", raw=existing.encoded({
            "schema": existing.OPERATION_SCHEMA, "config": config_pin,
            "started_at": start, "status": "attempted"}))
        active_pin = remember(output + "/active-native.jsonl", raw=active)
        complete_pin = remember(output + "/completed-native.jsonl", raw=completed)
        commands = existing.expected_commands(clone, spec, runtime["python_executable"])
        oldout = Path(oldpin["path"]).parent
        checked = rounds.read(root, str(oldout / "validator-production-check.stdout"))
        results = {"runtime-contracts": existing.check_contracts(),
                   "production-package": rounds.verify(root, spec["package"]["path"]),
                   "production-input": checked, "production-check": checked,
                   "production-save": rounds.read(root, str(oldout / "validator-production-save.stdout"))}
        records = []
        for index, name in enumerate(("runtime-contracts",) + worker.ExistingProductionCommands.ORDER, 1):
            base = output + f"/commands/command-{index:02d}"
            request = {"schema": "edgemech-existing-production-command/v1", "index": index,
                       "name": name, "command": commands[name], "cwd": str(clone),
                       "started_at": start, "timeout_seconds": 10}
            remember(base + "/invocation.json", raw=existing.encoded(request))
            stdout = remember(base + "/stdout", raw=existing.encoded(results[name]))
            stderr = remember(base + "/stderr", raw=b"")
            record = {**request, "finished_at": start, "exit_code": 0, "error": None,
                      "stdout_sha256": stdout["sha256"], "stderr_sha256": stderr["sha256"]}
            remember(base + "/result.json", raw=existing.encoded(record))
            records.append(record)
        production["validators"] = records[3:]
        operation = {"schema": existing.OPERATION_SCHEMA, "scope": existing.SCOPE,
                     "status": "operation_complete_pending_native_task", "execution_mode": existing.MODE,
                     "runtime": runtime, "workdir": str(clone), "config": config_pin,
                     "authorization": authorization, "task": task, "active_native": active_pin,
                     "active_actor": existing.identity.identify_existing_task(active, actor, completed=False),
                     "native_source": {"path": c["native_log"], "sessions_root": c["sessions_root"],
                         "captured_fd_size": len(active), "device": 1, "inode": 1, "uid": 0},
                     "production": production, "commands": records, "started_at": start, "finished_at": start}
        operation_pin = remember(output + "/operation-result.json", operation)
        receipt = {"schema": existing.SCHEMA, "scope": existing.SCOPE, "status": "passed",
                   "execution_mode": existing.MODE, "runtime": runtime, "workdir": str(clone),
                   "config": config_pin, "operation": operation_pin, "completed_native": complete_pin,
                   "actor": existing.identity.identify_existing_task(completed, actor, completed=True),
                   "finished_at": finish, "provider_access_measured": False, "child_launch_measured": False}
        production_pin = remember(output + "/readiness-receipt.json", receipt)
        # Preserve the second, distinct v3 operational scope in this synthetic
        # successor fixture. Neither old production scope nor v1 is relabeled live.
        state["production"], state["production_plan"] = None, None
        statepin = remember(state_path, state)
        old.update(scope=worker.SCOPE, production=None, metadata_sha256=statepin["sha256"])
        operational_pin = remember(oldpin["path"], old)
        operational_replay = {**metadata["canary"], "sha256": operational_pin["sha256"],
                              "production_replay": None}
        replay = existing.verify(root, production_pin["path"], files=pinned, before=metadata["started_at"])
        replay["path"] = str(clone / production_pin["path"])
        original.update(schema=invocation.EXISTING_SCHEMA, production_receipt=production_pin,
                        readiness_contract={"production_schema": existing.SCHEMA,
                            "execution_mode": existing.MODE, "operational_receipt": operational_pin})
        entry["invocation"] = remember(entry["invocation"]["path"], original)
        metadata.update(canary=replay, ending_replay=replay, operational_canary=operational_replay,
                        ending_operational_replay=operational_replay)
        metadata["scientific_invocation"]["sha256"] = entry["invocation"]["sha256"]
        entry["metadata"] = remember(entry["metadata"]["path"], metadata)
    repin(value)
    return value, remember


def test_two_original_v2_sessions_replay_without_old_commands_and_keep_seals(retained_existing, monkeypatch):
    value, _ = retained_existing
    root, plan, _, _ = value
    before = {e[k]["path"]: invocation.pin(root, e[k]["path"])["sha256"]
              for e in plan["adjudication"]["reviewers"] for k in ("matrix", "receipt", "seal")}
    monkeypatch.setattr(worker, "production_validator", lambda *a, **kw: pytest.fail("Old command executed"))
    monkeypatch.setattr(existing, "runtime", lambda *a, **kw: pytest.fail("Old runtime reused"))
    monkeypatch.setattr(existing, "coordination", lambda *a, **kw: pytest.fail("Old owner lease reused"))
    checked, manifest, bindings = check(value)
    assert len(checked["adjudication"]["reviewers"]) == 2 and len(manifest["cases"]) == 10
    prompt = invocation.generated_prompt(checked, manifest, checked["sessions"][0], bindings,
                                         invocation.instruction_templates(root, checked))
    assert b"original twenty initial pairs" in prompt and b"All ten" in prompt
    assert str(root).encode() in prompt  # Required execution binding, even with a matching basename.

    def private_paths_absent(raw):
        assert b"retained.jsonl" not in raw
        for item in manifest["files"]:
            if item["role"] == "initial_readiness":
                assert item["path"].encode() not in raw

    private_paths_absent(prompt)
    injected = b".temp/reviewer-a/existing-readiness/readiness-receipt.json"
    with pytest.raises(AssertionError):
        private_paths_absent(prompt + b"\n" + injected)
    assert before == {p: invocation.pin(root, p)["sha256"] for p in before}


@pytest.mark.parametrize("damage,error", [
    ("missing_native", "privately package-pinned"),
    ("visible_native", "privately package-pinned"),
    ("missing_operational_replay", "separate operational receipt"),
    ("changed_operational_exit", "operational validator command or exit"),
    ("wrong_existing_runtime", "runtime or clone differs"),
    ("unknown_original_schema", "Unknown scientific invocation schema"),
    ("reuse_science_identity", "Original reviewer identity was swapped or changed"),
])
def test_retained_v2_still_requires_both_scopes_and_two_scientific_sessions(retained_existing, damage, error):
    value, remember = retained_existing
    root, plan, manifest, _ = value
    a, b = plan["adjudication"]["reviewers"]
    original = invocation.rounds.read(root, a["invocation"]["path"])
    metadata = invocation.rounds.read(root, a["metadata"]["path"])
    receipt = invocation.rounds.read(root, original["production_receipt"]["path"])
    if damage in {"missing_native", "visible_native"}:
        path = receipt["completed_native"]["path"]
        if damage == "missing_native":
            manifest["files"] = [f for f in manifest["files"] if f["path"] != path]
        else:
            next(f for f in manifest["files"] if f["path"] == path)["visibility"] = "reviewer"
            plan["read_paths"].append(path)
    elif damage == "missing_operational_replay":
        metadata.pop("ending_operational_replay")
    elif damage == "changed_operational_exit":
        pin = original["readiness_contract"]["operational_receipt"]
        doc = invocation.rounds.read(root, pin["path"])
        doc["independent_replay"]["validators"][0]["exit_code"] = 1
        state_path = str(Path(pin["path"]).parent / "metadata.json")
        state = invocation.rounds.read(root, state_path)
        state["independent_replay"] = doc["independent_replay"]
        doc["metadata_sha256"] = remember(state_path, state)["sha256"]
        original["readiness_contract"]["operational_receipt"] = remember(pin["path"], doc)
    elif damage == "wrong_existing_runtime":
        receipt["runtime"]["python_sha256"] = "f" * 64
        original["production_receipt"] = remember(original["production_receipt"]["path"], receipt)
    elif damage == "unknown_original_schema":
        original["schema"] = "edgemech-scientific-invocation/v999"
    elif damage == "reuse_science_identity":
        b["reviewer"]["session_id"] = a["reviewer"]["session_id"]
    a["invocation"] = remember(a["invocation"]["path"], original)
    metadata["scientific_invocation"]["sha256"] = a["invocation"]["sha256"]
    a["metadata"] = remember(a["metadata"]["path"], metadata)
    repin(value)
    with pytest.raises(ValueError, match=error):
        check(value)
