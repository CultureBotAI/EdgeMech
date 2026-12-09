"""Capture a pinned native turn context without invoking a native action.

Date: 2026-12-09. Issues: 228 (tracked source/provenance), 220, 267.
Inputs: a private, hash-pinned request naming one actor, its prior context,
the caller's acceptance, this source, and a new private output directory.
Outputs: exclusive CONTEXT.json and RECEIPT.json; no grants or target writes.

Successor to the retained historical context producers. The bounded 8 MiB
tail, stable file handle, no-follow/nonblocking open, exact typed session/turn,
and eight-control comparison are retained. Actor paths and identities now
come from reviewed private data, never public source constants. Failures and
partial private output directories are preserved; there is no retry/cleanup.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

FIELDS = (
    "model", "effort", "approval_policy", "approvals_reviewer",
    "sandbox_policy", "file_system_sandbox_policy", "permission_profile", "cwd",
)
TAIL_BYTES = 8 * 1024 * 1024
SCHEMA = "private-native-turn-context-request/v1"


class CaptureError(ValueError):
    pass


def require(value, message):
    if not value:
        raise CaptureError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


def decode(raw):
    return json.loads(
        raw, object_pairs_hook=unique_object,
        parse_constant=lambda value: (_ for _ in ()).throw(CaptureError("nonfinite JSON")),
    )


def closed(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), "closed " + label)


def absolute_path(value):
    require(type(value) is str and "\x00" not in value, "path string")
    path = Path(value)
    require(path.is_absolute() and ".." not in path.parts, "absolute direct path")
    return path


def direct_parents(path):
    for parent in path.parents:
        value = parent.lstat()
        require(stat.S_ISDIR(value.st_mode) and not stat.S_ISLNK(value.st_mode),
                "direct metadata parent")


def read_regular(path):
    direct_parents(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid(),
                "owned regular metadata")
        raw = os.pread(fd, before.st_size, 0)
        after = os.fstat(fd)
        named = path.lstat()
        require(len(raw) == before.st_size, "complete metadata bytes")
        require((before.st_dev, before.st_ino, before.st_size) ==
                (after.st_dev, after.st_ino, after.st_size) ==
                (named.st_dev, named.st_ino, named.st_size), "stable metadata file")
        require(os.pread(fd, len(raw), 0) == raw, "stable metadata content")
        return raw
    finally:
        os.close(fd)


def file_pin(path):
    raw = read_regular(path)
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def read_pinned(row):
    closed(row, ("path", "sha256", "bytes"), "input pin")
    require(type(row["bytes"]) is int and row["bytes"] > 0, "positive integer pin size")
    digest = row["sha256"]
    require(type(digest) is str and len(digest) == 64 and
            all(c in "0123456789abcdef" for c in digest), "lowercase SHA256 pin")
    path = absolute_path(row["path"])
    raw = read_regular(path)
    require(len(raw) == row["bytes"] and sha(raw) == digest, "exact pinned metadata")
    return decode(raw)


def exact_uuid(value):
    require(type(value) is str and str(uuid.UUID(value)) == value, "canonical UUID")


def capture_actor(actor, baseline, helper, source):
    """Retained bounded capture algorithm, with explicit attribution parameters."""
    started = datetime.now(timezone.utc).isoformat()
    path = absolute_path(actor["rollout"])
    direct_parents(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid(),
                "owned native metadata file")
        end = before.st_size
        start = max(0, end - TAIL_BYTES)
        raw = os.pread(fd, end - start, start)
        require(len(raw) == end - start, "exact bounded8MiB tail")
        if start:
            require(b"\n" in raw, "complete line in bounded tail")
            cut = raw.index(b"\n") + 1
            raw = raw[cut:]
            start += cut
        require(b"\n" in raw, "complete native records")
        raw = raw[:raw.rfind(b"\n") + 1]
        pos = start
        contexts = []
        for line in raw.splitlines(keepends=True):
            header = line.split(b'"payload"', 1)[0]
            if b'"turn_context"' in header:
                value = decode(line)
                if value.get("type") == "turn_context":
                    contexts.append((pos, line, value))
            pos += len(line)
        require(bool(contexts), "current typed context in bounded tail")
        require(contexts[-1][2]["payload"]["turn_id"] == actor["turn"],
                "latest complete context equals selected turn")
        selected = [x for x in contexts if x[2]["payload"].get("turn_id") == actor["turn"]]
        payload = selected[-1][2]["payload"]
        require(all(all(k in x[2]["payload"] for k in FIELDS) for x in selected),
                "eight explicit actual controls")
        require(all({k: x[2]["payload"][k] for k in FIELDS} ==
                    {k: payload[k] for k in FIELDS} for x in selected),
                "repeated selected contexts agree")
        head = os.pread(fd, min(end, 262144), 0)
        require(b"\n" in head, "complete native session header")
        session_line = head[:head.index(b"\n") + 1]
        session = decode(session_line)
        require(session["type"] == "session_meta" and
                session["payload"]["id"] == actor["thread"], "exact actor native session")
        excluded = {"base_instructions", "instructions", "user_instructions", "developer_instructions"}

        def record(offset, line, value):
            require(os.pread(fd, len(line), offset) == line, "selected line stable on same handle")
            return {
                "native_type": value["type"], "native_timestamp": value.get("timestamp"),
                "payload": {k: v for k, v in value["payload"].items() if k not in excluded},
                "omitted_payload_keys": sorted(set(value["payload"]) & excluded),
                "native_locator": {
                    "path": str(path), "byte_offset": offset,
                    "newline_delimited_bytes": len(line), "newline_delimited_sha256": sha(line),
                },
            }

        session_record = record(0, session_line, session)
        records = [record(*row) for row in selected]
        after = os.fstat(fd)
        named = path.lstat()
        require((before.st_dev, before.st_ino) ==
                (after.st_dev, after.st_ino) == (named.st_dev, named.st_ino), "stable native inode")
        require(os.pread(fd, len(raw), start) == raw, "selected bounded slice unchanged")
    finally:
        os.close(fd)
    prior = baseline["records"]["current_context"]["payload"]
    require(all(key in prior for key in FIELDS), "eight baseline controls")
    differences = {key: {"baseline": prior[key], "current": payload[key]}
                   for key in FIELDS if prior[key] != payload[key]}
    require(not differences, "all eight settings equal retained observation")
    return {
        "schema": "private-root-native-executor-context-capture/v1",
        "thread_uuid": actor["thread"], "actual_current_turn": actor["turn"],
        "records": {"session": session_record, "current_context": records[-1]},
        "matching_context_records": records, "matching_context_count": len(records),
        "effective_controls": {key: payload[key] for key in FIELDS},
        "previous_full_context": actor["baseline"], "settings_differences": differences,
        "bounded_slice": {
            "start_byte": start, "end_byte_exclusive": start + len(raw), "bytes": len(raw),
            "sha256": sha(raw), "inode": before.st_ino, "size_at_start": end,
        },
        "observed_started_at_utc": started,
        "observed_finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "producer": source, "helper_thread_uuid": helper["thread"],
        "helper_turn_attribution": {
            "turn": helper["turn"], "basis": "Exact pinned helper acceptance and caller environment",
            "acceptance": helper["acceptance"],
        },
        "actual_thread_read": None, "native_dispatch_or_candidate_calls": 0,
        "project_runtime_imports": 0, "target_writes": 0, "grant": None,
        "scope": "Selected session/turn metadata only; bounded stable slice; not an operation grant.",
    }


def write_exclusive(path, value):
    raw = encode(value)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    require(read_regular(path) == raw, "exact private output readback")
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def run_capture(request_pin, source_path):
    request = read_pinned(request_pin)
    closed(request, ("schema", "actor", "helper", "source", "output_directory"), "capture request")
    require(request["schema"] == SCHEMA, "request schema")
    actor, helper = request["actor"], request["helper"]
    closed(actor, ("thread", "turn", "rollout", "baseline"), "actor")
    closed(helper, ("thread", "turn", "acceptance"), "helper")
    for who in (actor, helper):
        exact_uuid(who["thread"])
        exact_uuid(who["turn"])
    require(os.environ.get("CODEX_THREAD_ID") == helper["thread"], "actual caller identity")
    source_path = absolute_path(str(source_path))
    require(request["source"] == file_pin(source_path), "exact current source pin")
    require(len({request_pin["path"], actor["baseline"]["path"],
                 helper["acceptance"]["path"], request["source"]["path"]}) == 4,
            "distinct input pin paths")
    baseline = read_pinned(actor["baseline"])
    require(baseline["thread_uuid"] == actor["thread"] and
            baseline["records"]["session"]["payload"]["id"] == actor["thread"],
            "baseline actor identity")
    acceptance = read_pinned(helper["acceptance"])
    require(acceptance.get("accepted") is True and acceptance["actual_thread"] == helper["thread"] and
            acceptance["actual_turn"] == helper["turn"] and
            acceptance["actual_context"]["payload"]["turn_id"] == helper["turn"] and
            acceptance["controls_differences"] == [], "exact helper acceptance")
    output = absolute_path(request["output_directory"])
    direct_parents(output)
    require(output.parent.stat().st_uid == os.getuid(), "owned output parent")
    require(not output.exists() and not output.is_symlink(), "unoccupied output including links")
    # Reserve one new private attempt; no cleanup or automatic retry after refusal.
    output.mkdir(mode=0o700)
    context = capture_actor(actor, baseline, helper, request["source"])
    context_pin = write_exclusive(output / "CONTEXT.json", context)
    receipt = {
        "status": "MEASURED_NATIVE_EXECUTOR_CONTEXT_NOT_OPERATION_GRANT",
        "request": request_pin, "source": request["source"], "context": context_pin,
        "root_control_differences": context["settings_differences"],
        "exact_control_fields": list(FIELDS), "Root_grants": None,
        "target_inventory": 0, "target_writes": 0, "native_calls": 0,
        "runtime_imports": 0, "scientific_approval": False,
        "calibration_credit": 0, "production_credit": 0,
    }
    receipt_pin = write_exclusive(output / "RECEIPT.json", receipt)
    fd = os.open(output, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return {"context": context_pin, "receipt": receipt_pin}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True)
    parser.add_argument("--request-sha256", required=True)
    parser.add_argument("--request-bytes", required=True, type=int)
    parser.add_argument("--source-sha256", required=True)
    args = parser.parse_args()
    require(sys.dont_write_bytecode and sys.flags.isolated, "requires -I -B")
    source = Path(__file__).absolute()
    require(file_pin(source)["sha256"] == args.source_sha256, "issued exact source hash")
    row = {"path": args.request, "sha256": args.request_sha256, "bytes": args.request_bytes}
    print(json.dumps(run_capture(row, source), sort_keys=True))


if __name__ == "__main__":
    main()

