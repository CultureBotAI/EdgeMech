#!/usr/bin/env python3
"""Disabled parameterized selected-get diagnostic. Issues220/228/267, 2026-12-02.
Prospective successor; never ran historical operations. Executes exact pinned
maintained workflow bytes with selected private argv and original environment
and all original checks. Observes only approved public-file exception locations
and exact numeric branch counts. No guard/transport monkeypatch or retry.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

READY = False
SOURCE_REVIEW = None
SOURCE_REVIEW_SHA256 = None
ATTEMPT = None
LAUNCHER = PYTHON = WORKFLOW = DRIVE = STORE = BINDING = None
PINS = {}
SELECTED_ARGV = []
SUPPORTED_SOURCES = {
    "launcher": ("literature", "8f22c0f4cedaacef3e81a7193385ebe9e20750e667cea56cf22af4b9bde7eeb2"),
    "python": ("python3", "ed6f5284033aa2aae6a58427c25ba3ab119947b40365627b24e5d51a4b70a1cd"),
    "workflow": ("literature_workflow.py", "60132393cdf8c264ee0a96eb177398570d4bf8b36a248143c9c80d761277ab25"),
    "drive": ("literature_drive_transfer.py", "4d4bd71536871c6681c8b0e5d727dbe8a01938659a28d19e709a73f8a108ce95"),
    "store": ("literature_store.py", "b3933584607edbbd84bf331c75a4f616d6948a550fb6cf241fb99dddef54017a"),
}
SAFE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
MAX_EVENTS = 256
CLASSES = frozenset({
    "OSError", "PermissionError", "BlockingIOError", "FileNotFoundError",
    "FileExistsError", "NotADirectoryError", "IsADirectoryError", "TimeoutError",
    "ValueError", "TypeError", "KeyError", "RuntimeError", "AssertionError",
    "WorkflowError", "TransferError", "StoreError", "JSONDecodeError",
    "UnicodeDecodeError", "UnicodeEncodeError", "RecursionError",
    "SubprocessError", "CalledProcessError", "TimeoutExpired", "SystemExit",
    "KeyboardInterrupt", "BrokenPipeError", "ConnectionError",
})
# Only these two exact error branches may access selected local containers.
# Contents are never traversed, serialized or retained.
COUNT_SITES = {
    ("literature_drive_transfer.py", "retrieve", 499, 525): {"hashes": set, "matches": dict},
    ("literature_drive_transfer.py", "run", 629, 662): {"hashes": set, "matches": list},
}
CODE_SITE = ("literature_drive_transfer.py", "read", 390, 398)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_pinned(path, expected):
    if not path.is_file() or path.is_symlink():
        raise RuntimeError("Pinned ordinary source required")
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise RuntimeError("Pinned source differs")
    return raw


def write_exclusive(name, value):
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    path = ATTEMPT / name
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, 0o400)
    if path.read_bytes() != raw:
        raise RuntimeError("Private result readback differs")
    return {"path": str(path), "sha256": digest(raw), "bytes": len(raw)}


def safe_class(exc_type):
    name = exc_type.__name__
    return name if name in CLASSES else "UNLISTED_EXCEPTION_CLASS"


class HashOnlySink(io.TextIOBase):
    """Discard text immediately; retain only length and digest, never messages."""
    def __init__(self):
        self.hasher = hashlib.sha256()
        self.byte_count = 0

    @property
    def encoding(self):
        return "utf-8"

    def writable(self):
        return True

    def write(self, text):
        if type(text) is not str:
            raise TypeError("Text required")
        raw = text.encode("utf-8")
        self.hasher.update(raw)
        self.byte_count += len(raw)
        return len(text)

    def flush(self):
        return None

    def metadata(self):
        return {"bytes": self.byte_count, "sha256": self.hasher.hexdigest(),
                "content_retained": False}


def make_trace(allowed):
    events = []
    counts = {"events_seen": 0, "events_dropped": 0}

    def trace(frame, event, arg):
        filename = frame.f_code.co_filename
        if filename not in allowed:
            return None
        if event != "exception":
            return trace
        exc_type, _, _ = arg
        key = (Path(filename).name, frame.f_code.co_name,
               frame.f_code.co_firstlineno, frame.f_lineno)
        item = {"exception_class": safe_class(exc_type),
                "source_filename": key[0], "source_sha256": allowed[filename],
                "function": key[1], "function_first_line": key[2], "line": key[3]}
        selected = COUNT_SITES.get(key)
        if selected:
            numeric = {}
            for name, exact_type in selected.items():
                value = frame.f_locals.get(name)
                if type(value) is exact_type:
                    numeric[name + "_count"] = len(value)
            item["numeric_branch_counts"] = numeric
        if key == CODE_SITE:
            code = frame.f_locals.get("code")
            if type(code) is int:
                item["numeric_branch_counts"] = {"provider_exit_code": code}
        counts["events_seen"] += 1
        # Retain the most recent bounded window in chronological order.
        if len(events) >= MAX_EVENTS:
            del events[0]
            counts["events_dropped"] += 1
        events.append(item)
        return trace

    return trace, events, counts


# Pure private draft fragment used by saved public-source producer; no main.
def direct_path(value):
    if type(value) is not str or not value or "\x00" in value or "\n" in value:
        raise ValueError("Absolute private path required")
    path = Path(value)
    if not path.is_absolute() or str(path) != value or ".." in path.parts:
        raise ValueError("Canonical absolute private path required")
    return path


def pin_shape(value):
    if type(value) is not dict or set(value) != {"path", "sha256", "bytes"}:
        raise ValueError("Exact private pin required")
    direct_path(value["path"])
    if type(value["sha256"]) is not str or not re.fullmatch(r"[0-9a-f]{64}", value["sha256"]):
        raise ValueError("Exact SHA256 required")
    if type(value["bytes"]) is not int or not 0 < value["bytes"] <= 64 * 1024 * 1024:
        raise ValueError("Bounded positive byte count required")


def validate_request(value, selected):
    fields = {"profile", "ready", "root_issued_at_utc", "source_review",
              "sources", "workflow_binding_path", "attempt", "identifier", "kind"}
    if type(value) is not dict or set(value) != fields:
        raise ValueError("Closed trace request required")
    if value["profile"] != "maintained-literature-selected-trace/v1" or value["ready"] is not selected:
        raise ValueError("Exact request phase required")
    if selected:
        if type(value["root_issued_at_utc"]) is not str:
            raise ValueError("Measured Root selection time required")
        parsed = datetime.fromisoformat(value["root_issued_at_utc"].replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("Timezone required")
        pin_shape(value["source_review"])
    elif value["root_issued_at_utc"] is not None or value["source_review"] is not None:
        raise ValueError("Draft review and timestamp remain unbound")
    if type(value["sources"]) is not dict or set(value["sources"]) != set(SUPPORTED_SOURCES):
        raise ValueError("Exact maintained source roles required")
    paths = []
    for role, (basename, expected) in SUPPORTED_SOURCES.items():
        item = value["sources"][role]
        pin_shape(item)
        path = direct_path(item["path"])
        if path.name != basename or item["sha256"] != expected:
            raise ValueError("Reviewed maintained source/version required")
        paths.append(path)
    if len(set(paths)) != len(paths):
        raise ValueError("Distinct source paths required")
    drive = direct_path(value["sources"]["drive"]["path"])
    store = direct_path(value["sources"]["store"]["path"])
    if store != drive.with_name("literature_store.py"):
        raise ValueError("Exact installed Drive/Store sibling layout required")
    binding = direct_path(value["workflow_binding_path"])
    attempt = direct_path(value["attempt"])
    if binding in paths or attempt in paths or binding == attempt:
        raise ValueError("Input/output alias refused")
    if any(path == attempt or attempt in path.parents for path in [*paths, binding]):
        raise ValueError("Attempt must not contain selected input")
    if type(value["identifier"]) is not str or not re.fullmatch(r"doi:10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]+", value["identifier"]):
        raise ValueError("One explicit DOI identifier required")
    if value["kind"] != "abstract":
        raise ValueError("Only retained abstract-get workflow supported")
    return value


def load_request(path, expected, selected):
    path = direct_path(str(path))
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Indirect request refused")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > 1024 * 1024:
            raise ValueError("Bounded regular request required")
        raw = stream.read(1024 * 1024 + 1)
        after = os.fstat(stream.fileno())
    def keys(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    if keys(before) != keys(after) or len(raw) != before.st_size or digest(raw) != expected:
        raise ValueError("Request changed or hash differs")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate request key")
            result[key] = value
        return result
    return validate_request(json.loads(raw, object_pairs_hook=unique), selected)



def main():
    global SOURCE_REVIEW, SOURCE_REVIEW_SHA256, ATTEMPT
    global LAUNCHER, PYTHON, WORKFLOW, DRIVE, STORE, BINDING, PINS, SELECTED_ARGV
    if not READY:
        raise SystemExit("Disabled prospective diagnostic")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--request", required=True)
    parser.add_argument("--request-sha256", required=True)
    args = parser.parse_args()
    source = Path(__file__).resolve()
    if not re.fullmatch(r"[0-9a-f]{64}", args.source_sha256) or digest(source.read_bytes()) != args.source_sha256:
        raise SystemExit("Diagnostic source differs")
    request = load_request(Path(args.request), args.request_sha256, True)
    paths = {role: direct_path(item["path"]) for role, item in request["sources"].items()}
    LAUNCHER, PYTHON, WORKFLOW, DRIVE, STORE = (paths[role] for role in
                                              ("launcher", "python", "workflow", "drive", "store"))
    BINDING = direct_path(request["workflow_binding_path"])
    ATTEMPT = direct_path(request["attempt"])
    if Path(sys.executable).absolute() != PYTHON:
        raise SystemExit("Exact selected interpreter invocation required")
    if not ATTEMPT.parent.is_dir() or any(p.is_symlink() for p in (ATTEMPT.parent, *ATTEMPT.parent.parents)):
        raise SystemExit("Existing direct private attempt parent required")
    if ATTEMPT.parent.stat().st_uid != os.getuid():
        raise SystemExit("Owned private attempt parent required")
    PINS = {paths[role]: item["sha256"] for role, item in request["sources"].items()}
    SELECTED_ARGV = [str(WORKFLOW), "--config", str(BINDING), "get",
                     "--id", request["identifier"], "--kind", request["kind"]]
    SOURCE_REVIEW = request["source_review"]["path"]
    SOURCE_REVIEW_SHA256 = request["source_review"]["sha256"]
    review_raw = read_pinned(Path(SOURCE_REVIEW), SOURCE_REVIEW_SHA256)
    if len(review_raw) != request["source_review"]["bytes"]:
        raise SystemExit("Review byte count differs")
    del review_raw
    # Exact launcher flags and shell environment; no extra user/site search path.
    if not (sys.flags.ignore_environment and sys.flags.no_user_site and sys.flags.dont_write_bytecode):
        raise SystemExit("Original launcher Python flags required")
    # Exact clean-launch effective key set observed with this pinned interpreter.
    # Preserve env-i; inspect no values beyond original PATH and public locale.
    if (set(os.environ) != {"CPATH", "LC_CTYPE", "LIBRARY_PATH", "MANPATH",
                            "PATH", "SDKROOT", "__CF_USER_TEXT_ENCODING"}
            or os.environ.get("PATH") != SAFE_PATH
            or os.environ.get("LC_CTYPE") != "C.UTF-8"):
        raise SystemExit("Original launcher environment required")
    if sys.gettrace() is not None:
        raise SystemExit("Existing tracing is not replaceable")
    captured = {path: read_pinned(path, expected) for path, expected in PINS.items()}
    if any(len(captured[paths[role]]) != item["bytes"] for role, item in request["sources"].items()):
        raise SystemExit("Selected source byte count differs")

    # Do not inspect/configure credentials or parse the binding here. The exact
    # unchanged workflow performs all original binding/runtime/auth checks.
    if ATTEMPT.exists() or ATTEMPT.is_symlink():
        raise SystemExit("Exclusive attempt already exists")
    ATTEMPT.mkdir(mode=0o700)
    os.umask(0o077)
    started = stamp()
    write_exclusive("INTENT.json", {
        "started_at_utc": started, "producer_sha256": args.source_sha256,
        "request_sha256": args.request_sha256,
        "review_sha256": SOURCE_REVIEW_SHA256,
        "maintained_sources": {str(p): h for p, h in PINS.items()},
        "argv": SELECTED_ARGV, "status": "ONE_SELECTED_GET_DIAGNOSTIC_STARTED",
        "trace_bound": MAX_EVENTS, "messages_or_body_retained": False,
        "event_retention": "MOST_RECENT_CHRONOLOGICAL_WINDOW_DISCARDED_PREFIX",
    })
    allowed = {str(path): PINS[path] for path in (WORKFLOW, DRIVE, STORE)}
    trace, events, counts = make_trace(allowed)
    out, err = HashOnlySink(), HashOnlySink()
    original_argv = sys.argv
    original_path = list(sys.path)
    sys.argv = list(SELECTED_ARGV)
    sys.path[0] = str(WORKFLOW.parent)
    outcome = {"system_exit_code": None, "unhandled_exception_class": None,
               "non_integer_system_exit": False}
    namespace = {"__name__": "__main__", "__file__": str(WORKFLOW),
                 "__package__": None, "__spec__": None, "__cached__": None}
    # Exceptions from maintained main are not bypassed. Its exact SystemExit is
    # re-raised after recording, preserving the actual status. Other exceptions
    # also propagate. The caller must not treat incomplete diagnostics as success.
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            sys.settrace(trace)
            try:
                exec(compile(captured[WORKFLOW], str(WORKFLOW), "exec"), namespace)
            except SystemExit as exc:
                if exc.code is None:
                    outcome["system_exit_code"] = 0
                elif type(exc.code) is int:
                    outcome["system_exit_code"] = exc.code
                else:
                    outcome["system_exit_code"] = 1
                    outcome["non_integer_system_exit"] = True
                    # Python otherwise prints a non-integer SystemExit value
                    # after redirects unwind. Keep its exit status 1, not its text.
                    raise SystemExit(1) from None
                raise
            except BaseException as exc:
                outcome["unhandled_exception_class"] = safe_class(type(exc))
                raise
            finally:
                sys.settrace(None)
    finally:
        sys.argv = original_argv
        sys.path[:] = original_path
        maintained_failure = sys.exc_info()[1]
        postcheck_exception_class = None
        try:
            unchanged = all(read_pinned(path, expected) == captured[path] for path, expected in PINS.items())
        except BaseException as postcheck_failure:
            unchanged = False
            postcheck_exception_class = safe_class(type(postcheck_failure))
        write_exclusive("DIAGNOSTIC.json", {
            "started_at_utc": started, "finished_at_utc": stamp(),
            "status": "DATED_SELECTED_GET_EXCEPTION_TRACE",
            "events": events, **counts, **outcome,
            "event_retention": "MOST_RECENT_CHRONOLOGICAL_WINDOW_DISCARDED_PREFIX",
            "discarded_prefix_events": counts["events_dropped"],
            "stdout_metadata_only": out.metadata(), "stderr_metadata_only": err.metadata(),
            "pinned_source_before_after": ("MATCH" if unchanged else
                                           "REFUSED" if postcheck_exception_class else "DIFFERENT"),
            "postcheck_exception_class": postcheck_exception_class,
            "postcheck_failed": not unchanged,
            "credentials_config_messages_locals_bodies_retained": False,
            "guards_or_transport_monkeypatched": False, "retry_calls": 0,
            "classification_limit": "Only exact source branches/classes/counts are established. Provider exit alone does not identify auth versus transport cause. Zero candidate hashes means only the maintained lookup's examined set, not global absence.",
        })
        if not unchanged and (maintained_failure is None or outcome["system_exit_code"] == 0):
            raise RuntimeError("Pinned source postcheck failed after maintained success") from None


if __name__ == "__main__":
    # Avoid an unforeseen exception traceback exposing message/locals while
    # preserving the unhandled exception and its nonzero interpreter exit.
    def safe_unhandled(exc_type, exc, tb):
        del exc, tb
        sys.stderr.write(safe_class(exc_type) + "\n")
    sys.excepthook = safe_unhandled
    main()

