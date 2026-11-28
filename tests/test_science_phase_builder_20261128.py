"""Offline assembly replays real synthetic seals; Git/native observations are fixtures."""
from __future__ import annotations

import copy
import importlib
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from test_m5_adjudication_invocation import adjudication as adjudication
from test_m5_adjudication_invocation import authored_round as authored_round
from test_m5_adjudication_invocation import round_inputs as round_inputs
from test_science_evidence_views_20261128 import owner
from test_science_package_builder_20261128 import bind_synthetic_sources

builder = importlib.import_module("assemble_scientific_phase_20261128")


@pytest.fixture(autouse=True)
def source_runtime(round_inputs, monkeypatch, request):
    # Bind the synthetic process before inherited readiness pins its inventory.
    rounds, root, _, _, _, put = round_inputs
    bind_synthetic_sources(builder, root, monkeypatch)
    paths = [item["path"] for item in builder.worker.execution_inventory(root)]
    freeze = rounds.freeze
    presentation_mode = getattr(request, "param", None) == "presentation"
    def presentation_extension(config):
        adapter = rounds.presentations
        original, payload = owner()
        put("presentation/owner-original.json", original)
        put("presentation/owner-view.json", payload)
        config["files"].append({"path": "presentation/owner-original.json", "role": "authority",
                                "version": "synthetic historical result", "evidence_ids": [],
                                "visibility": "coordinator_only"})
        for item in config["files"]:
            if item["path"] in adapter.LOADED:
                item["visibility"] = "coordinator_only"
        original_plan = rounds.read(root, ".temp/original-package/plan.json")
        original_plan["read_paths"] += ["presentation/owner-view.json", "presentation/directory.json"]
        put(".temp/original-package/plan.json", original_plan)
        put("presentation/source-config.json", config)
        freeze(root, "presentation/source-config.json", "presentation/source-manifest.json")
        source_pin = builder.pin(root, "presentation/source-manifest.json")
        receipt, directory = adapter.compose(root, source_pin, [{
            "source_path": "presentation/owner-original.json",
            "view": builder.pin(root, "presentation/owner-view.json"),
            "mode": adapter.projection.OWNER_METHOD}])
        put("presentation/receipt.json", receipt)
        put("presentation/directory.json", directory)
        bindings = {"source_manifest": source_pin,
                    "receipt": builder.pin(root, "presentation/receipt.json"),
                    "directory": builder.pin(root, "presentation/directory.json")}
        config["files"].extend([
            {"path": source_pin["path"], "role": "source_manifest_provenance", "visibility": "coordinator_only"},
            {"path": bindings["receipt"]["path"], "role": "evidence_presentation_receipt", "visibility": "coordinator_only"},
            {"path": bindings["directory"]["path"], "role": "evidence_presentation_directory", "visibility": "reviewer"},
            {"path": "presentation/owner-view.json", "role": "evidence_view", "visibility": "reviewer"}])
        config.update({"manifest_schema": adapter.MANIFEST_SCHEMA, "presentations": bindings})

    def with_sources(root, config_path, output):
        if presentation_mode and config_path == ".temp/adjudication/config.json":
            config = rounds.read(root, config_path)
            initial = rounds.read(root, ".temp/original-package/manifest.json")
            present = {item["path"] for item in config["files"]} | {
                rounds.PROTOCOL, rounds.COHORT, "docs/record-review-profile.md",
                "scripts/adhoc/calibration_round_20261116.py"}
            config["files"] += [{k: v for k, v in item.items() if k != "sha256"}
                                for item in initial["files"] if item["path"] not in present]
            config.update({"manifest_schema": initial["schema"], "presentations": initial["presentations"]})
            plan = rounds.read(root, ".temp/adjudication/plan.json")
            plan["read_paths"] = sorted({rounds.PROTOCOL} | {
                item["path"] for item in config["files"] if item.get("visibility") == "reviewer"})
            put(".temp/adjudication/plan.json", plan)
            put(config_path, config)
            return freeze(root, config_path, output)
        if config_path != ".temp/original-package/config.json":
            return freeze(root, config_path, output)
        config = rounds.read(root, config_path)
        present = {item["path"] for item in config["files"]} | {
            "scripts/adhoc/calibration_round_20261116.py"}
        config["files"] += [{"path": path, "role": "proof_adapter"}
                            for path in paths if path not in present]
        if presentation_mode:
            presentation_extension(config)
        target = root / config_path
        if target.exists():
            target.chmod(0o600)
        put(config_path, config)
        return freeze(root, config_path, output)
    monkeypatch.setattr(rounds, "freeze", with_sources)


@pytest.fixture
def phase_inputs(adjudication, monkeypatch):
    root, old_plan, phase_manifest, put = adjudication
    monkeypatch.setattr(builder, "rounds", builder.invocation.rounds)
    initial_pin = old_plan["adjudication"]["initial_manifest"]
    initial = builder.document(root, initial_pin["path"])
    original_files = {item["path"] for item in initial["files"]}
    runtime = {"git_head": old_plan["adjudication"]["runtime_git_head"],
               "execution_files": [{"path": builder.HELPER, "sha256": "b" * 64}]}
    # The inherited ten-case fixture exercises native seals/readiness replay;
    # its runtime process observations and clean Git state are synthetic.
    monkeypatch.setattr(builder, "runtime", lambda _: copy.deepcopy(runtime))
    spec = {
        "schema": builder.SCHEMA,
        "initial_manifest": initial_pin,
        "initial_plan": builder.pin(root, ".temp/original-package/plan.json"),
        "typed_results": copy.deepcopy(old_plan["adjudication"]),
        "result_files": [dict(item, visibility=item.get("visibility", "coordinator_only"))
                         for item in phase_manifest["files"]
                         if item["path"] not in original_files
                         and item["role"] in builder.invocation.INITIAL_ROLES],
        "attempt_id": "phase-new-01",
        "output": f".temp/{initial['round_id']}/phase-new-01",
        "session": {"reviewer_id": "adjudicator", "workdir": str(root.parent / (root.name + "-final"))},
    }
    path = ".temp/new-phase-spec.json"
    put(path, spec)
    return root, spec, path, put


def run(values, *, write=False):
    root, _, path, _ = values
    return builder.assemble(root, path, builder.pin(root, path)["sha256"], write=write)


def test_readonly_plan_replays_lineage_without_output(phase_inputs):
    root, spec, _, _ = phase_inputs
    planned = run(phase_inputs)
    assert planned["phase_plan"]["schema"] == builder.invocation.ADJUDICATION_PLAN_SCHEMA
    assert planned["phase_plan"]["adjudication"] == spec["typed_results"]
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("source_runtime", ["presentation"], indirect=True)
def test_v2_phase_preserves_complete_initial_presentation_and_native_lineage(phase_inputs):
    root, spec, _, _ = phase_inputs
    original = builder.document(root, spec["initial_manifest"]["path"])
    assert original["schema"] == builder.rounds.presentations.MANIFEST_SCHEMA
    before = {item["path"]: builder.pin(root, item["path"])["sha256"] for item in original["files"]}
    result = run(phase_inputs, write=True)
    plan, manifest, _ = builder.invocation.checked_plan(root, result["phase_launch_manifest"]["path"],
                                                       result["instructions"]["path"])
    assert manifest["schema"] == original["schema"]
    assert manifest["presentations"] == original["presentations"]
    assert manifest["cases"] == original["cases"]
    assert "presentation/directory.json" in plan["read_paths"]
    assert "presentation/owner-original.json" not in plan["read_paths"]
    assert all(builder.pin(root, path)["sha256"] == sha for path, sha in before.items())
    assert result["initial_canonical_pairs_required"] == 20
    assert result["separate_final_drafts_required"] == 10
    assert result["live_saves"] == result["scoring_runs"] == result["agents_launched"] == 0


def test_exclusive_phase_replays_full_native_contract_and_preserves_originals(phase_inputs):
    root, spec, _, _ = phase_inputs
    original = builder.document(root, spec["initial_manifest"]["path"])
    before = {item["path"]: builder.pin(root, item["path"])["sha256"]
              for item in original["files"] + spec["result_files"]}
    result = run(phase_inputs, write=True)
    assert result["original_scientific_manifest"] == spec["initial_manifest"]
    assert result["phase_launch_manifest"] != result["original_scientific_manifest"]
    plan, manifest, _ = builder.invocation.checked_plan(
        root, result["phase_launch_manifest"]["path"], result["instructions"]["path"])
    assert manifest["cases"] == original["cases"]
    assert plan["adjudication"] == spec["typed_results"]
    assert result["initial_canonical_pairs_required"] == 20
    assert result["separate_final_drafts_required"] == 10
    assert result["live_saves"] == result["scoring_runs"] == result["agents_launched"] == 0
    assert result["actual_adjudicator_readiness"].startswith("pending_")
    assert not (root / spec["output"] / "invocation.json").exists()
    assert all(builder.pin(root, path)["sha256"] == sha for path, sha in before.items())
    assert builder.document(root, spec["output"] + "/assembly-receipt.json") == result
    with pytest.raises(ValueError, match="Output exists"):
        run(phase_inputs, write=True)


@pytest.mark.parametrize("damage,match", [
    ("missing_readiness", "not package-pinned"),
    ("original_override", "override"),
    ("swapped_reviewers", "swapped initial reviewer"),
    ("visible_identity", "exposure mismatch"),
    ("changed_runtime", "exact original commit"),
    ("wrong_manifest", "unchanged original manifest"),
    ("wrong_output", "private phase namespace"),
    ("clone_overlap", "overlaps an initial clone"),
])
def test_incomplete_or_rebound_phase_refuses_before_output(phase_inputs, damage, match):
    root, spec, path, put = phase_inputs
    if damage == "missing_readiness":
        entry = spec["typed_results"]["reviewers"][0]
        invocation = builder.document(root, entry["invocation"]["path"])
        missing = invocation["production_receipt"]["path"]
        spec["result_files"] = [item for item in spec["result_files"] if item["path"] != missing]
    elif damage == "original_override":
        first = builder.document(root, spec["initial_manifest"]["path"])["files"][0]
        spec["result_files"].append({**first, "role": "initial_readiness", "visibility": "coordinator_only"})
    elif damage == "swapped_reviewers":
        spec["typed_results"]["reviewers"].reverse()
    elif damage == "visible_identity":
        path_identity = spec["typed_results"]["reviewers"][0]["identity"]["path"]
        next(item for item in spec["result_files"] if item["path"] == path_identity)["visibility"] = "reviewer"
    elif damage == "changed_runtime":
        spec["typed_results"]["runtime_git_head"] = "f" * 40
    elif damage == "wrong_manifest":
        spec["typed_results"]["initial_manifest"] = {"path": "another.json", "sha256": "f" * 64}
    elif damage == "wrong_output":
        spec["output"] = "reviews/structured/new-phase"
    else:
        entry = spec["typed_results"]["reviewers"][0]
        invocation = builder.document(root, entry["invocation"]["path"])
        spec["session"]["workdir"] = invocation["session"]["workdir"] + "/nested"
    put(path, spec)
    with pytest.raises(ValueError, match=match):
        run(phase_inputs, write=True)
    assert not (root / spec["output"]).exists()


def test_changed_result_byte_fails_closed(phase_inputs):
    root, spec, _, _ = phase_inputs
    target = spec["typed_results"]["reviewers"][0]["matrix"]["path"]
    path = root / target
    path.chmod(0o600)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Result bytes changed"):
        run(phase_inputs)


def test_ignored_session_is_not_fresh(phase_inputs):
    root, spec, _, _ = phase_inputs
    original = builder.document(root, spec["initial_manifest"]["path"])
    session = Path(spec["session"]["workdir"]) / ".temp" / original["round_id"] / spec["attempt_id"] / "adjudicator"
    session.mkdir(parents=True)
    with pytest.raises(ValueError, match="session already exists"):
        run(phase_inputs)
    assert not (root / spec["output"]).exists()


def test_failure_after_reservation_preserves_partial_attempt(phase_inputs, monkeypatch):
    root, spec, _, _ = phase_inputs
    monkeypatch.setattr(builder.rounds, "freeze", lambda *a: (_ for _ in ()).throw(RuntimeError("injected copy failure")))
    with pytest.raises(RuntimeError, match="injected copy failure"):
        run(phase_inputs, write=True)
    output = root / spec["output"]
    assert (output / "build-plan.json").is_file()
    assert not (output / "assembly-receipt.json").exists()
    with pytest.raises(ValueError, match="Output exists"):
        run(phase_inputs, write=True)


def test_runtime_drift_prevents_reservation(phase_inputs, monkeypatch):
    root, spec, _, _ = phase_inputs
    original_runtime = builder.runtime
    calls = []
    def changed(root):
        value = original_runtime(root)
        if calls:
            value["git_head"] = "f" * 40
        calls.append(True)
        return value
    monkeypatch.setattr(builder, "runtime", changed)
    with pytest.raises(ValueError, match="Runtime drifted"):
        run(phase_inputs, write=True)
    assert not (root / spec["output"]).exists()


def test_concurrent_writers_have_one_exclusive_winner(phase_inputs, monkeypatch):
    gate, original_plan = Barrier(2), builder.plan
    def synchronized(*args):
        result = original_plan(*args)
        gate.wait(timeout=30)
        return result
    monkeypatch.setattr(builder, "plan", synchronized)
    def attempt():
        try:
            return run(phase_inputs, write=True)["status"]
        except FileExistsError:
            return "exclusive-refusal"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(results) == sorted(["TYPED_PHASE_ASSEMBLED_NOT_LAUNCH_CLEARED", "exclusive-refusal"])


def test_duplicate_json_and_fifo_fail_without_blocking(tmp_path):
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"schema": 1, "schema": 2}')
    with pytest.raises(ValueError, match="[Dd]uplicate"):
        builder.document(tmp_path, duplicate.name)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="Missing input|regular"):
        builder.raw(tmp_path, fifo.name)


@pytest.mark.parametrize("foreign", ["owner", "consumer"])
def test_main_source_binding_refuses_foreign_checkout_before_output(phase_inputs, monkeypatch, foreign):
    root, spec, path, _ = phase_inputs
    expected = builder.pin(root, path)["sha256"]
    alternate = root.parent / (root.name + "-other-source")
    relative = builder.HELPER if foreign == "owner" else builder.invocation.HELPER
    source = alternate / relative
    source.parent.mkdir(parents=True)
    source.write_text("# Distinct synthetic checkout source, not the recorded runtime.\n")
    if foreign == "owner":
        monkeypatch.setattr(builder, "ROOT", alternate)
        monkeypatch.setattr(builder, "__file__", str(source))
    else:
        monkeypatch.setattr(builder.invocation, "__file__", str(source))
    monkeypatch.setattr(sys, "argv", ["builder", "--root", str(root), "--specification",
                        path, "--specification-sha256", expected, "--write"])
    with pytest.raises(ValueError, match="source binding"):
        builder.main()
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("name", ["seal_m5_round03_initial_20261116",
                                  "replay_m5_round02_pairs_20261116",
                                  "prepare_m5_future_views_20261117",
                                  "prepare_m5_round02_views_20261116",
                                  "prepare_m5_reviewer_views_20261116"])
def test_main_refuses_foreign_transitive_consumer(phase_inputs, monkeypatch, name):
    root, spec, path, _ = phase_inputs
    expected = builder.pin(root, path)["sha256"]
    consumer = importlib.import_module(name)
    foreign = root.parent / (root.name + "-foreign-consumer") / "scripts/adhoc" / (name + ".py")
    foreign.parent.mkdir(parents=True)
    foreign.write_text("# Input-compatible synthetic cached consumer from another checkout.\n")
    monkeypatch.setattr(consumer, "__file__", str(foreign))
    monkeypatch.setattr(sys, "argv", ["builder", "--root", str(root), "--specification",
                        path, "--specification-sha256", expected, "--write"])
    with pytest.raises(ValueError, match="source binding"):
        builder.main()
    assert not (root / spec["output"]).exists()
