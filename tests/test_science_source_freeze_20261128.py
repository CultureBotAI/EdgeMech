"""Exercise real native freeze/replay with synthetic ten-case compiler output."""
from __future__ import annotations

import importlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_science_package_builder_20261128 import package as package
from test_science_source_inputs_20261128 import bundle as bundle

wrapper = importlib.import_module("freeze_science_source_20261128")
base = wrapper.base
compiler = wrapper.compiler


@pytest.fixture
def compiled(bundle, monkeypatch):
    root, spec, pin = bundle
    original = Path(wrapper.__file__)
    target = root / wrapper.HELPER
    target.write_bytes(original.read_bytes())
    monkeypatch.setattr(wrapper, "__file__", str(target))
    monkeypatch.setattr(wrapper, "ROOT", root)
    monkeypatch.setattr(wrapper, "SOURCE_BINDING", base.source_binding.SourceBinding(
        vars(wrapper), wrapper.SOURCE_HELPERS))
    compiler.compile_inputs(root, "compile-spec.json", pin(), write=True)
    receipt_pin = base.binding(root, spec["output"] + "/compilation-receipt.json")
    return root, receipt_pin, f".temp/{spec['source_id']}/source-freeze"


def run(compiled, write=True):
    root, pin, _ = compiled
    return wrapper.freeze_source(root, pin["path"], pin["sha256"], write=write)


def rewrite(root, path, value):
    target = root / path
    target.chmod(0o600)
    target.write_text(json.dumps(value))


def test_plan_read_only_then_exact_native_freeze_replay(compiled):
    root, receipt_pin, output = compiled
    compiler_bytes = base.raw(root, receipt_pin["path"])
    old = (root / "engineering-source-manifest.json").read_bytes()
    plan = run(compiled, False)
    assert not (root / output).exists()
    assert plan["scientific_authorization"] is False
    result = run(compiled)
    assert result["status"] == "SOURCE_FROZEN_AND_REPLAYED_NOT_SCIENCE_READY"
    assert result["source_freeze_executed"] is True
    assert result["scientific_authorization"] is False
    assert result["production_coverage"] == result["live_saves"] == result["scoring_runs"] == 0
    manifest = base.document(root, result["manifest"]["path"])
    manifest.pop("created_at")
    assert manifest == plan["expected_manifest"]
    replay = base.document(root, result["native_verification"]["path"])
    assert len(replay["packet_replay"]) == 10
    assert replay == base.rounds.verify(root, result["manifest"]["path"])
    authorities = [p for p in manifest["files"] if p["role"] == "authority"]
    assert len(authorities) == 2 and authorities[0]["sha256"] == authorities[1]["sha256"]
    assert authorities[0]["evidence_ids"] != authorities[1]["evidence_ids"]
    assert base.raw(root, receipt_pin["path"]) == compiler_bytes
    assert (root / "engineering-source-manifest.json").read_bytes() == old
    assert base.document(root, output + "/completion.json") == result
    assert not (root / "reviews").exists()


def test_native_rehash_alone_accepts_drift_but_wrapper_refuses(compiled):
    root, pin, output = compiled
    receipt = base.document(root, pin["path"])
    (root / "authority.txt").write_text("Changed after compilation; native freeze recomputes this hash")
    native = base.rounds.freeze(root, receipt["configuration"]["path"], "unwrapped-synthetic.json")
    assert base.rounds.verify(root, native["path"])["manifest_sha256"] == native["manifest_sha256"]
    with pytest.raises(ValueError, match="Bound input changed"):
        run(compiled)
    assert not (root / output).exists()


@pytest.mark.parametrize("path", ["compile-spec.json", "staging.sha256", "routing.json",
                                   "authority-alias.txt", "cases/first-01/source.json"])
def test_changed_compiler_lineage_or_retained_member_refuses_before_freeze(compiled, monkeypatch, path):
    root, _, output = compiled
    (root / path).write_bytes(b"changed")
    def forbidden(*a, **kw):
        pytest.fail("native freeze reached with stale expected input")
    monkeypatch.setattr(base.rounds, "freeze", forbidden)
    with pytest.raises((ValueError, OSError)):
        run(compiled)
    assert not (root / output).exists()


@pytest.mark.parametrize("kind", ["fifo", "directory", "symlink", "missing"])
def test_nonregular_input_refuses_without_mutation(compiled, kind):
    root, _, output = compiled
    path = root / "authority.txt"
    path.unlink()
    if kind == "fifo":
        os.mkfifo(path)
    elif kind == "directory":
        path.mkdir()
    elif kind == "symlink":
        path.symlink_to(root / "authority-alias.txt")
    with pytest.raises((ValueError, OSError)):
        run(compiled)
    assert not (root / output).exists()


@pytest.mark.parametrize("damage", ["status", "scope", "runtime", "plan", "configuration", "duplicate_key"])
def test_invalid_receipt_is_not_accepted_even_with_its_new_hash(compiled, damage):
    root, pin, output = compiled
    receipt = base.document(root, pin["path"])
    if damage == "status":
        receipt["status"] = "unfinished"
    elif damage == "scope":
        receipt["scientific_authorization"] = True
    elif damage == "runtime":
        receipt["runtime"]["git_head"] = "b" * 40
    elif damage in {"plan", "configuration"}:
        receipt[damage]["sha256"] = "0" * 64
    if damage == "duplicate_key":
        (root / pin["path"]).chmod(0o600)
        (root / pin["path"]).write_text('{"schema":1,"schema":2}')
    else:
        rewrite(root, pin["path"], receipt)
    changed = (root, base.binding(root, pin["path"]), output)
    with pytest.raises(ValueError):
        run(changed)
    assert not (root / output).exists()


@pytest.mark.parametrize("damage", ["owner", "consumer", "head", "inventory"])
def test_executing_runtime_drift_refuses_before_mutation(compiled, monkeypatch, damage):
    root, _, output = compiled
    if damage in {"owner", "consumer"}:
        path = wrapper.HELPER if damage == "owner" else compiler.HELPER
        (root / path).write_text("# drifted loaded code\n")
    elif damage == "head":
        original = base.git
        monkeypatch.setattr(base, "git", lambda root, *args:
                            "b" * 40 if args == ("rev-parse", "HEAD") else original(root, *args))
    else:
        original = base.worker.execution_inventory
        monkeypatch.setattr(base.worker, "execution_inventory", lambda root:
                            [pin for pin in original(root) if pin["path"] != wrapper.HELPER])
    with pytest.raises(ValueError, match="source binding|runtime"):
        run(compiled)
    assert not (root / output).exists()


@pytest.mark.parametrize("stage", ["before_native", "after_native", "during_verify"])
def test_input_mutation_at_native_boundary_prevents_completion(compiled, monkeypatch, stage):
    root, _, output = compiled
    original_freeze, original_verify = base.rounds.freeze, base.rounds.verify
    def freeze(*args):
        if stage == "before_native":
            (root / "authority.txt").write_text("late changed authority")
        result = original_freeze(*args)
        if stage == "after_native":
            (root / "authority.txt").write_text("late changed authority")
        return result
    def verify(*args):
        result = original_verify(*args)
        (root / "authority.txt").write_text("late changed authority")
        return result
    monkeypatch.setattr(base.rounds, "freeze", freeze)
    if stage == "during_verify":
        monkeypatch.setattr(base.rounds, "verify", verify)
    with pytest.raises(ValueError, match="manifest differs|Bound input changed"):
        run(compiled)
    assert (root / output / "source-manifest.json").is_file()
    assert (root / output / "failure.json").is_file()
    assert not (root / output / "completion.json").exists()


@pytest.mark.parametrize("damage", ["file_hash", "missing_member", "extra_member", "case_identity",
                                    "evidence_alias", "purpose", "threshold", "extra_header"])
def test_exact_native_manifest_mapping_is_enforced(compiled, monkeypatch, damage):
    root, _, output = compiled
    original = base.rounds.freeze
    def freeze(*args):
        result = original(*args)
        manifest = base.document(root, result["path"])
        if damage == "file_hash":
            manifest["files"][-1]["sha256"] = "0" * 64
        elif damage == "missing_member":
            manifest["files"].pop()
        elif damage == "extra_member":
            manifest["files"].append(manifest["files"][0])
        elif damage == "case_identity":
            manifest["cases"][0]["occurrence_id"] = "wrong"
        elif damage == "evidence_alias":
            manifest["cases"][0]["evidence_ids"].remove("authority-alias")
        elif damage == "purpose":
            manifest["package_purpose"] = "engineering_prerequisites"
        elif damage == "threshold":
            manifest["thresholds_changed"] = True
        else:
            manifest["scientific_approval"] = True
        rewrite(root, result["path"], manifest)
        return {"path": result["path"], "manifest_sha256": base.binding(root, result["path"])["sha256"]}
    monkeypatch.setattr(base.rounds, "freeze", freeze)
    with pytest.raises(ValueError, match="Native manifest differs"):
        run(compiled)
    assert not (root / output / "completion.json").exists()


def test_owner_change_after_plan_prevents_native_freeze(compiled, monkeypatch):
    root, _, output = compiled
    original = base.persist
    def persist(root, output, name, *args, **kwargs):
        result = original(root, output, name, *args, **kwargs)
        if name == "freeze-plan.json":
            (root / wrapper.HELPER).write_text("# concurrent owner change\n")
        return result
    monkeypatch.setattr(base, "persist", persist)
    monkeypatch.setattr(base.rounds, "freeze", lambda *a: pytest.fail("freeze reached after owner change"))
    with pytest.raises(ValueError, match="source binding"):
        run(compiled)
    assert (root / output / "freeze-plan.json").is_file()
    assert not (root / output / "source-manifest.json").exists()


@pytest.mark.parametrize("stage", ["freeze", "flush", "verify", "completion"])
def test_partial_failure_preserves_bytes_and_refuses_retry(compiled, monkeypatch, stage):
    root, _, output = compiled
    if stage == "freeze":
        original = base.rounds.freeze
        def fail(*args):
            original(*args)
            raise OSError("injected post-manifest freeze failure")
        monkeypatch.setattr(base.rounds, "freeze", fail)
    elif stage in {"flush", "verify"}:
        def fail(*args):
            raise OSError("injected flush/replay failure")
        monkeypatch.setattr(wrapper if stage == "flush" else base.rounds,
                            "flush_manifest" if stage == "flush" else "verify", fail)
    else:
        original = base.persist
        def persist(root, output, name, *args, **kwargs):
            result = original(root, output, name, *args, **kwargs)
            if name == "completion.json":
                raise OSError("injected failure after completion publication")
            return result
        monkeypatch.setattr(base, "persist", persist)
    with pytest.raises(OSError, match="injected"):
        run(compiled)
    before = {p.name: p.read_bytes() for p in (root / output).iterdir()}
    assert "source-manifest.json" in before and "failure.json" in before
    assert ("completion.json" in before) == (stage == "completion")
    with pytest.raises(ValueError, match="Attempt exists"):
        run(compiled)
    assert {p.name: p.read_bytes() for p in (root / output).iterdir()} == before


def test_two_competing_attempts_allow_only_one_native_freeze(compiled, monkeypatch):
    root, _, output = compiled
    rendezvous = Barrier(2)
    original = base.reserve
    def reserve(*args):
        rendezvous.wait(timeout=10)
        return original(*args)
    monkeypatch.setattr(base, "reserve", reserve)
    def attempt():
        try:
            return run(compiled)["status"]
        except FileExistsError:
            return "exclusive_refusal"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(results) == ["SOURCE_FROZEN_AND_REPLAYED_NOT_SCIENCE_READY", "exclusive_refusal"]
    assert (root / output / "completion.json").is_file()
    assert not (root / output / "failure.json").exists()


def test_main_binds_exact_receipt_and_does_not_write_in_plan_mode(compiled, monkeypatch, capsys):
    root, pin, output = compiled
    monkeypatch.setattr(sys, "argv", ["freeze", "--root", str(root), "--compiler-receipt", pin["path"],
                                    "--compiler-receipt-sha256", pin["sha256"], "--plan"])
    original_umask = os.umask(0o077)
    try:
        wrapper.main()
    finally:
        os.umask(original_umask)
    assert json.loads(capsys.readouterr().out)["compiler_receipt"] == pin
    assert not (root / output).exists()
