#!/usr/bin/env python3
"""Read only the current launch's session/model identity from retained native logs.

2026-11-16, EdgeMech #180/#181/#187. Input: this worker's launcher events JSONL
and the native sessions directory. Output: identifiers, input hashes and matching
session path only; never messages, prompts, credentials or other session content.
No model/effort override, remote request, session continuation or scoring occurs.
The events file must be beneath this clone's private .temp directory. The native
log is selected by that file's sole thread.started UUID before reading any log.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime
from pathlib import Path

import calibration_round_20261116 as rounds

UUID = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")

# Prospective existing-worker identity primitive, UTC2026-11-29, issues220/228.
# Input is an exact retained native-log prefix ending at one completed task.
# Output is private identity evidence only, never readiness or process exit.
# Historical identify()/v1 launch-event behavior below remains unchanged.
TASK_SCHEMA = "edgemech-existing-worker-task/v1"
TASK_FIELDS = {"session_id", "turn_id", "model", "effort", "cwd"}
NATIVE_TIME = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?"
    r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")
EFFORTS = {"none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra"}
MAX_NATIVE_PREFIX = 512 * 1024 * 1024


def _native_time(value):
    rounds.require(isinstance(value, str) and NATIVE_TIME.fullmatch(value),
                   "Invalid native timestamp or unsupported fractional precision")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _native_constant(_value):
    raise ValueError("Nonfinite native JSON value")


def identify_existing_task(raw, expected, *, completed=True):
    """Bind a completed task without inventing an exit for its living process.

    This pure parser performs no file/network/process operation. The caller must
    retain and pin the original native-log prefix and independently bind its
    provenance; an arbitrary authored JSONL file is not authoritative telemetry.
    Only actual native metadata/context/task records are accepted. Conversation
    text and tool payloads never enter the result. No passing readiness receipt
    or credential/independence claim can be inferred from this identity record.
    """
    rounds.require(type(completed) is bool, "Explicit native task completion mode required")
    rounds.require(isinstance(expected, dict) and set(expected) == TASK_FIELDS,
                   "Exact private expected task bindings required")
    rounds.require(all(isinstance(expected[key], str) and UUID.fullmatch(expected[key])
                       for key in ("session_id", "turn_id")), "Invalid expected native identity")
    rounds.require(isinstance(expected["model"], str) and MODEL.fullmatch(expected["model"])
                   and expected["model"] not in {"unknown", "configured_default"},
                   "Actual expected model required")
    rounds.require(isinstance(expected["effort"], str) and expected["effort"] in EFFORTS,
                   "Actual expected reasoning effort required")
    cwd = expected["cwd"]
    rounds.require(isinstance(cwd, str) and not cwd.startswith("//")
                   and all(ord(char) >= 32 and ord(char) != 127 for char in cwd)
                   and Path(cwd).is_absolute()
                   and str(Path(cwd)) == cwd and ".." not in Path(cwd).parts,
                   "Canonical absolute native session working directory required")
    rounds.require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_NATIVE_PREFIX
                   and raw.endswith(b"\n"), "Complete bounded native-log prefix required")
    metadata = start = finish = previous = None
    contexts, records, offset = [], [], 0
    for number, line in enumerate(raw.splitlines(keepends=True), 1):
        rounds.require(finish is None, "Native prefix must end at the selected task completion")
        event = json.loads(line, object_pairs_hook=rounds.unique_object,
                           parse_constant=_native_constant)
        rounds.require(isinstance(event, dict) and isinstance(event.get("payload"), dict),
                       "Invalid native event envelope")
        payload = event["payload"]
        event_type, kind = event.get("type"), payload.get("type")
        selected = False
        if event_type == "session_meta":
            rounds.require(metadata is None and start is None
                           and payload.get("id") == expected["session_id"]
                           and payload.get("cwd") == cwd,
                           "Original native session metadata differs or repeats")
            metadata = _native_time(event.get("timestamp"))
            selected = True
        elif event_type == "event_msg" and kind == "task_started":
            if start is not None or payload.get("turn_id") == expected["turn_id"]:
                rounds.require(start is None and metadata is not None
                               and payload.get("turn_id") == expected["turn_id"],
                               "Repeated or interleaved native task")
                start = _native_time(event.get("timestamp"))
                rounds.require(metadata <= start, "Task precedes original native metadata")
                previous, selected = start, True
        elif event_type == "turn_context":
            if start is not None or payload.get("turn_id") == expected["turn_id"]:
                rounds.require(start is not None and payload.get("turn_id") == expected["turn_id"]
                               and payload.get("model") == expected["model"]
                               and payload.get("cwd") == cwd,
                               "Task context identity, model or native cwd differs")
                efforts = [payload[key] for key in ("effort", "reasoning_effort") if key in payload]
                rounds.require(efforts and all(value == expected["effort"] for value in efforts),
                               "Missing or conflicting native reasoning effort")
                stamp = _native_time(event.get("timestamp"))
                rounds.require(stamp >= previous, "Native task context chronology reversed")
                previous, selected = stamp, True
                contexts.append(number)
        elif event_type == "event_msg" and kind == "task_complete":
            if start is not None or payload.get("turn_id") == expected["turn_id"]:
                rounds.require(start is not None and contexts
                               and payload.get("turn_id") == expected["turn_id"],
                               "Missing or mismatched native task boundary/context")
                finish = _native_time(event.get("timestamp"))
                rounds.require(finish >= previous, "Native task completion chronology reversed")
                rounds.require(completed, "Selected native task has already completed")
                selected = True
        elif (start is not None and event_type == "event_msg"
              and kind in {"turn_aborted", "task_aborted", "task_failed"}):
            raise ValueError("Native task did not complete normally")
        if selected:
            records.append({"line": number, "byte_start": offset, "byte_end": offset + len(line),
                            "sha256": hashlib.sha256(line).hexdigest(), "type": event_type,
                            "timestamp": event["timestamp"]})
        offset += len(line)
    rounds.require(metadata is not None and start is not None and contexts
                   and (finish is not None if completed else finish is None),
                   "Completed native task evidence is missing")
    return {"schema": TASK_SCHEMA, "execution_mode": "existing_native_worker", **expected,
            "task_status": "completed" if completed else "active",
            "started_at": start.isoformat(), "completed_at": finish.isoformat() if finish else None,
            "native_prefix": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
            "records": records,
            "scope": "observed_native_task_identity_only_not_readiness_or_scientific_independence"}


def capture_existing_task(path, sessions_root, expected, *, completed):
    """Read one exact native log without following links or blocking on FIFOs.

    The active writer may append. We capture the original fd's bounded size,
    retain only complete lines and require stable device/inode/owner. Completion
    capture stops at the selected terminal record, even if later turns exist.
    Final readiness must additionally prove this completed prefix extends its
    original active snapshot byte-for-byte. This is cooperating-workspace
    provenance, not an authenticity guarantee for an arbitrary authored log.
    No snapshot is written here; the caller preserves the returned exact bytes.
    """
    rounds.require(isinstance(expected, dict) and isinstance(expected.get("session_id"), str)
                   and UUID.fullmatch(expected["session_id"]), "Invalid expected native session")
    path, sessions_root = Path(path), Path(sessions_root)
    rounds.require(path.is_absolute() and sessions_root.is_absolute()
                   and ".." not in path.parts and ".." not in sessions_root.parts
                   and path.is_relative_to(sessions_root) and path != sessions_root
                   and str(path) == str(path.absolute())
                   and path.name.endswith(expected["session_id"] + ".jsonl"),
                   "Explicit own native-session log required")
    rounds.require(sessions_root.is_dir()
                   and not any(part.is_symlink() for part in (path, *path.parents)),
                   "Native-session log path is indirect")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(descriptor)
        rounds.require(stat.S_ISREG(before.st_mode) and before.st_uid == os.geteuid()
                       and 0 < before.st_size <= MAX_NATIVE_PREFIX,
                       "Native-session input must be a bounded owned regular file")
        remaining, chunks = before.st_size, []
        while remaining:
            block = os.read(descriptor, min(1024 * 1024, remaining))
            rounds.require(block, "Native log shrank during capture")
            chunks.append(block)
            remaining -= len(block)
        after, linked = os.fstat(descriptor), os.stat(path, follow_symlinks=False)
        identity = (before.st_dev, before.st_ino, before.st_uid)
        rounds.require(all((item.st_dev, item.st_ino, item.st_uid) == identity
                           and stat.S_ISREG(item.st_mode) and item.st_size >= before.st_size
                           for item in (after, linked)), "Native log identity changed during capture")
    finally:
        os.close(descriptor)
    raw = b"".join(chunks)
    raw = raw[:raw.rfind(b"\n") + 1]
    offset = 0
    for line in raw.splitlines(keepends=True):
        event = json.loads(line, object_pairs_hook=rounds.unique_object,
                           parse_constant=_native_constant)
        rounds.require(isinstance(event, dict) and isinstance(event.get("payload"), dict),
                       "Invalid native event envelope")
        offset += len(line)
        if (event.get("type") == "event_msg"
                and event["payload"].get("type") == "task_complete"
                and event["payload"].get("turn_id") == expected.get("turn_id")):
            raw = raw[:offset]
            break
    actor = identify_existing_task(raw, expected, completed=completed)
    return raw, actor, {"path": str(path), "sessions_root": str(sessions_root),
                        "captured_fd_size": before.st_size,
                        "device": before.st_dev, "inode": before.st_ino, "uid": before.st_uid}


def identify(root, events_path, sessions_root):
    rounds.require(Path(events_path).parts and Path(events_path).parts[0] == ".temp",
                   "Worker events must be private beneath .temp")
    event_file = rounds.safe(root, events_path)
    events_raw = event_file.read_bytes()
    threads = set()
    for line in events_raw.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue  # An active final line may not yet be complete.
        if event.get("type") == "thread.started":
            identifier = event.get("thread_id")
            rounds.require(isinstance(identifier, str) and UUID.fullmatch(identifier),
                           "Invalid own-session thread UUID")
            threads.add(identifier)
    rounds.require(len(threads) == 1, "Exactly one own worker thread identity required")
    session_id = next(iter(threads))
    rounds.require(sessions_root.is_dir() and not sessions_root.is_symlink(),
                   "Native sessions directory is unavailable or indirect")
    paths = [p for p in sessions_root.rglob(f"*{session_id}.jsonl") if p.is_file()]
    rounds.require(len(paths) == 1, "Exactly one matching native session log required")
    path = paths[0]
    rounds.require(not any(p.is_symlink() for p in (path, *path.parents)),
                   "Matching session path is indirect")
    raw = path.read_bytes()
    metadata_ids, models, efforts = set(), set(), set()
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue
        payload = event.get("payload", {})
        if event.get("type") == "session_meta":
            metadata_ids.add(payload.get("id"))
        if event.get("type") == "turn_context":
            model = payload.get("model")
            if isinstance(model, str) and model.strip():
                models.add(model)
            effort = payload.get("effort", payload.get("reasoning_effort"))
            if isinstance(effort, str) and effort.strip():
                efforts.add(effort)
    rounds.require(metadata_ids == {session_id}, "Native session metadata differs from own thread")
    rounds.require(len(models) == 1 and next(iter(models)) not in {"unknown", "configured_default"},
                   "Actual model identity unavailable or changed within this session")
    return {"schema": "edgemech-worker-identity/v1", "session_id": session_id,
            "model": next(iter(models)), "observed_reasoning_efforts": sorted(efforts),
            "events": {"path": events_path, "sha256": hashlib.sha256(events_raw).hexdigest()},
            "native_session": {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()},
            "scope": "observed_own_session_identity_only_not_scientific_independence"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--events", required=True)
    parser.add_argument("--sessions-root", type=Path, default=Path.home() / ".codex/sessions")
    args = parser.parse_args()
    result = identify(args.root.absolute(), args.events, args.sessions_root.absolute())
    json.dump(result, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
