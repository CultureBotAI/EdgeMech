"""Synthetic source-config compilation; no actual package, SAVE, provider or score."""
from __future__ import annotations

import copy
import importlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_science_package_builder_20261128 import bind_synthetic_sources
from test_science_package_builder_20261128 import package as package

compiler = importlib.import_module("compile_science_source_inputs_20261128")
base = compiler.base


def _fresh_process_plan(root):
    """Issue251: replay one existing synthetic fixture in a fresh interpreter.

    Only Git metadata/baseline binding are synthetic, as in the parent fixture.
    Native compiler/pin/case validation and file-row construction are unchanged.
    This test source is preserved in Git; no inline executable is generated.
    """
    with pytest.MonkeyPatch.context() as patch:
        answers = {
            ("remote", "get-url", "origin"): "https://github.com/CultureBotAI/EdgeMech.git",
            ("status", "--porcelain", "--untracked-files=all"): "",
            ("ls-files", "-v"): "H synthetic-tracked-file",
            ("rev-parse", "HEAD"): "a" * 40,
        }
        patch.setattr(base, "git", lambda root, *args: answers[args])
        patch.setattr(base.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0))
        patch.setattr(base.rounds, "baseline", lambda path: (
            base.document(path, base.rounds.PROTOCOL), base.document(path, base.rounds.COHORT)))
        bind_synthetic_sources(base, root, patch)
        patch.setattr(compiler, "__file__", str(root / compiler.HELPER))
        patch.setattr(compiler, "ROOT", root)
        patch.setattr(compiler, "SOURCE_BINDING", base.source_binding.SourceBinding(
            vars(compiler), compiler.SOURCE_HELPERS))
        expected = base.binding(root, "compile-spec.json")["sha256"]
        return compiler.compile_inputs(root, "compile-spec.json", expected, write=False)


def test_full_native_plan_order_is_stable_across_fresh_hash_seeds(bundle):
    root, spec, pin = bundle
    pin()
    source_root = Path(__file__).resolve().parents[1]
    inputs_before = {p: (root / p).read_bytes() for p in (
        "compile-spec.json", spec["historical_manifest"]["path"], "staging.sha256", "routing.json")}
    plans = []
    for seed in ("0", "1", "2", "17", "31"):
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONDONTWRITEBYTECODE": "1",
               "PYTHONPATH": os.pathsep.join(str(source_root / p)
                                             for p in ("src", "scripts/adhoc", "tests"))}
        # The parent fixture replaces subprocess.run for synthetic Git-ignore.
        # Popen still launches real independent Python processes.
        with subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()),
                               "--synthetic-plan-probe", str(root)],
                              cwd=source_root, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as child:
            stdout, stderr = child.communicate(timeout=45)
        assert child.returncode == 0, stderr
        plan = json.loads(stdout)
        plan.pop("planned_at_utc")  # Only the measured observation time may differ.
        plans.append(plan)
    assert all(plan == plans[0] for plan in plans[1:]), "Native plan order depends on PYTHONHASHSEED"
    assert len(plans[0]["cases"]) == 10
    assert "authority-alias" in plans[0]["original_evidence_ids"]
    assert all((root / path).read_bytes() == raw for path, raw in inputs_before.items())
    assert not (root / spec["output"]).exists()
    assert not (root / "reviews").exists()


@pytest.fixture
def bundle(package, monkeypatch):
    root, old_spec, _ = package
    # The existing fixture binds real native replay to synthetic ten-case inputs.
    # Add this executing compiler to that explicit synthetic process layout.
    original = Path(compiler.__file__)
    target = root / compiler.HELPER
    target.write_bytes(original.read_bytes())
    monkeypatch.setattr(compiler, "__file__", str(target))
    monkeypatch.setattr(compiler, "ROOT", root)
    monkeypatch.setattr(compiler, "SOURCE_BINDING", base.source_binding.SourceBinding(
        vars(compiler), compiler.SOURCE_HELPERS))
    historical_path = old_spec["source_manifest"]["path"]
    old = base.document(root, historical_path)
    # Two distinct IDs share bytes. Neither may be deduplicated by content hash.
    alias = root / "authority-alias.txt"
    alias.write_bytes((root / "authority.txt").read_bytes())
    old["files"].append({"path": "authority-alias.txt", "role": "authority",
                         "version": "fixture-1", "evidence_ids": ["authority-alias"],
                         "sha256": base.binding(root, "authority-alias.txt")["sha256"]})
    for case in old["cases"]:
        case["evidence_ids"].append("authority-alias")
    (root / historical_path).chmod(0o600)
    (root / historical_path).write_text(json.dumps(old))
    runtime_paths = {pin["path"] for pin in base.worker.execution_inventory(root)}
    runtime_paths |= base.rounds.RUNTIME_PATHS | base.FIXED | {"pyproject.toml", "uv.lock"}
    required = {item["path"] for item in old["files"]
                if item["role"] in {"authority", "evidence", "packet", "occurrence", "source"}}
    index = "".join(f"{base.binding(root, path)['sha256']}  {path}\n" for path in sorted(required))
    (root / "staging.sha256").write_text(index)
    (root / "routing.json").write_text('{"scope":"synthetic routing only"}')
    sid = "science-source-test-20261128"
    spec = {"schema": compiler.SCHEMA, "source_id": sid,
            "output": f".temp/{sid}/source-inputs", "expected_runtime_head": "a" * 40,
            "historical_manifest": base.binding(root, historical_path),
            "routing": base.binding(root, "routing.json"),
            "staging_index": base.binding(root, "staging.sha256"),
            "decisions": [{"path": pin["path"], "sha256": pin["sha256"],
                           "action": "bind_current_runtime" if pin["path"] in runtime_paths
                           else "retain_input" if pin["path"] in required else "historical_only",
                           "rationale": "Explicit synthetic disposition, no scientific assertion"}
                          for pin in old["files"]]}

    def spec_pin():
        (root / "compile-spec.json").write_text(json.dumps(spec))
        return base.binding(root, "compile-spec.json")["sha256"]

    return root, spec, spec_pin


def run(bundle, write=True):
    root, _, pin = bundle
    return compiler.compile_inputs(root, "compile-spec.json", pin(), write=write)


def test_plan_is_read_only_and_preserves_every_original_binding(bundle):
    root, spec, _ = bundle
    before = (root / spec["historical_manifest"]["path"]).read_bytes()
    result = run(bundle, False)
    old = json.loads(before)
    assert not (root / spec["output"]).exists()
    assert (root / spec["historical_manifest"]["path"]).read_bytes() == before
    assert result["scientific_authorization"] is result["source_freeze_executed"] is False
    assert len(result["historical_dispositions"]) == len(old["files"])
    for left, right in zip(old["cases"], result["cases"], strict=True):
        assert {k: v for k, v in left.items() if k != "reviewer_view_path"} == right
    assert len(result["view_mapping"]) == 10
    assert all(item["historical_reviewer_view_path"] for item in result["view_mapping"])
    authorities = [p for p in result["files"] if p["role"] == "authority"]
    assert len(authorities) == 2 and authorities[0]["sha256"] == authorities[1]["sha256"]
    assert "authority-alias" in result["original_evidence_ids"]


def test_config_replays_native_freeze_and_verify_without_promoting_old_manifest(bundle):
    root, spec, _ = bundle
    old = (root / spec["historical_manifest"]["path"]).read_bytes()
    result = run(bundle)
    config = base.document(root, result["configuration"]["path"])
    assert result["status"] == "CONFIGURATION_COMPILED_NOT_FROZEN_OR_SCIENCE_READY"
    assert result["live_saves"] == result["scoring_runs"] == result["production_coverage"] == 0
    assert all(pin["visibility"] == "coordinator_only" for pin in config["files"])
    assert config["package_purpose"] == base.invocation.PURPOSE
    assert (root / spec["output"] / "historical_manifest.json").is_file()
    assert not (root / spec["output"] / "source-manifest.json").exists()
    # Native replay is synthetic test validation, never a live source freeze.
    native_path = "synthetic-native-manifest.json"
    base.rounds.freeze(root, result["configuration"]["path"], native_path)
    replay = base.rounds.verify(root, native_path)
    assert len(replay["packet_replay"]) == 10
    assert (root / spec["historical_manifest"]["path"]).read_bytes() == old
    assert (root / spec["output"] / "historical_manifest.json").read_bytes() == old
    assert not (root / "reviews").exists()


@pytest.mark.parametrize("damage,match", [
    ("drop_decision", "Every historical"), ("drop_evidence", "Required original"),
    ("drop_packet_input", "Required original"), ("old_runtime", "Historical runtime"),
    ("reuse_id", "must differ"), ("wrong_head", "runtime HEAD"),
    ("wrong_spec", "Bound input changed"), ("unknown_decision", "Unknown/repeated"),
    ("old_instructions", "Historical instructions"), ("public_output", "private source"),
    ("duplicate_decision", "Unknown/repeated"),
])
def test_invalid_mapping_or_identity_refuses_before_output(bundle, damage, match):
    root, spec, pin = bundle
    decisions = {d["path"]: d for d in spec["decisions"]}
    if damage == "drop_decision":
        spec["decisions"].pop()
    elif damage == "drop_evidence":
        decisions["authority-alias.txt"]["action"] = "historical_only"
    elif damage == "drop_packet_input":
        decisions["cases/first-01/source.json"]["action"] = "historical_only"
    elif damage == "old_runtime":
        decisions["src/edgemech/occurrence_review.py"]["action"] = "retain_input"
    elif damage == "reuse_id":
        spec["source_id"] = "test-round"
        spec["output"] = ".temp/test-round/source-inputs"
    elif damage == "wrong_head":
        spec["expected_runtime_head"] = "b" * 40
    elif damage == "unknown_decision":
        spec["decisions"][0]["path"] = "unknown"
    elif damage == "old_instructions":
        decisions["instructions.md"]["action"] = "retain_input"
    elif damage == "public_output":
        spec["output"] = "artifacts/source-inputs"
    elif damage == "duplicate_decision":
        spec["decisions"].append(copy.deepcopy(spec["decisions"][0]))
    expected = pin()
    if damage == "wrong_spec":
        expected = "0" * 64
    with pytest.raises(ValueError, match=match):
        compiler.compile_inputs(root, "compile-spec.json", expected, write=True)
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("damage", ["missing", "changed", "fifo", "symlink"])
def test_staged_input_drift_and_nonregular_inputs_refuse_without_output(bundle, damage):
    root, spec, _ = bundle
    path = root / "authority.txt"
    path.unlink()
    if damage == "changed":
        path.write_text("changed authority")
    elif damage == "fifo":
        os.mkfifo(path)
    elif damage == "symlink":
        path.symlink_to(root / "authority-alias.txt")
    with pytest.raises((ValueError, OSError), match="Missing|changed|regular|Symlink"):
        run(bundle)
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("damage,match", [
    ("lost_case", "Every original"), ("case_identity", "identity changed"),
    ("packet_pin", "Staging index contradicts"), ("duplicate_key", "Duplicate JSON key"),
    ("duplicate_index", "Duplicate staging"), ("missing_index", "absent from staging"),
])
def test_bound_but_invalid_manifest_or_index_is_rejected(bundle, damage, match):
    root, spec, _ = bundle
    manifest = root / spec["historical_manifest"]["path"]
    old = json.loads(manifest.read_bytes())
    if damage == "lost_case":
        old["cases"].pop()
    elif damage == "case_identity":
        old["cases"][0]["occurrence_id"] = "wrong"
    elif damage == "packet_pin":
        next(p for p in old["files"] if p["role"] == "packet")["sha256"] = "0" * 64
    if damage in {"lost_case", "case_identity", "packet_pin"}:
        manifest.write_text(json.dumps(old))
    elif damage == "duplicate_key":
        manifest.write_text('{"schema":1,"schema":2}')
    else:
        index = root / "staging.sha256"
        rows = index.read_text().splitlines()
        if damage == "duplicate_index":
            rows.append(rows[0])
        else:
            rows = [row for row in rows if not row.endswith("  authority-alias.txt")]
        index.write_text("\n".join(rows) + "\n")
        spec["staging_index"] = base.binding(root, "staging.sha256")
    spec["historical_manifest"] = base.binding(root, str(manifest.relative_to(root)))
    with pytest.raises(ValueError, match=match):
        run(bundle)
    assert not (root / spec["output"]).exists()


def test_output_reuse_and_late_failure_preserve_attempt(bundle, monkeypatch):
    root, spec, pin = bundle
    original = base.persist
    def fail(root, output, name, *args, **kwargs):
        if name == "freeze-config.json":
            raise OSError("Injected configuration write failure")
        return original(root, output, name, *args, **kwargs)
    monkeypatch.setattr(base, "persist", fail)
    expected = pin()
    with pytest.raises(OSError, match="Injected"):
        compiler.compile_inputs(root, "compile-spec.json", expected, write=True)
    before = (root / spec["output"] / "compilation-plan.json").read_bytes()
    assert not (root / spec["output"] / "compilation-receipt.json").exists()
    with pytest.raises(ValueError, match="Output exists"):
        compiler.compile_inputs(root, "compile-spec.json", expected, write=True)
    assert (root / spec["output"] / "compilation-plan.json").read_bytes() == before


def test_historical_runtime_pin_is_preserved_separately_from_current_bytes(bundle):
    root, spec, _ = bundle
    path = "src/edgemech/occurrence_review.py"
    manifest_path = spec["historical_manifest"]["path"]
    historical = base.document(root, manifest_path)
    next(item for item in historical["files"] if item["path"] == path)["sha256"] = "0" * 64
    (root / manifest_path).write_text(json.dumps(historical))
    spec["historical_manifest"] = base.binding(root, manifest_path)
    next(item for item in spec["decisions"] if item["path"] == path)["sha256"] = "0" * 64
    result = run(bundle)
    planned = base.document(root, result["plan"]["path"])
    mapping = next(item for item in planned["historical_dispositions"] if item["path"] == path)
    assert mapping["original"]["sha256"] == "0" * 64
    assert mapping["current_runtime_sha256"] == base.binding(root, path)["sha256"]
    assert mapping["current_runtime_sha256"] != mapping["original"]["sha256"]
    assert base.document(root, result["configuration"]["path"])["files"]


def test_extra_staged_member_is_verified_even_if_not_selected_for_new_manifest(bundle):
    root, spec, _ = bundle
    extra = root / "unselected-staged.txt"
    extra.write_text("Retained historical metadata only")
    index = root / "staging.sha256"
    index.write_text(index.read_text() + f"{base.binding(root, extra.name)['sha256']}  {extra.name}\n")
    spec["staging_index"] = base.binding(root, index.name)
    extra.write_text("Changed historical metadata")
    with pytest.raises(ValueError, match="Bound input changed"):
        run(bundle)
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("damage", ["input", "emitted_plan"])
def test_post_write_drift_prevents_completion_and_retains_partial_output(bundle, monkeypatch, damage):
    root, spec, _ = bundle
    original = base.persist
    def mutate(root, output, name, *args, **kwargs):
        pin = original(root, output, name, *args, **kwargs)
        if name == "freeze-config.json":
            target = root / ("authority.txt" if damage == "input"
                             else output + "/compilation-plan.json")
            target.chmod(0o600)
            target.write_bytes(target.read_bytes() + b"\nChanged after validation\n")
        return pin
    monkeypatch.setattr(base, "persist", mutate)
    with pytest.raises(ValueError, match="Bound input changed"):
        run(bundle)
    assert (root / spec["output"] / "freeze-config.json").exists()
    assert not (root / spec["output"] / "compilation-receipt.json").exists()


def test_dirty_runtime_prevents_compilation(bundle, monkeypatch):
    root, spec, _ = bundle
    original = base.git
    monkeypatch.setattr(base, "git", lambda root, *args: " M source.py"
                        if args[0] == "status" else original(root, *args))
    with pytest.raises(ValueError, match="Commit the complete runtime"):
        run(bundle)
    assert not (root / spec["output"]).exists()


def test_concurrent_writers_have_one_exclusive_attempt(bundle, monkeypatch):
    root, spec, pin = bundle
    expected = pin()
    barrier, reserve = Barrier(2), base.reserve
    def synchronized(root, output):
        barrier.wait(timeout=30)
        reserve(root, output)
    monkeypatch.setattr(base, "reserve", synchronized)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(compiler.compile_inputs, root, "compile-spec.json", expected,
                            write=True) for _ in range(2)]
        results, errors = [], []
        for job in jobs:
            try:
                results.append(job.result(timeout=60))
            except FileExistsError as error:
                errors.append(error)
    assert len(results) == len(errors) == 1
    assert (root / spec["output"] / "compilation-receipt.json").is_file()


@pytest.mark.parametrize("damage", ["owner", "consumer", "bytes", "inventory"])
def test_main_path_binds_exact_executing_sources(bundle, monkeypatch, damage):
    root, spec, pin = bundle
    expected = pin()
    if damage in {"owner", "consumer"}:
        module = compiler if damage == "owner" else base.views
        monkeypatch.setattr(module, "__file__", str(root.parent / "foreign.py"))
    elif damage == "bytes":
        path = root / compiler.HELPER
        path.write_bytes(path.read_bytes() + b"\n# Changed after import.\n")
    else:
        inventory = base.worker.execution_inventory
        monkeypatch.setattr(base.worker, "execution_inventory",
                            lambda root: [p for p in inventory(root) if p["path"] != compiler.HELPER])
    monkeypatch.setattr(sys, "argv", ["compiler", "--root", str(root), "--specification",
                        "compile-spec.json", "--specification-sha256", expected, "--write"])
    with pytest.raises(ValueError, match="source binding"):
        compiler.main()
    assert not (root / spec["output"]).exists()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--synthetic-plan-probe":
        raise SystemExit("Synthetic fixture probe requires an explicit fixture root")
    print(json.dumps(_fresh_process_plan(Path(sys.argv[2]).resolve()), sort_keys=True))
