"""Bounded offline restoration guards; no live roots, credentials or lease."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import os
from contextlib import contextmanager
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"


def module(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


adapter = module("restore_science_bootstrap_receipt_20261130")
intake = module("stage_science_clone_intake_20261129")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    source, target = tmp_path / "source", tmp_path / "target"
    for root in (source, target):
        (root / ".temp" / "case").mkdir(parents=True, mode=0o700)
    raw = b'{"historical":"unassessed"}\n'
    src = source / ".temp/case/receipt.json"
    src.write_bytes(raw)
    src.chmod(0o400)
    protected = target / ".temp/case/packet.json"
    protected.write_bytes(b'{"untouched":true}\n')
    protected.chmod(0o600)
    state = {"head": "1" * 40, "index_sha256": "2" * 64, "status_sha256": "3" * 64}
    data = {"schema": "edgemech-one-bootstrap-receipt/v1",
            **{name: {"root": str(root), "head": state["head"], "tree": "4" * 40,
                      "state": copy.deepcopy(state)}
               for name, root in (("owner", tmp_path), ("source", source),
                                  ("destination", target))},
            "receipt": {"path": ".temp/case/receipt.json",
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "bytes": len(raw), "mode": "0400"},
            "protected_destination_inputs": [
                {"path": ".temp/case/packet.json",
                 "sha256": hashlib.sha256(protected.read_bytes()).hexdigest(),
                 "bytes": protected.stat().st_size, "mode": "0600"}]}
    monkeypatch.setattr(intake, "owner_state", lambda root, head: copy.deepcopy(state))
    monkeypatch.setattr(intake, "git",
                        lambda root, *args: (("4" * 40).encode()
                                            if args[0] == "rev-parse" else b""))
    lease = {"entered": 0, "released": 0}
    @contextmanager
    def lock(claw):
        lease["entered"] += 1
        try:
            yield
        finally:
            lease["released"] += 1
    monkeypatch.setattr(intake, "metadata_lease", lock)
    request = tmp_path / "request.json"
    request.write_bytes(adapter.encoded(data))
    request_sha = hashlib.sha256(request.read_bytes()).hexdigest()
    kwargs = {"request": request, "request_sha": request_sha, "claw": tmp_path}
    plan = adapter.execute(intake, **kwargs)
    kwargs.update(apply=True, expected_plan=hashlib.sha256(adapter.encoded(plan)).hexdigest())
    return data, kwargs, lease, src, target / ".temp/case/receipt.json", protected, state


def test_plan_is_read_only_and_apply_preserves_original(setup):
    data, args, lease, source, target, protected, _ = setup
    assert not target.exists() and lease["entered"] == 0
    original = protected.read_bytes()
    result = adapter.execute(intake, **args)
    assert result["readiness_claimed"] is False
    assert target.read_bytes() == source.read_bytes()
    assert target.stat().st_mode & 0o777 == 0o400
    assert protected.read_bytes() == original
    assert protected.stat().st_mode & 0o777 == 0o600
    assert lease == {"entered": 1, "released": 1}


def test_completed_or_partial_destination_is_never_overwritten(setup):
    _, args, lease, _, target, _, _ = setup
    target.write_bytes(b"partial")
    with pytest.raises(ValueError, match="already exists"):
        adapter.execute(intake, **args)
    assert target.read_bytes() == b"partial" and lease["entered"] == 0


@pytest.mark.parametrize("kind", ["symlink", "fifo"])
def test_nonregular_donor_refused_without_writer(setup, kind):
    _, args, lease, source, target, protected, _ = setup
    source.unlink()
    if kind == "symlink":
        source.symlink_to(protected)
    else:
        os.mkfifo(source)
    with pytest.raises(ValueError):
        adapter.execute(intake, **args)
    assert not target.exists() and lease["entered"] == 0


def test_donor_hash_or_protected_input_change_prevents_copy(setup):
    _, args, lease, _, target, protected, _ = setup
    protected.write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash differs"):
        adapter.execute(intake, **args)
    assert not target.exists() and lease["entered"] == 0


def test_stale_plan_refused_before_lease(setup):
    _, args, lease, _, target, _, _ = setup
    args["expected_plan"] = "0" * 64
    with pytest.raises(ValueError, match="Exact inspected plan"):
        adapter.execute(intake, **args)
    assert not target.exists() and lease["entered"] == 0


def test_request_hash_change_refused(setup):
    _, args, lease, _, target, _, _ = setup
    args["request"].write_text("{}\n")
    with pytest.raises(ValueError, match="hash differs"):
        adapter.execute(intake, **args)
    assert not target.exists() and lease["entered"] == 0


def test_donor_change_refused(setup):
    _, args, lease, source, target, _, _ = setup
    source.chmod(0o600)
    source.write_bytes(b"different")
    source.chmod(0o400)
    with pytest.raises(ValueError, match="hash differs"):
        adapter.execute(intake, **args)
    assert not target.exists() and lease["entered"] == 0


def test_lock_refusal_prevents_write(setup, monkeypatch):
    _, args, _, _, target, _, _ = setup
    @contextmanager
    def refuse(claw):
        raise RuntimeError("lease refused")
        yield
    monkeypatch.setattr(intake, "metadata_lease", refuse)
    with pytest.raises(RuntimeError, match="lease refused"):
        adapter.execute(intake, **args)
    assert not target.exists()


def test_owner_change_on_lease_entry_prevents_write_and_releases(setup, monkeypatch):
    _, args, lease, _, target, _, state = setup
    @contextmanager
    def changed(claw):
        lease["entered"] += 1
        state["head"] = "9" * 40
        try:
            yield
        finally:
            lease["released"] += 1
    monkeypatch.setattr(intake, "metadata_lease", changed)
    with pytest.raises(ValueError, match="state changed"):
        adapter.execute(intake, **args)
    assert not target.exists() and lease["released"] == 1


def test_copy_failure_preserves_partial_and_releases(setup, monkeypatch):
    _, args, lease, _, target, _, _ = setup
    def fail(path, raw, mode):
        path.write_bytes(b"partial")
        raise OSError("injected copy failure")
    monkeypatch.setattr(intake, "exclusive_bytes", fail)
    with pytest.raises(OSError, match="injected copy failure"):
        adapter.execute(intake, **args)
    assert target.read_bytes() == b"partial"
    assert lease == {"entered": 1, "released": 1}

