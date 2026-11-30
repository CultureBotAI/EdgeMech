"""Offline task-identity regressions for prospective readiness, issues220/228."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/adhoc"))
SPEC = importlib.util.spec_from_file_location(
    "existing_task_identity", ROOT / "scripts/adhoc/identify_m5_worker_20261116.py")
IDENTITY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IDENTITY)
SESSION = "11111111-1111-4111-8111-111111111111"
TURN = "22222222-2222-4222-8222-222222222222"
OTHER = "33333333-3333-4333-8333-333333333333"


def expected():
    return {"session_id": SESSION, "turn_id": TURN, "model": "fixture-model",
            "effort": "high", "cwd": "/fixture/native-session"}


def event(kind, timestamp, **payload):
    return {"type": kind, "timestamp": timestamp, "payload": payload}


def entries():
    return [
        event("session_meta", "2026-11-29T10:00:00Z",
              id=SESSION, cwd="/fixture/native-session", private="DO_NOT_EMIT"),
        event("turn_context", "2026-11-29T10:01:00Z", turn_id=OTHER,
              model="older-model", effort="low", cwd="/fixture/native-session"),
        event("event_msg", "2026-11-29T10:02:00.001Z", type="task_started", turn_id=TURN),
        event("turn_context", "2026-11-29T10:02:00.002Z", turn_id=TURN,
              model="fixture-model", effort="high", cwd="/fixture/native-session"),
        event("response_item", "2026-11-29T10:02:01Z", content="DO_NOT_EMIT"),
        event("turn_context", "2026-11-29T10:02:02Z", turn_id=TURN,
              model="fixture-model", reasoning_effort="high", cwd="/fixture/native-session"),
        event("event_msg", "2026-11-29T10:03:00.003Z", type="task_complete",
              turn_id=TURN, last_agent_message="DO_NOT_EMIT"),
    ]


def encode(value):
    return b"".join((json.dumps(item, ensure_ascii=False) + "\n").encode() for item in value)


def test_completed_existing_task_is_identity_not_a_child_exit_or_readiness():
    raw = encode(entries())
    result = IDENTITY.identify_existing_task(raw, expected())
    assert result["schema"] == "edgemech-existing-worker-task/v1"
    assert result["session_id"] == SESSION and result["turn_id"] == TURN
    assert result["model"] == "fixture-model" and result["effort"] == "high"
    assert result["native_prefix"] == {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    assert [item["line"] for item in result["records"]] == [1, 3, 4, 6, 7]
    for item in result["records"]:
        selected = raw[item["byte_start"]:item["byte_end"]]
        assert hashlib.sha256(selected).hexdigest() == item["sha256"]
    assert not {"exit_code", "worker_pid", "status", "credential_available"} & result.keys()
    assert "not_readiness" in result["scope"] and "DO_NOT_EMIT" not in json.dumps(result)


@pytest.mark.parametrize("field,value", [
    ("session_id", OTHER), ("turn_id", OTHER), ("model", "wrong-model"),
    ("effort", "low"), ("cwd", "/different/native-session"),
])
def test_expected_identity_cannot_be_rebound(field, value):
    binding = expected()
    binding[field] = value
    with pytest.raises(ValueError):
        IDENTITY.identify_existing_task(encode(entries()), binding)


@pytest.mark.parametrize("field,value", [
    ("session_id", {"id": SESSION}), ("turn_id", ["prose"]), ("model", "a sentence with spaces"),
    ("model", "configured_default"), ("model", "unknown"), ("effort", {"level": "high"}),
    ("effort", "invented"), ("cwd", "relative"), ("cwd", "/root/../other"),
    ("cwd", "/fixture//native-session"), ("cwd", ["/fixture"]),
])
def test_malformed_private_binding_rejected_without_structural_prose(field, value):
    binding = expected()
    binding[field] = value
    with pytest.raises(ValueError):
        IDENTITY.identify_existing_task(encode(entries()), binding)


@pytest.mark.parametrize("damage", [
    "missing_metadata", "duplicate_metadata", "wrong_metadata", "missing_start", "duplicate_start",
    "missing_context", "context_before_start", "context_wrong_turn", "model_drift", "effort_drift",
    "cwd_drift", "missing_effort", "conflicting_effort_fields", "missing_complete",
    "wrong_complete", "interleaved_start", "failed", "aborted", "earlier_finish",
    "earlier_context", "earlier_start", "trailing_record", "fake_process_exit",
])
def test_task_boundary_and_identity_mutants_never_pass(damage):
    value = entries()
    if damage == "missing_metadata":
        value.pop(0)
    elif damage == "duplicate_metadata":
        value.insert(1, value[0].copy())
    elif damage == "wrong_metadata":
        value[0]["payload"]["id"] = OTHER
    elif damage == "missing_start":
        value.pop(2)
    elif damage == "duplicate_start":
        value.insert(3, value[2].copy())
    elif damage == "missing_context":
        value = [item for item in value if item["type"] != "turn_context"]
    elif damage == "context_before_start":
        value[2], value[3] = value[3], value[2]
    elif damage == "context_wrong_turn":
        value[5]["payload"]["turn_id"] = OTHER
    elif damage == "model_drift":
        value[5]["payload"]["model"] = "changed-model"
    elif damage == "effort_drift":
        value[5]["payload"]["reasoning_effort"] = "low"
    elif damage == "cwd_drift":
        value[5]["payload"]["cwd"] = "/changed"
    elif damage == "missing_effort":
        del value[3]["payload"]["effort"]
    elif damage == "conflicting_effort_fields":
        value[3]["payload"]["reasoning_effort"] = "low"
    elif damage == "missing_complete":
        value.pop()
    elif damage == "wrong_complete":
        value[-1]["payload"]["turn_id"] = OTHER
    elif damage == "interleaved_start":
        value.insert(4, event("event_msg", "2026-11-29T10:02:00.004Z",
                              type="task_started", turn_id=OTHER))
    elif damage in {"failed", "aborted"}:
        value.insert(4, event("event_msg", "2026-11-29T10:02:00.004Z",
                              type="task_failed" if damage == "failed" else "turn_aborted",
                              turn_id=TURN))
    elif damage == "earlier_finish":
        value[-1]["timestamp"] = "2026-11-29T10:02:00.001Z"
    elif damage == "earlier_context":
        value[5]["timestamp"] = "2026-11-29T10:02:00.001Z"
    elif damage == "earlier_start":
        value[2]["timestamp"] = "2026-11-29T09:00:00Z"
    elif damage == "trailing_record":
        value.append(event("response_item", "2026-11-29T10:03:01Z", content="later"))
    elif damage == "fake_process_exit":
        value[-1]["payload"] = {"type": "process_exited", "exit_code": 0, "turn_id": TURN}
    with pytest.raises(ValueError):
        IDENTITY.identify_existing_task(encode(value), expected())


@pytest.mark.parametrize("stamp", [
    "2026-11-29T10:03:00.0030001Z", "2026-11-29T10:03:00",
    "2026-11-29", "2026-11-29T25:03:00Z", "2026-02-30T10:03:00Z",
    None, {"time": "2026-11-29T10:03:00Z"},
])
def test_invalid_or_overprecision_time_is_not_silently_truncated(stamp):
    value = entries()
    value[-1]["timestamp"] = stamp
    with pytest.raises(ValueError):
        IDENTITY.identify_existing_task(encode(value), expected())


def test_timezone_comparison_preserves_actual_chronology():
    value = entries()
    value[-1]["timestamp"] = "2026-11-29T11:03:00.003+01:00"
    assert IDENTITY.identify_existing_task(encode(value), expected())["completed_at"].endswith("+01:00")


@pytest.mark.parametrize("raw", [
    b"", b'{"type":"x","payload":{}}',
    b'{"type":"x","type":"session_meta","payload":{}}\n',
    b'{"type":"x","payload":{},"number":NaN}\n',
    b'{"type":"x","payload":{},"number":Infinity}\n',
    b'{"type":"x","payload":[]}\n', b"[]\n", b"\xff\n",
])
def test_malformed_jsonl_and_duplicate_keys_rejected(raw):
    with pytest.raises(ValueError):
        IDENTITY.identify_existing_task(raw, expected())


def test_prefix_size_limit_is_checked_before_parsing(monkeypatch):
    raw = encode(entries())
    monkeypatch.setattr(IDENTITY, "MAX_NATIVE_PREFIX", len(raw) - 1)
    with pytest.raises(ValueError, match="bounded"):
        IDENTITY.identify_existing_task(raw, expected())


def test_unknown_expected_fields_do_not_become_output_claims():
    binding = {**expected(), "credential_available": True}
    with pytest.raises(ValueError, match="Exact private"):
        IDENTITY.identify_existing_task(encode(entries()), binding)


@pytest.mark.parametrize("cwd", ["/fixture/\u0000identity", "/fixture/\nidentity", "//fixture/native-session"])
def test_invalid_cwd_rejected_even_when_native_and_expected_values_match(cwd):
    binding, value = expected(), entries()
    binding["cwd"] = cwd
    for item in value:
        if "cwd" in item["payload"]:
            item["payload"]["cwd"] = cwd
    with pytest.raises(ValueError, match="working directory"):
        IDENTITY.identify_existing_task(encode(value), binding)


def test_active_preflight_is_not_completed_identity():
    raw = encode(entries()[:-1])
    result = IDENTITY.identify_existing_task(raw, expected(), completed=False)
    assert result["task_status"] == "active" and result["completed_at"] is None
    with pytest.raises(ValueError, match="missing"):
        IDENTITY.identify_existing_task(raw, expected())


def test_completed_task_cannot_be_reused_as_active_preflight():
    with pytest.raises(ValueError, match="already completed"):
        IDENTITY.identify_existing_task(encode(entries()), expected(), completed=False)


@pytest.mark.parametrize("mode", [None, 0, 1, "completed"])
def test_completion_mode_must_be_boolean(mode):
    with pytest.raises(ValueError, match="completion mode"):
        IDENTITY.identify_existing_task(encode(entries()), expected(), completed=mode)


@pytest.fixture
def native_file(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    path = sessions / f"rollout-fixture-{SESSION}.jsonl"
    path.write_bytes(encode(entries()))
    return sessions, path


def test_capture_completed_prefix_excludes_later_turn_and_returns_pinned_bytes(native_file):
    sessions, path = native_file
    raw = path.read_bytes()
    path.write_bytes(raw + encode([event("event_msg", "2026-11-29T10:04:00Z",
                                       type="task_started", turn_id=OTHER)]))
    copied, actor, source = IDENTITY.capture_existing_task(path, sessions, expected(), completed=True)
    assert copied == raw and actor["task_status"] == "completed"
    assert source["captured_fd_size"] == path.stat().st_size
    assert source["inode"] == path.stat().st_ino
    assert actor["native_prefix"]["sha256"] == hashlib.sha256(copied).hexdigest()


def test_capture_active_prefix_ignores_only_unterminated_tail(native_file):
    sessions, path = native_file
    raw = encode(entries()[:-1])
    path.write_bytes(raw + b'{"type":"response_item","payload":')
    copied, actor, _ = IDENTITY.capture_existing_task(path, sessions, expected(), completed=False)
    assert copied == raw and actor["task_status"] == "active"


@pytest.mark.parametrize("damage", ["symlink", "symlink_parent", "fifo", "directory", "empty",
                                    "wrong_filename", "wrong_root", "malformed_complete_line"])
def test_capture_rejects_indirect_nonregular_or_unbound_inputs(native_file, tmp_path, damage):
    sessions, path = native_file
    if damage == "symlink":
        target = sessions / "retained"
        path.rename(target)
        path.symlink_to(target)
    elif damage == "symlink_parent":
        alias = tmp_path / "alias"
        alias.symlink_to(sessions, target_is_directory=True)
        sessions, path = alias, alias / path.name
    elif damage in {"fifo", "directory"}:
        path.unlink()
        if damage == "fifo":
            IDENTITY.os.mkfifo(path)
        else:
            path.mkdir()
    elif damage == "empty":
        path.write_bytes(b"")
    elif damage == "wrong_filename":
        replacement = path.with_name("other.jsonl")
        path.rename(replacement)
        path = replacement
    elif damage == "wrong_root":
        sessions = tmp_path / "another"
        sessions.mkdir()
    elif damage == "malformed_complete_line":
        path.write_bytes(encode(entries()[:-1]) + b"not-json\n")
    with pytest.raises((ValueError, OSError)):
        IDENTITY.capture_existing_task(path, sessions, expected(), completed=True)


def test_capture_rejects_owner_mismatch_before_read(native_file, monkeypatch):
    sessions, path = native_file
    monkeypatch.setattr(IDENTITY.os, "geteuid", lambda: path.stat().st_uid + 1)
    with pytest.raises(ValueError, match="owned regular"):
        IDENTITY.capture_existing_task(path, sessions, expected(), completed=True)


def test_capture_rejects_replaced_file_and_closes_descriptor(native_file, monkeypatch):
    sessions, path = native_file
    original_read, original_close = IDENTITY.os.read, IDENTITY.os.close
    closed, replaced = [], []

    def read(fd, size):
        raw = original_read(fd, size)
        if not replaced:
            old = path.with_name("preserved-old.jsonl")
            path.rename(old)
            path.write_bytes(old.read_bytes())
            replaced.append(old)
        return raw

    def close(fd):
        closed.append(fd)
        return original_close(fd)

    monkeypatch.setattr(IDENTITY.os, "read", read)
    monkeypatch.setattr(IDENTITY.os, "close", close)
    with pytest.raises(ValueError, match="identity changed"):
        IDENTITY.capture_existing_task(path, sessions, expected(), completed=True)
    assert len(closed) == 1 and replaced[0].is_file()


def test_capture_tolerates_append_without_reading_new_bytes(native_file, monkeypatch):
    sessions, path = native_file
    original_read, appended = IDENTITY.os.read, []
    before = path.read_bytes()

    def read(fd, size):
        raw = original_read(fd, size)
        if not appended:
            with path.open("ab") as stream:
                stream.write(encode([event("event_msg", "2026-11-29T10:04:00Z",
                                          type="task_started", turn_id=OTHER)]))
            appended.append(True)
        return raw

    monkeypatch.setattr(IDENTITY.os, "read", read)
    raw, actor, source = IDENTITY.capture_existing_task(path, sessions, expected(), completed=True)
    assert raw == before and actor["native_prefix"]["bytes"] == len(before)
    assert source["captured_fd_size"] == len(before) < path.stat().st_size
