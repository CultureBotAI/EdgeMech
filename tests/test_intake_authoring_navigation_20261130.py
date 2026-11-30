"""Offline adapter boundary tests with mocked maintained primitives and lease."""
from __future__ import annotations

import copy
import importlib.util
import json
import os
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from edgemech.census import _read_handle

SOURCE = Path(__file__).resolve().parents[1] / "scripts/adhoc/intake_authoring_navigation_20261130.py"
spec = importlib.util.spec_from_file_location("navigation_intake_test", SOURCE)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def require(value, message):
    if not value:
        raise ValueError(message)


@pytest.fixture
def case(tmp_path):
    owner = tmp_path
    source, target = (owner / ".temp/restart-20261120" / name for name in ("source", "target"))
    for root in (source, target):
        root.mkdir(parents=True)
    bundle = source / ".temp/bundle"
    bundle.mkdir(parents=True)
    prefix = ".temp/successor/package"
    payloads = {prefix + "/file-" + str(n): ("payload" + str(n)).encode() for n in range(10)}
    member = {"path": ".temp/original/evidence.txt", "sha256": adapter.digest(b"source bytes")}
    for root in (source, target):
        old = root / member["path"]
        old.parent.mkdir(parents=True)
        old.write_bytes(b"source bytes")
    canon = target / "reviews/structured/existing/review.yaml"
    canon.parent.mkdir(parents=True)
    canon.write_bytes(b"historical canonical bytes")
    canon.with_suffix(".md").write_bytes(b"historical Markdown bytes")
    history = target / ".temp/historical/failed.json"
    history.parent.mkdir()
    history.write_bytes(b'{"scientific_success":false}')
    for name, raw in payloads.items():
        path = bundle / "files" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    compiler_path, intake_path = source / "compiler.py", source / "intake.py"
    compiler_path.write_bytes(b"compiler fixture")
    intake_path.write_bytes(b"intake fixture")
    planned = {"output_root": str(bundle), "package_id": "successor",
               "future_manifest": prefix + "/initial-manifest.json", "original_members": [member],
               "files": [{"path": p, "sha256": adapter.digest(b), "bytes": len(b)}
                         for p, b in payloads.items()]}
    plan_sha = adapter.digest(adapter.encoded(planned))
    completion = {"status": "INTAKE_BUNDLE_ONLY_NOT_FROZEN_OR_READY", "plan_sha256": plan_sha,
                  "producer_sha256": adapter.digest(compiler_path.read_bytes())}
    (bundle / "completion.json").write_bytes(adapter.encoded(completion))
    (bundle / "plan.json").write_bytes(adapter.encoded(planned))
    request = source / "request.json"
    request.write_bytes(adapter.encoded({"asset_root": str(source),
                                        "reviewers": [{"workdir": str(target)}]}))
    args = SimpleNamespace(owner=owner, target=target, owner_head="1"*40, source_head="2"*40,
                           target_head="3"*40, request=request,
                           request_sha256=adapter.digest(request.read_bytes()),
                           compiler=compiler_path, compiler_sha256=adapter.digest(compiler_path.read_bytes()),
                           intake_module=intake_path, intake_module_sha256=adapter.digest(intake_path.read_bytes()),
                           bundle_plan_sha256=plan_sha,
                           completion_sha256=adapter.digest((bundle / "completion.json").read_bytes()),
                           attempt=".temp/authoring-intake-fixture", protected_path=[".temp/historical"],
                           claw=owner, apply=False, expected_plan_sha256=None)
    state = {"version": 1}
    lease = {"entered": 0, "released": 0}
    @contextmanager
    def scope(*_):
        yield
    @contextmanager
    def lock(*_):
        lease["entered"] += 1
        try:
            yield
        finally:
            lease["released"] += 1
    def read(path, sha=None, size=None):
        with _read_handle(path) as stream:
            raw = stream.read()
        require(sha is None or adapter.digest(raw) == sha, "Input hash differs")
        require(size is None or len(raw) == size, "Input size differs")
        return raw
    def relative(name):
        path = Path(name)
        require(not path.is_absolute() and ".." not in path.parts, "Unsafe relative path")
        return path
    def confined(root, name, **_):
        path = root / relative(name)
        require(not any(p.is_symlink() for p in (path, *path.parents)), "Symlink")
        return path
    def write(path, raw, mode):
        with path.open("xb") as stream:
            stream.write(raw)
        path.chmod(mode)
    m = SimpleNamespace(require=require, directory=lambda p: Path(p), read_regular=read,
                        document=json.loads, owner_state=lambda *_: copy.deepcopy(state),
                        git=lambda *a: b"H tracked\n" if "-v" in a else b"",
                        confined=confined, relative=relative, bounded=scope, metadata_lease=lock,
                        flush_directory=lambda _: None,
                        ensure_parents=lambda root, name: (root/name).mkdir(parents=True, exist_ok=True),
                        exclusive_bytes=write, publish=lambda p, v: write(p, adapter.encoded(v), 0o400),
                        utc=lambda: "2000-01-01T00:00:00Z")
    compiler = SimpleNamespace(LOADED_SOURCE=compiler_path.read_bytes(), encode=adapter.encoded,
                               compile_bundle=lambda *_a, **_k: (copy.deepcopy(planned), dict(payloads), {}))
    result = adapter.execute(m, compiler, args)
    args.apply, args.expected_plan_sha256 = True, result["plan_sha256"]
    return SimpleNamespace(m=m, compiler=compiler, args=args, target=target, bundle=bundle,
                           state=state, lease=lease, payloads=payloads, member=member,
                           canonical=canon, history=history)


def test_actual_adapter_plan_and_copy_preserve_old_bytes(case):
    assert case.lease["entered"] == 0
    original = case.canonical.read_bytes(), case.history.read_bytes()
    result = adapter.execute(case.m, case.compiler, case.args)
    assert result["files_copied"] == 10 and result["metadata_context_released"]
    assert result["scientific_authorization"] is False
    assert (case.canonical.read_bytes(), case.history.read_bytes()) == original
    for name, raw in case.payloads.items():
        assert (case.target/name).read_bytes() == raw
        assert (case.target/name).stat().st_mode & 0o777 == 0o400
    assert case.lease == {"entered": 1, "released": 1}
    with pytest.raises(ValueError, match="Existing output"):
        adapter.execute(case.m, case.compiler, case.args)


@pytest.mark.parametrize("kind", ["original", "payload", "completion", "history", "canonical"])
def test_drift_is_rejected_before_any_write(case, kind):
    path = {"original": case.target/case.member["path"],
            "payload": case.bundle/"files"/next(iter(case.payloads)),
            "completion": case.bundle/"completion.json", "history": case.history,
            "canonical": case.canonical}[kind]
    path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        adapter.execute(case.m, case.compiler, case.args)
    assert not (case.target/".temp/successor").exists() and case.lease["entered"] == 0


@pytest.mark.parametrize("kind", ["fifo", "symlink"])
def test_nonregular_payload_never_reaches_copy(case, kind):
    path = case.bundle/"files"/next(iter(case.payloads))
    path.unlink()
    if kind == "fifo":
        os.mkfifo(path)
    else:
        path.symlink_to(case.canonical)
    with pytest.raises((ValueError, OSError)):
        adapter.execute(case.m, case.compiler, case.args)
    assert case.lease["entered"] == 0


def test_lock_refusal_prevents_copy(case):
    @contextmanager
    def refuse(*_):
        raise RuntimeError("refused")
        yield
    case.m.metadata_lease = refuse
    with pytest.raises(RuntimeError, match="refused"):
        adapter.execute(case.m, case.compiler, case.args)
    assert not (case.target/".temp/successor").exists()


def test_owner_change_under_lease_refuses_and_releases(case):
    original = case.m.metadata_lease
    @contextmanager
    def changed(*args):
        with original(*args):
            case.state["version"] += 1
            yield
    case.m.metadata_lease = changed
    with pytest.raises(ValueError, match="State changed"):
        adapter.execute(case.m, case.compiler, case.args)
    assert not (case.target/".temp/successor").exists()
    assert case.lease == {"entered": 1, "released": 1}


def test_partial_copy_failure_retained_and_context_released(case):
    def fail(path, raw, mode):
        path.write_bytes(b"partial")
        raise OSError("injected copy failure")
    case.m.exclusive_bytes = fail
    with pytest.raises(OSError, match="injected copy failure"):
        adapter.execute(case.m, case.compiler, case.args)
    assert (case.target/next(iter(case.payloads))).read_bytes() == b"partial"
    assert (case.target/case.args.attempt/"INTENT.json").is_file()
    assert not (case.target/case.args.attempt/"COPIED.json").exists()
    assert case.lease == {"entered": 1, "released": 1}


def test_pinned_loader_rejects_changed_source(tmp_path):
    path = tmp_path/"source.py"
    path.write_text("raise AssertionError('must not execute')")
    with pytest.raises(ValueError, match="Module pin differs"):
        adapter.load(path, "0"*64, "unused")


def test_untracked_canonical_pair_is_preserved(case):
    old = case.m.git
    names = [str(p.relative_to(case.target))
             for p in (case.canonical, case.canonical.with_suffix(".md"))]
    def git(*args):
        if "--others" in args:
            return b"".join(name.encode()+b"\0" for name in names)
        if "status" in args:
            return b"".join(("?? "+name+"\n").encode() for name in names)
        return old(*args)
    case.m.git = git
    result = adapter.execute(case.m, case.compiler, case.args)
    assert result["files_copied"] == 10
    assert case.canonical.read_bytes() == b"historical canonical bytes"


@pytest.mark.parametrize("kind", ["tracked", "untracked", "hidden"])
def test_unrelated_target_changes_are_not_admitted(case, kind):
    old = case.m.git
    def git(*args):
        if kind == "tracked" and "diff" in args:
            return b"tracked change"
        if kind == "untracked" and "--others" in args:
            return b"unrelated.txt\0"
        if kind == "hidden" and "-v" in args:
            return b"S hidden.txt\n"
        return old(*args)
    case.m.git = git
    with pytest.raises(ValueError):
        adapter.execute(case.m, case.compiler, case.args)
    assert not (case.target/".temp/successor").exists()
    assert case.lease["entered"] == 0


def test_canonical_membership_drift_refuses_stale_plan(case):
    extra = case.canonical.parent.parent/"extra"
    extra.mkdir()
    (extra/"review.yaml").write_bytes(b"new pair")
    (extra/"review.md").write_bytes(b"new pair")
    with pytest.raises(ValueError, match="Exact reviewed intake plan"):
        adapter.execute(case.m, case.compiler, case.args)
    assert case.lease["entered"] == 0


def test_incomplete_untracked_canonical_pair_refuses(case):
    case.canonical.with_suffix(".md").unlink()
    old = case.m.git
    name = str(case.canonical.relative_to(case.target)).encode()+b"\0"
    case.m.git = lambda *a: name if "--others" in a else old(*a)
    with pytest.raises(ValueError, match="Unexpected untracked"):
        adapter.execute(case.m, case.compiler, case.args)
    assert case.lease["entered"] == 0


def test_index_drift_with_restored_working_bytes_is_rejected(case):
    old = case.m.git
    case.m.git = lambda *a: b"staged-only edit" if "--cached" in a else old(*a)
    with pytest.raises(ValueError, match="Target index must remain unchanged"):
        adapter.execute(case.m, case.compiler, case.args)
    assert case.lease["entered"] == 0
    assert not (case.target/".temp/successor").exists()
