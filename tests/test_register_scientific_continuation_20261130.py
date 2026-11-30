"""Offline continuation boundaries; no reviewer/canary/provider/SAVE is run."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/register_scientific_continuation_20261130.py"
SPEC = importlib.util.spec_from_file_location("continuation_tested", SCRIPT)
h = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(h)
THREAD = "00000000-0000-4000-8000-000000000001"
CONTEXT = {"model": "synthetic-model", "effort": "synthetic-effort",
           "approval_policy": "on-request", "sandbox_policy": {"type": "workspace-write"}}
TERMINAL = {"turn_id": "synthetic-turn", "timestamp": "2026-01-01T00:01:00Z"}


def put(path, raw=b"synthetic\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return {"path": str(path), "sha256": h.sha(raw)}


def history(root):
    return [
        {"type": "session_meta", "payload": {"id": THREAD, "cwd": str(root)}},
        {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "synthetic-turn"}},
        {"type": "turn_context",
         "payload": {**CONTEXT, "cwd": str(root), "turn_id": "synthetic-turn"}},
        {"type": "event_msg", "timestamp": TERMINAL["timestamp"],
         "payload": {"type": "task_complete", "turn_id": "synthetic-turn"}},
    ]


def lines(events):
    return b"".join(json.dumps(e).encode() + b"\n" for e in events)


def test_exact_completed_native_turn_is_accepted(tmp_path):
    assert h.terminal(lines(history(tmp_path)), THREAD, CONTEXT, TERMINAL, tmp_path)["thread_id"] == THREAD


@pytest.mark.parametrize("kind", ["active", "aborted", "identity", "cwd", "model", "policy", "turn"])
def test_different_or_active_native_context_refused(tmp_path, kind):
    events = history(tmp_path)
    if kind == "active":
        events.append({"type": "event_msg", "payload": {"type": "task_started", "turn_id": "new"}})
    elif kind == "aborted":
        events[-1]["payload"]["type"] = "turn_aborted"
    elif kind == "identity":
        events[0]["payload"]["id"] = "other"
    elif kind == "cwd":
        events[2]["payload"]["cwd"] = str(tmp_path / "other")
    elif kind == "model":
        events[2]["payload"]["model"] = "changed"
    elif kind == "policy":
        events[2]["payload"]["sandbox_policy"] = {"type": "different"}
    else:
        events[-1]["payload"]["turn_id"] = "other"
    with pytest.raises(ValueError):
        h.terminal(lines(events), THREAD, CONTEXT, TERMINAL, tmp_path)


def test_duplicate_keys_and_unpinned_inputs_refused(tmp_path):
    with pytest.raises(ValueError, match="Duplicate"):
        h.document(b'{"x":1,"x":2}')
    pin = put(tmp_path / "input")
    with pytest.raises(ValueError, match="Exact hash"):
        h.read(Path(pin["path"]), None)
    with pytest.raises(ValueError, match="Input bytes"):
        h.read(Path(pin["path"]), "0" * 64)


@pytest.mark.parametrize("kind", ["fifo", "symlink", "ancestor"])
def test_nonregular_input_refused_before_open(tmp_path, kind):
    target = tmp_path / "input"
    if kind == "fifo":
        os.mkfifo(target)
    elif kind == "symlink":
        real = tmp_path / "real"
        real.write_bytes(b"x")
        target.symlink_to(real)
    else:
        real = tmp_path / "real"
        real.mkdir()
        (real / "input").write_bytes(b"x")
        alias = tmp_path / "alias"
        alias.symlink_to(real, target_is_directory=True)
        target = alias / "input"
    with pytest.raises(ValueError):
        h.read(target, hashlib.sha256(b"x").hexdigest())


class Files:
    def __init__(self):
        self.entered = self.released = False
        self.before_enter = lambda: None
        self.refuse = False
        self.fail_copy = False

    @contextmanager
    def bounded(self, seconds):
        yield

    @contextmanager
    def metadata_lease(self, claw):
        if self.refuse:
            raise ValueError("lease refused")
        self.entered = True
        try:
            self.before_enter()
            yield
        finally:
            self.released = True

    def read_regular(self, path):
        assert stat.S_ISREG(path.lstat().st_mode)
        return path.read_bytes()

    def directory(self, path):
        h.require(path.is_dir() and not path.is_symlink(), "Invalid directory")
        return path

    def flush_directory(self, path):
        pass

    def exclusive_bytes(self, path, raw, mode):
        if self.fail_copy:
            raise OSError("injected copy failure")
        with path.open("xb") as stream:
            stream.write(raw)
        path.chmod(mode)

    def publish(self, path, value):
        self.exclusive_bytes(path, h.encoded(value), 0o400)

    def utc(self):
        return "synthetic-registration-time"


@pytest.fixture
def registered(tmp_path, monkeypatch):
    files = Files()
    owner = tmp_path
    root = owner / "clone"
    old = root / "session/worker"
    old.mkdir(parents=True)
    canonical = root / "reviews/structured/pair"
    put(old / "metadata.json", b"immutable previous metadata\n")
    put(canonical / "review.yaml")
    put(canonical / "review.md")
    producer = put(owner / "helper.py")
    caller_pin = put(owner / "caller.py")
    transport_pin = put(owner / "stage_science_clone_intake_20261129.py")
    member = put(root / "frozen/member")
    history_pin = put(owner / "history.jsonl", lines(history(root)))
    prompt = put(owner / "task.md")
    request = {"helper_sha256": producer["sha256"], "caller": caller_pin["path"],
               "history": history_pin, "prompt": prompt}
    request_raw = h.encoded(request)
    request_pin = put(owner / "request.json", request_raw)
    output = root / "session/continuation-first-01"
    protected = h.inventory(files, old) + h.inventory(files, root / "reviews/structured")
    monkeypatch.setattr(h, "HELPER", Path(producer["path"]))
    monkeypatch.setattr(h, "CALLER", caller_pin["sha256"])
    monkeypatch.setattr(h, "TRANSPORT", transport_pin["sha256"])
    state = {"changed": False}

    def check(*args):
        h.require(not state["changed"], "Owner changed")
    caller = SimpleNamespace(files=files, check_static=check,
                             require_runtime=lambda *a: None, runtime=lambda *a: {})
    plan = {"request": request, "input_pins": [member],
            "existing_invocation": {"session": {"output_root": str(old)}},
            "native": {"thread_id": THREAD}}
    args = SimpleNamespace(request=Path(request_pin["path"]),
                           request_sha256=request_pin["sha256"],
                           plan_sha256=h.sha(h.encoded(plan)), claw=owner)
    context = (caller, {}, None, owner, root, {}, None, output,
               protected, request_raw, Path(prompt["path"]).read_bytes())
    return args, plan, context, files, state


def test_registration_preserves_beforeimage_and_never_dispatches(registered):
    args, plan, context, files, _ = registered
    result = h.register(args, plan, context)
    output = context[7]
    assert result["status"] == "registered_not_dispatched"
    assert (output / "native-history-before.jsonl").read_bytes() == h.pin_read(plan["request"]["history"])
    assert sorted(p.name for p in output.iterdir()) == [
        "REGISTRATION.json", "TASK.md", "native-history-before.jsonl", "plan.json", "request.json"]
    assert files.entered and files.released


@pytest.mark.parametrize("kind", ["lease", "owner", "member", "history", "prompt", "canonical", "occupied"])
def test_registration_rechecks_changes_at_lease_boundary(registered, kind):
    args, plan, context, files, state = registered
    output = context[7]

    def change():
        if kind == "owner":
            state["changed"] = True
        elif kind in {"member", "history", "prompt"}:
            pin = plan["input_pins"][0] if kind == "member" else plan["request"][kind]
            Path(pin["path"]).write_bytes(b"changed after preflight")
        elif kind == "canonical":
            put(context[4] / "reviews/structured/extra")
        elif kind == "occupied":
            output.mkdir()
    files.before_enter = change
    files.refuse = kind == "lease"
    with pytest.raises(ValueError):
        h.register(args, plan, context)
    if kind != "occupied":
        assert not output.exists()
    if kind != "lease":
        assert files.released


def test_failed_copy_releases_context_and_preserves_partial_attempt(registered):
    args, plan, context, files, _ = registered
    files.fail_copy = True
    with pytest.raises(OSError, match="injected"):
        h.register(args, plan, context)
    assert context[7].is_dir()
    assert files.released
    files.fail_copy = False
    with pytest.raises(ValueError, match="occupied"):
        h.register(args, plan, context)


def test_stale_reviewed_plan_prevents_registration(registered):
    args, plan, context, files, _ = registered
    args.plan_sha256 = "0" * 64
    with pytest.raises(ValueError, match="Reviewed plan"):
        h.register(args, plan, context)
    assert not files.entered and not context[7].exists()
