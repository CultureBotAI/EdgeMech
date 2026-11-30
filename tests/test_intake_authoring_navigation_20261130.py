"""Offline adapter boundary tests with mocked maintained primitives and lease."""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_calibration_round import round_inputs
from test_m5_scientific_invocation import contract
from test_prepare_authoring_navigation_20261130 import compiler, successor

from edgemech.census import _read_handle

SOURCE = Path(__file__).resolve().parents[1] / "scripts/adhoc/intake_authoring_navigation_20261130.py"
spec = importlib.util.spec_from_file_location("navigation_intake_test", SOURCE)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def require(value, message):
    if not value:
        raise ValueError(message)


@pytest.fixture
def case(tmp_path, monkeypatch):
    owner = tmp_path
    source = owner / ".temp/restart-20261120/source"
    source.mkdir(parents=True)
    rounds = round_inputs.__wrapped__(source, monkeypatch)
    original_contract = contract.__wrapped__(rounds, monkeypatch)
    fixture = successor.__wrapped__(original_contract, monkeypatch)
    _, request_value, request, pin, *_ = fixture
    # Real immutable compiler output is created while both reviewer sessions are
    # absent. The donor is then frozen once; B must receive those exact bytes.
    request_sha = pin()
    prepared = compiler.prepare(request, request_sha)
    compiler.prepare(request, request_sha, write=True,
                     expected_plan_sha256=prepared["plan_sha256"])
    planned = prepared["plan"]
    bundle = Path(planned["output_root"])
    donor, target = [Path(v["workdir"]) for v in request_value["reviewers"]]
    for root in (donor, target):
        for member in planned["original_members"]:
            destination = root/member["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source/member["path"], destination)
    payloads = {row["path"]: (bundle/"files"/row["path"]).read_bytes()
                for row in planned["files"]}
    for name, raw in payloads.items():
        path = donor/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    prefix = str(Path(planned["future_manifest"]).parent)
    rounds[0].freeze(donor, prefix+"/freeze-config.json", planned["future_manifest"])
    finalized = donor/planned["future_manifest"]
    package_root = target/".temp"/planned["package_id"]
    member = next(v for v in planned["original_members"] if v["path"] == "authority.txt")
    canon = target / "reviews/structured/existing/review.yaml"
    canon.parent.mkdir(parents=True)
    canon.write_bytes(b"historical canonical bytes")
    canon.with_suffix(".md").write_bytes(b"historical Markdown bytes")
    history = target / ".temp/historical/failed.json"
    history.parent.mkdir(parents=True)
    history.write_bytes(b'{"scientific_success":false}')
    compiler_path, intake_path = Path(compiler.__file__), source / "intake.py"
    intake_path.write_bytes(b"intake fixture")
    args = SimpleNamespace(owner=owner, target=target, owner_head="1"*40, source_head="2"*40,
                           target_head="3"*40, request=request,
                           request_sha256=adapter.digest(request.read_bytes()),
                           compiler=compiler_path, compiler_sha256=adapter.digest(compiler_path.read_bytes()),
                           intake_module=intake_path, intake_module_sha256=adapter.digest(intake_path.read_bytes()),
                           bundle_plan_sha256=prepared["plan_sha256"],
                           completion_sha256=adapter.digest((bundle / "completion.json").read_bytes()),
                           attempt=".temp/authoring-intake-fixture", protected_path=[".temp/historical"],
                           finalized_root=donor, finalized_head="4"*40,
                           finalized_manifest_sha256=adapter.digest(finalized.read_bytes()),
                           verify_frozen=False,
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
    result = adapter.execute(m, compiler, args)
    args.apply, args.expected_plan_sha256 = True, result["plan_sha256"]
    return SimpleNamespace(m=m, compiler=compiler, args=args, target=target, bundle=bundle,
                           state=state, lease=lease, payloads=payloads, member=member,
                           canonical=canon, history=history, donor=donor, source=source,
                           finalized=finalized, planned=planned, package_root=package_root,
                           a_session=donor/".temp"/planned["package_id"]/"reviewer-a")


def test_actual_adapter_plan_and_copy_preserve_old_bytes(case):
    assert case.lease["entered"] == 0
    original = case.canonical.read_bytes(), case.history.read_bytes()
    result = adapter.execute(case.m, case.compiler, case.args)
    assert result["files_copied"] == 11 and result["metadata_context_released"]
    assert result["scientific_authorization"] is False
    assert (case.canonical.read_bytes(), case.history.read_bytes()) == original
    for name, raw in case.payloads.items():
        assert (case.target/name).read_bytes() == raw
        assert (case.target/name).stat().st_mode & 0o777 == 0o400
    assert case.lease == {"entered": 1, "released": 1}
    assert (case.target/case.planned["future_manifest"]).read_bytes() == case.finalized.read_bytes()
    case.args.apply, case.args.verify_frozen = False, True
    assert adapter.execute(case.m, case.compiler, case.args)["mutation"] is False
    case.args.apply, case.args.verify_frozen = True, False
    with pytest.raises(ValueError, match="Existing output"):
        adapter.execute(case.m, case.compiler, case.args)


@pytest.mark.parametrize("kind", ["original", "payload", "completion", "history", "canonical"])
def test_drift_is_rejected_before_any_write(case, kind):
    path = {"original": case.target/case.member["path"],
            "payload": case.bundle/"files"/next(iter(case.payloads)),
            "completion": case.bundle/"completion.json", "history": case.history,
            "canonical": case.canonical}[kind]
    path.chmod(0o600)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        adapter.execute(case.m, case.compiler, case.args)
    assert not case.package_root.exists() and case.lease["entered"] == 0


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
    assert not case.package_root.exists()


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
    assert not case.package_root.exists()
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
    assert result["files_copied"] == 11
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
    assert not case.package_root.exists()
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
    assert not case.package_root.exists()


def test_completed_a_then_b_uses_exact_saved_bundle_and_one_manifest(case):
    bundle_before = [(case.bundle/name).read_bytes() for name in ("plan.json", "completion.json")]
    manifest_before = case.finalized.read_bytes()
    case.a_session.mkdir()
    report = case.a_session/"FINAL_REPORT.md"
    report.write_bytes(b"Completed A fixture result: never a B input")
    with pytest.raises(ValueError, match="Occupied reviewer session"):
        case.compiler.compile_bundle(case.args.request, case.args.request_sha256,
                                     existing_output=True)
    # The original producer remains unchanged. Reintroducing its global freshness
    # check here must fail at the occupied A session, not at fixture construction.
    result = adapter.execute(case.m, case.compiler, case.args)
    assert result["files_copied"] == 11
    assert case.finalized.read_bytes() == manifest_before
    assert (case.target/case.planned["future_manifest"]).read_bytes() == manifest_before
    assert [(case.bundle/name).read_bytes() for name in ("plan.json", "completion.json")] == bundle_before
    assert report.read_bytes() == b"Completed A fixture result: never a B input"
    assert not (case.package_root/"reviewer-a").exists()
    case.args.apply, case.args.verify_frozen = False, True
    compared = adapter.execute(case.m, case.compiler, case.args)
    assert compared["plan"]["finalized_manifest_companion"]["sha256"] == adapter.digest(manifest_before)
    assert compared["plan"]["native_freeze_required"] is False


@pytest.mark.parametrize("field", ["sha256", "role", "version", "evidence_ids"])
def test_companion_cannot_rebind_original_member_even_with_new_manifest_pin(case, field):
    frozen = json.loads(case.finalized.read_bytes())
    item = next(v for v in frozen["files"] if v["path"] == case.member["path"])
    item[field] = {"sha256": "0"*64, "role": "evidence", "version": "changed",
                   "evidence_ids": ["substituted-id"]}[field]
    case.finalized.chmod(0o600)
    case.finalized.write_bytes(adapter.encoded(frozen))
    case.args.finalized_manifest_sha256 = adapter.digest(case.finalized.read_bytes())
    with pytest.raises(ValueError, match="member tuple changed"):
        adapter.execute(case.m, case.compiler, case.args)
    assert not case.package_root.exists() and case.lease["entered"] == 0


@pytest.mark.parametrize("field", ["round_id", "package_purpose", "cases", "presentations", "thresholds_changed"])
def test_companion_cannot_change_cohort_or_purpose(case, field):
    frozen = json.loads(case.finalized.read_bytes())
    frozen[field] = "changed"
    case.finalized.chmod(0o600)
    case.finalized.write_bytes(adapter.encoded(frozen))
    case.args.finalized_manifest_sha256 = adapter.digest(case.finalized.read_bytes())
    with pytest.raises(ValueError, match="cohort, presentation or purpose changed"):
        adapter.execute(case.m, case.compiler, case.args)
    assert not case.package_root.exists()


@pytest.mark.parametrize("kind", ["recorded-input", "donor-member", "manifest"])
def test_completed_replay_rejects_drift_without_recompiling(case, kind):
    path = {"recorded-input": case.source/case.member["path"],
            "donor-member": case.donor/case.member["path"], "manifest": case.finalized}[kind]
    path.chmod(0o600)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Input hash differs"):
        adapter.execute(case.m, case.compiler, case.args)
    assert not case.package_root.exists() and case.lease["entered"] == 0


def test_target_session_stays_fresh_even_in_comparison_mode(case):
    adapter.execute(case.m, case.compiler, case.args)
    (case.package_root/"reviewer-b").mkdir()
    case.args.apply, case.args.verify_frozen = False, True
    with pytest.raises(ValueError, match="Occupied target reviewer"):
        adapter.execute(case.m, case.compiler, case.args)


def test_first_intake_without_companion_still_requires_native_freeze(case):
    case.args.finalized_root = case.args.finalized_head = case.args.finalized_manifest_sha256 = None
    case.args.apply = False
    plan = adapter.execute(case.m, case.compiler, case.args)
    assert plan["plan"]["native_freeze_required"] is True
    assert plan["plan"]["finalized_manifest_companion"] is None
    case.args.apply, case.args.expected_plan_sha256 = True, plan["plan_sha256"]
    assert adapter.execute(case.m, case.compiler, case.args)["files_copied"] == 10
    assert not (case.target/case.planned["future_manifest"]).exists()


@pytest.mark.parametrize("omitted", ["finalized_root", "finalized_head", "finalized_manifest_sha256"])
def test_incomplete_finalized_binding_refuses_before_copy(case, omitted):
    setattr(case.args, omitted, None)
    with pytest.raises(ValueError, match="Complete finalized manifest binding required"):
        adapter.execute(case.m, case.compiler, case.args)
    assert not case.package_root.exists() and case.lease["entered"] == 0


@pytest.mark.parametrize("mutation,selection,distinction", [
    ("old-global-freshness", "test_completed_a_then_b_uses_exact_saved_bundle_and_one_manifest",
     "Occupied reviewer session"),
    ("missing-companion-pin", "test_incomplete_finalized_binding_refuses_before_copy[finalized_manifest_sha256]",
     "DID NOT RAISE"),
])
def test_repaired_distinctions_detect_old_guards_in_fresh_pytest(tmp_path, mutation, selection, distinction):
    """Durable isolated negatives; neither mutation touches a live source/input."""
    root = SOURCE.parents[2]
    raw = SOURCE.read_text()
    if mutation == "old-global-freshness":
        old = "    planned, payloads, inputs = completed_bundle(m, compiler, args, request)"
        new = ("    compiler.compile_bundle(args.request, args.request_sha256, existing_output=True)\n"
               + old)
    else:
        old = ('    m.require(all(v is None for v in companion_binding) or all(companion_binding),\n'
               '              "Complete finalized manifest binding required")')
        new = "    # Offline mutant: omit required finalized-manifest pin guard."
    assert raw.count(old) == 1
    mutant = tmp_path/"mutant"
    module = mutant/"scripts/adhoc"/SOURCE.name
    module.parent.mkdir(parents=True)
    module.write_text(raw.replace(old, new))
    test = mutant/"tests"/Path(__file__).name
    test.parent.mkdir()
    test.write_bytes(Path(__file__).read_bytes())
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": os.pathsep.join((str(root/"src"), str(root/"tests")))}
    result = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", str(test)+"::"+selection,
                             "--basetemp", str(tmp_path/"fixtures"), "-o",
                             "cache_dir="+str(tmp_path/"cache")],
                            cwd=root, env=env, capture_output=True, timeout=90)
    (tmp_path/"negative.stdout").write_bytes(result.stdout)
    (tmp_path/"negative.stderr").write_bytes(result.stderr)
    assert result.returncode == 1
    assert b"1 failed" in result.stdout and b"ERROR at setup" not in result.stdout
    assert distinction.encode() in result.stdout
