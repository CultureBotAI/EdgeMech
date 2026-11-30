"""Offline external-caller boundaries, #220/#228, 2026-11-30.

Fresh children import the actual original three helpers from synthetic clones.
No provider, native reviewer, canary or canonical save is executed.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/adhoc/run_original_scientific_entry_20261130.py"
sys.path.insert(0, str(SCRIPT.parent))
SPEC = importlib.util.spec_from_file_location("original_entry_caller_tests", SCRIPT)
h = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(h)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def init(root):
    root.mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "remote", "add", "origin", h.files.ORIGIN)
    (root / ".gitignore").write_text(".temp/\n.venv/\n")
    git(root, "add", ".gitignore")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "Synthetic caller fixture")


def put(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return {"path": path.name, "sha256": sha(path)}


# This child uses a distinct H,S sequence and the unchanged original calibration
# import. Its fixture receipt is measured in a separate, fresh baseline child.
CHILD = r'''
import importlib
import importlib.util
import json
import pathlib
import sys
helper_path, root, mode = map(str, sys.argv[1:4])
root = pathlib.Path(root)
helper_path = pathlib.Path(helper_path)
sys.path.insert(0, str(helper_path.parent))
spec = importlib.util.spec_from_file_location("external_caller_fixture", helper_path)
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
sys.path[:] = [str(root / "scripts/adhoc"), str(root / "src"),
              *[p for p in sys.path if p not in
                {str(helper_path.parent), str(root / "scripts/adhoc"), str(root / "src")}]]
before = list(sys.path)
if mode == "baseline":
    worker = importlib.import_module(h.MODULES["launcher"])
    receipt = h.runtime(worker, root, {"codex_path": str(root / ".temp/codex-fixture")})
    print(json.dumps({"path": before, "receipt": receipt}))
else:
    baseline = json.loads((root / ".temp/baseline.json").read_text())
    pins = {name: {"path": rel, "sha256": h.files.digest((root / rel).read_bytes())}
            for name, rel in h.SOURCES.items()}
    if mode == "preloaded":
        sys.modules[h.MODULES["round"]] = object()
    if mode == "wrong-receipt":
        baseline["receipt"]["distributions_sha256"] = "0" * 64
    if mode == "wrong-path":
        baseline["path"][0], baseline["path"][1] = baseline["path"][1], baseline["path"][0]
    worker, _, result = h.normalize_imports(root, pins, baseline["receipt"], baseline["path"])
    if mode == "view-replay":
        # This is the real lazy dependency chain used by original reviewer_view,
        # not a mocked sys.path mutation. Older callers normalize only the first
        # round import, then this versioned view import changes their runtime.
        views = importlib.import_module("prepare_m5_future_views_20261117")
        packet = {
            "occurrence_id": "synthetic-occurrence",
            "original_assertion": {"predicate": "synthetic"},
            "endpoints": {
                "subject": {"id": "synthetic-a", "record": {}},
                "object": {"id": "synthetic-b", "record": {}},
            },
            "measurement_context": {}, "source_records": [],
        }
        view_path = ".temp/synthetic-view.json"
        (root / view_path).write_text(json.dumps(views.projection(packet)))
        rounds = sys.modules[h.MODULES["round"]]
        rounds.reviewer_view(root, {"reviewer_view_path": view_path}, packet,
                            {view_path,
                             "scripts/adhoc/prepare_m5_reviewer_views_20261116.py",
                             "scripts/adhoc/prepare_m5_round02_views_20261116.py",
                             "scripts/adhoc/prepare_m5_future_views_20261117.py"})
        current = h.runtime(worker, root, baseline["receipt"])
        h.require_runtime(worker, current, baseline["receipt"])
        assert list(sys.path) == baseline["path"]
        result["post_view_runtime"] = current
        result["post_view_path"] = list(sys.path)
    winner = importlib.import_module("precedence_probe").VALUE
    assert winner == "helper-directory"
    print(json.dumps(result))
'''


@pytest.fixture
def imported(tmp_path):
    root = tmp_path / "original"
    init(root)
    for rel in [*h.SOURCES.values(),
                "scripts/adhoc/prepare_m5_reviewer_views_20261116.py",
                "scripts/adhoc/prepare_m5_round02_views_20261116.py",
                "scripts/adhoc/prepare_m5_future_views_20261117.py",
                "scripts/adhoc/science_evidence_presentations_20261128.py",
                "scripts/adhoc/science_evidence_views_20261128.py"]:
        put(root / rel, (ROOT / rel).read_bytes())
    put(root / "uv.lock", b"synthetic immutable lock\n")
    put(root / ".temp/codex-fixture", b"not an executable; hashing only\n")
    put(root / "scripts/adhoc/precedence_probe.py", b'VALUE = "helper-directory"\n')
    put(root / "src/precedence_probe.py", b'VALUE = "source-directory"\n')
    put(root / "src/caller_fixture.egg-info/PKG-INFO",
        b"Metadata-Version: 2.1\nName: caller-fixture\nVersion: 1\n")
    # Commit synthetic source bytes so HEAD/runtime checks describe a real clone.
    git(root, "add", "scripts", "src", "uv.lock")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "Original fixture inputs")
    counter = 0

    def run(mode="normalize"):
        nonlocal counter
        counter += 1
        # Each subprocess gets a fresh cache, including during mutation checks.
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
               "PYTHONPYCACHEPREFIX": str(tmp_path / ("cache-" + str(counter))),
               "PYTHONPATH": str(ROOT / "src")}
        return subprocess.run([sys.executable, "-B", "-c", CHILD, str(SCRIPT), str(root), mode],
                              cwd=root, env=env, text=True, capture_output=True, timeout=30)

    baseline = run("baseline")
    assert baseline.returncode == 0, baseline.stderr
    put(root / ".temp/baseline.json", baseline.stdout.encode())
    return root, run, json.loads(baseline.stdout)


def test_fresh_process_actual_import_restores_complete_order_and_metadata(imported):
    root, run, baseline = imported
    result = run()
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed["before_path"] == observed["restored_path"] == baseline["path"]
    assert observed["after_import_path"] == [str(root / "src")] + baseline["path"]
    assert observed["runtime"] == baseline["receipt"]
    assert len(observed["runtime"]) == 14


def test_real_blinded_view_replay_preserves_pre_entry_runtime(imported):
    _, run, baseline = imported
    result = run("view-replay")
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed["post_view_path"] == baseline["path"]
    assert observed["post_view_runtime"] == baseline["receipt"]


@pytest.mark.parametrize("member,change,error", [
    ("view_original", "\nsys.path.append('unexpected-view-entry')\n",
     "Unexpected import path effect"),
    ("view_prior", "\nimport sys\nsys.path.insert(0, str(ROOT / 'src'))\n",
     "Unexpected versioned view import effect"),
    ("view_future", "\n__file__ = str(ROOT / 'wrong-view.py')\n",
     "Wrong original module origin"),
])
def test_versioned_view_import_effects_are_narrowly_bound(imported, member, change, error):
    root, run, _ = imported
    path = root / h.SOURCES[member]
    path.write_text(path.read_text() + change)
    result = run()
    assert result.returncode != 0 and error in result.stderr


@pytest.mark.parametrize("mode,error", [
    ("preloaded", "fresh process required"),
    ("wrong-receipt", "Original runtime differs: distributions_sha256"),
    ("wrong-path", "Original entry import path differs"),
])
def test_fresh_process_rejects_preloaded_or_changed_binding(imported, mode, error):
    _, run, _ = imported
    result = run(mode)
    assert result.returncode != 0 and error in result.stderr


@pytest.mark.parametrize("change,error", [
    ("\nsys.path.append('unexpected-extra-entry')\n", "Unexpected import path effect"),
    ("\nsys.path.insert(0, str(ROOT / 'src'))\n", "Unexpected import path effect"),
    ("\n__file__ = str(ROOT / 'wrong-original.py')\n", "Wrong original module origin"),
    ("\n(ROOT / 'src/caller_fixture.egg-info/PKG-INFO').write_text("
     "'Metadata-Version: 2.1\\nName: caller-fixture\\nVersion: 2\\n')\n",
     "Original runtime differs: distributions_sha256"),
])
def test_fresh_process_rejects_other_import_effects(imported, change, error):
    root, run, _ = imported
    path = root / h.SOURCES["round"]
    path.write_text(path.read_text() + change)
    result = run()
    assert result.returncode != 0 and error in result.stderr


@pytest.mark.parametrize("before,after", [
    (["H", "S"], ["S", "H"]),  # Historical keep-first counterfactual changes precedence.
    (["H", "S"], ["S", "S", "H", "S"]),
    (["H", "S", "S"], ["S", "H", "S", "S"]),
    (["H"], ["S", "H"]),
])
def test_general_deduplication_is_not_an_admitted_path_change(before, after):
    with pytest.raises(ValueError):
        h.restore_exact_prepend(before, after, "S")


@pytest.fixture
def case(tmp_path, monkeypatch):
    owner = tmp_path / "owner"
    init(owner)
    root = owner / ".temp/original"
    init(root)
    caller = owner / "caller/scripts/adhoc/caller.py"
    transport = caller.with_name("transport.py")
    put(caller, b"synthetic source\n")
    put(transport, b"synthetic transport\n")
    for rel in h.SOURCES.values():
        put(root / rel, b"synthetic original module\n")
    put(root / ".temp/receipt.json", h.encoded({"git_head": git(root, "rev-parse", "HEAD")}))
    put(root / ".temp/manifest.json", b"{}\n")
    put(root / ".temp/plan.json", b"{}\n")
    (owner / ".temp/attempts").mkdir()
    git(owner, "add", "caller")
    git(owner, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "External fixture caller")
    git(root, "add", "scripts")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "Synthetic original source")
    # Receipt must refer to the final fixture HEAD.
    put(root / ".temp/receipt.json", h.encoded({"git_head": git(root, "rev-parse", "HEAD")}))

    def pin(rel):
        return {"path": rel, "sha256": sha(root / rel)}

    data = {
        "schema": h.SCHEMA, "owner": {"root": str(owner), "state": h.files.owner_state(
            owner, git(owner, "rev-parse", "HEAD"))}, "root": str(root),
        "head": git(root, "rev-parse", "HEAD"), "helper_sha256": sha(caller),
        "transport_sha256": sha(transport),
        "sources": {name: pin(rel) for name, rel in h.SOURCES.items()},
        "production_receipt": pin(".temp/receipt.json"),
        "manifest": pin(".temp/manifest.json"), "instruction_plan": pin(".temp/plan.json"),
        "reviewer_id": "reviewer-a", "invocation": {"path": ".temp/new.json", "sha256": None},
        "action": "prepare_invocation", "expected_entry_sys_path": ["H", "S"],
        "attempt": ".temp/attempts/new",
    }
    path = owner / ".temp/request.json"
    args = argparse.Namespace(request=path, request_sha256=None, plan_sha256=None)
    monkeypatch.setattr(h, "HELPER", caller)
    monkeypatch.setattr(h, "TRANSPORT", transport)
    monkeypatch.setattr(sys, "prefix", str(root / ".venv"))
    monkeypatch.chdir(root)

    def update():
        path.write_bytes(h.encoded(data))
        args.request_sha256 = sha(path)

    update()
    return SimpleNamespace(data=data, owner=owner, root=root, args=args, update=update,
                           attempt=owner / data["attempt"], caller=caller, transport=transport)


def test_request_is_read_only_and_binds_owner_originals_and_absent_outputs(case):
    data, owner, root, receipt, attempt = h.request(case.args)
    assert (data, owner, root, attempt) == (case.data, case.owner, case.root, case.attempt)
    assert receipt["git_head"] == case.data["head"]
    assert not attempt.exists() and not (root / ".temp/new.json").exists()


@pytest.mark.parametrize("member", [
    "helper", "transport", "launcher", "invocation", "round", "production_receipt",
    "manifest", "instruction_plan",
])
def test_changed_source_or_input_refuses_before_import(case, monkeypatch, member):
    path = {"helper": case.caller, "transport": case.transport}.get(member)
    if path is None:
        pin = case.data["sources"].get(member, case.data.get(member))
        path = case.root / pin["path"]
    path.write_bytes(path.read_bytes() + b"changed")
    monkeypatch.setattr(h, "normalize_imports", lambda *_: pytest.fail("imported changed source"))
    with pytest.raises(ValueError, match="hash differs|owner state differs|tracked state differs"):
        h.prepare(case.args)
    assert not case.attempt.exists()


@pytest.mark.parametrize("kind", ["output", "prompt", "broken-symlink", "attempt"])
def test_occupied_output_is_never_retried_or_overwritten(case, kind):
    path = case.attempt if kind == "attempt" else case.root / (
        ".temp/new.json.prompt.md" if kind == "prompt" else ".temp/new.json")
    if kind == "broken-symlink":
        path.symlink_to("absent-destination")
    else:
        path.write_bytes(b"retained original\n")
    before = path.readlink() if path.is_symlink() else path.read_bytes()
    with pytest.raises(ValueError, match="occupied|Symlink"):
        h.request(case.args)
    assert (path.readlink() if path.is_symlink() else path.read_bytes()) == before


@pytest.mark.parametrize("field", ["head", "owner", "interpreter", "cwd", "owner-shape"])
def test_wrong_state_or_execution_binding_refuses(case, monkeypatch, field):
    if field == "head":
        case.data["head"] = "0" * 40
    elif field == "owner":
        case.data["owner"]["state"]["index_sha256"] = "0" * 64
    elif field == "interpreter":
        monkeypatch.setattr(sys, "prefix", str(case.owner / "other-venv"))
    elif field == "cwd":
        monkeypatch.chdir(case.owner)
    else:
        del case.data["owner"]["state"]["head"]
    case.update()
    with pytest.raises(ValueError):
        h.request(case.args)
    assert not case.attempt.exists()


@pytest.mark.parametrize("kind", ["symlink", "fifo", "duplicate-json"])
def test_nonregular_or_ambiguous_request_is_refused(case, kind):
    path = case.args.request
    raw = path.read_bytes()
    path.unlink()
    if kind == "symlink":
        other = path.with_name("original.json")
        other.write_bytes(raw)
        path.symlink_to(other)
    elif kind == "fifo":
        os.mkfifo(path)
    else:
        path.write_bytes(b'{"schema":1,"schema":2}\n')
        case.args.request_sha256 = sha(path)
    with pytest.raises(ValueError, match="regular file|Duplicate JSON key"):
        h.request(case.args)


@pytest.mark.parametrize("member", ["owner", "clone", "receipt", "invocation"])
def test_final_guard_rechecks_state_and_pinned_inputs(case, member):
    if member == "owner":
        (case.owner / "concurrent-file").write_text("retained")
    elif member == "clone":
        (case.root / h.SOURCES["round"]).write_text("changed")
    elif member == "receipt":
        (case.root / ".temp/receipt.json").write_text("{}")
    else:
        case.data["action"] = "reviewer_plan"
        path = case.root / ".temp/new.json"
        path.write_bytes(b"{}\n")
        case.data["invocation"]["sha256"] = sha(path)
        case.update()
        path.write_bytes(b'{"changed":true}\n')
    with pytest.raises(ValueError):
        h.check_static(case.data, case.owner, case.root, case.args)


def boundary(case, monkeypatch, *, action="prepare_invocation", callback=None):
    """Only synthetic callbacks: test the real durable caller mutation boundary."""
    data, owner, root, _, attempt = h.request(case.args)
    data["action"] = action
    observed = []
    receipt = {"binding": "original"}
    worker = SimpleNamespace(RUNTIME_KEYS=("binding",))
    invoke = SimpleNamespace()

    def original(*args):
        observed.append(args)
        assert (attempt / "INTENT.json").is_file()
        if callback:
            return callback(*args)
        return {"synthetic": "original-result"} if action == "prepare_invocation" else 0

    invoke.prepare = original
    worker.launch = original
    monkeypatch.setattr(h, "runtime", lambda *_: dict(receipt))
    monkeypatch.setattr(h, "check_static", lambda *_: None)
    monkeypatch.setattr(sys, "path", list(data["expected_entry_sys_path"]))
    plan = {"fixture": "exact plan"}
    case.args.plan_sha256 = h.files.digest(h.encoded(plan))
    context = (data, owner, root, receipt, attempt, worker, invoke, "exact-launch-arguments")
    return plan, context, observed


@pytest.mark.parametrize("action", ["prepare_invocation", "reviewer_plan", "reviewer_run"])
def test_exact_original_entry_called_once_after_durable_intent(case, monkeypatch, action):
    plan, context, observed = boundary(case, monkeypatch, action=action)
    result = h.execute(case.args, plan, context)
    assert len(observed) == 1
    if action == "prepare_invocation":
        assert observed[0] == (case.root, ".temp/manifest.json", ".temp/plan.json",
                               "reviewer-a", ".temp/receipt.json", ".temp/new.json")
        assert result == {"synthetic": "original-result"}
    else:
        assert observed[0] == ("exact-launch-arguments",) and result == 0
    completed = json.loads((case.attempt / "COMPLETED.json").read_bytes())
    assert completed["exit_code"] == 0 and completed["original_result"] == result
    assert not (case.attempt / "FAILED.json").exists()
    with pytest.raises(FileExistsError):
        h.execute(case.args, plan, context)
    assert len(observed) == 1  # Same attempt cannot reenter the original function.


@pytest.mark.parametrize("failure", ["exception", "nonzero", "ending-runtime"])
def test_original_failure_or_changed_ending_is_preserved_without_retry(case, monkeypatch, failure):
    def callback(*_):
        (case.attempt / "original-partial").write_bytes(b"preserved")
        if failure == "exception":
            raise ValueError("synthetic original refusal")
        return 7 if failure == "nonzero" else 0

    plan, context, observed = boundary(
        case, monkeypatch, action="reviewer_run", callback=callback)
    if failure == "ending-runtime":
        monkeypatch.setattr(h, "runtime", lambda *_: {
            "binding": "changed" if observed else "original"})
    with pytest.raises(ValueError):
        h.execute(case.args, plan, context)
    failed = json.loads((case.attempt / "FAILED.json").read_bytes())
    assert failed["status"] == "failed_partial_preserved" and failed["retry_authorized"] is False
    assert (case.attempt / "original-partial").read_bytes() == b"preserved"
    assert not (case.attempt / "COMPLETED.json").exists() and len(observed) == 1


@pytest.mark.parametrize("change", ["plan", "owner", "path"])
def test_pre_entry_change_prevents_original_callback_and_reservation(case, monkeypatch, change):
    plan, context, observed = boundary(case, monkeypatch)
    if change == "plan":
        case.args.plan_sha256 = "0" * 64
    elif change == "owner":
        def changed(*_):
            raise ValueError("synthetic owner changed")
        monkeypatch.setattr(h, "check_static", changed)
    else:
        sys.path.reverse()
    with pytest.raises(ValueError):
        h.execute(case.args, plan, context)
    assert not observed and not case.attempt.exists()


def test_prepare_calls_actual_original_package_guard_before_any_output(case, monkeypatch):
    import run_m5_review_worker_20261116 as worker
    import scientific_invocation_20261117 as original

    # A hash-bound empty fixture manifest is invalid under the actual maintained
    # original verifier. Do not replace checked_plan or its package validation.
    monkeypatch.setattr(h, "normalize_imports",
                        lambda *_: (worker, original, {"runtime": {}}))
    with pytest.raises((ValueError, KeyError)):
        h.prepare(case.args)
    assert not case.attempt.exists()
    assert not (case.root / case.data["invocation"]["path"]).exists()


def test_prepare_calls_actual_original_receipt_guard_before_any_output(case, monkeypatch):
    import run_m5_review_worker_20261116 as worker

    invocation = SimpleNamespace(checked_plan=lambda *_: (
        {"sessions": [{"reviewer_id": "reviewer-a", "workdir": str(case.root),
                       "session_root": str(case.root / ".temp/session"),
                       "output_root": str(case.root / ".temp/session/output")}]}, {}, {}))
    monkeypatch.setattr(h, "normalize_imports",
                        lambda *_: (worker, invocation, {"runtime": {}}))
    # Deliberately use the real verify_receipt: the fixture is not a v3 PASS.
    with pytest.raises(ValueError, match="not a passing worker receipt"):
        h.prepare(case.args)
    assert not case.attempt.exists() and not (case.root / ".temp/session").exists()


@pytest.mark.parametrize("change", ["none", "path", "runtime"])
def test_plan_checks_runtime_after_original_replay(case, monkeypatch, change):
    current = {"binding": "original"}
    session = {"reviewer_id": "reviewer-a", "workdir": str(case.root),
               "session_root": str(case.root / ".temp/session"),
               "output_root": str(case.root / ".temp/session/output")}

    def replay(*_, **__):
        if change == "path":
            sys.path.insert(0, "unexpected-replay-entry")
        elif change == "runtime":
            current["binding"] = "changed"
        return {"synthetic": "read-only replay"}

    receipt = dict(current)
    worker = SimpleNamespace(RUNTIME_KEYS=("binding",), verify_receipt=replay,
                             child_environment=lambda _: {})
    invocation = SimpleNamespace(checked_plan=lambda *_: ({"sessions": [session]}, {}, {}))
    original_request = h.request

    def request(args):
        data, owner, root, _, attempt = original_request(args)
        return data, owner, root, receipt, attempt

    monkeypatch.setattr(h, "request", request)
    monkeypatch.setattr(sys, "path", list(case.data["expected_entry_sys_path"]))
    monkeypatch.setattr(h, "runtime", lambda *_: dict(current))
    monkeypatch.setattr(h, "normalize_imports",
                        lambda *_: (worker, invocation, {"runtime": dict(receipt)}))
    if change != "none":
        with pytest.raises(ValueError, match="Original replay changed import path|Original runtime"):
            h.prepare(case.args)
    else:
        result, _ = h.prepare(case.args)
        assert result["post_replay_runtime"] == receipt
        assert result["post_replay_path"] == case.data["expected_entry_sys_path"]
    assert not case.attempt.exists()
    assert not (case.root / ".temp/session").exists()

