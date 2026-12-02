"""Retained EPERM plus anchored process-view absence, 2026-12-01.

Issues220/228/267; finding34a0152b. Private engineering adapter, not a general
process supervisor. It invokes unchanged21b cleanup once, never signals after
its permission error, and refuses unknown terminal or incomplete/ambiguous view.
No universal PID-namespace visibility or arbitrary descendant isolation claim.
"""

import errno
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from pathlib import Path as _BootstrapPath

# Prospective parameterized successor; not historically executed.
_bootstrap_path = (
    _BootstrapPath(__file__).absolute().parent / "ro_union_validation_inputs_20261202.py"
)
if (
    _bootstrap_path.is_symlink()
    or _bootstrap_hashlib.sha256(_bootstrap_path.read_bytes()).hexdigest()
    != "a3090f1698d10e8638667ad2fc986227995e51620b403d443a117d42bc8db3c7"
):
    raise ValueError("Input boundary source differs")
_bootstrap_spec = _bootstrap_importlib.spec_from_file_location(
    "ro_union_input_boundary", _bootstrap_path
)
_bootstrap_module = _bootstrap_importlib.module_from_spec(_bootstrap_spec)
_bootstrap_spec.loader.exec_module(_bootstrap_module)
_bound = _bootstrap_module.bind(
    __file__, "owned_cleanup_inventory_01", {"RETAINED": "path", "RETAINED_SHA": "digest"}
)

BASE = None
ROOT = None
RETAINED = Path(_bound["RETAINED"])
RETAINED_SHA = _bound["RETAINED_SHA"]
PS_ARGV = ["/bin/ps", "-axo", "pid=,ppid=,pgid="]
MAX_BYTES = 2 * 1024 * 1024
VIEW = "darwin_all_process_ps_view_with_live_owned_child_and_caller_anchors"

# Load only the exact retained source under a non-main name. Its guards() loads
# exact stdlib readers and unchanged21b group functions; no old control runs.
assert not any(p.is_symlink() for p in (RETAINED, *RETAINED.parents))
_raw = RETAINED.read_bytes()
assert hashlib.sha256(_raw).hexdigest() == RETAINED_SHA
_g = {"__name__": "retained_cleanup_capability_guards", "__file__": str(RETAINED)}
exec(compile(_raw, str(RETAINED), "exec"), _g)
_g["guards"]()
require, raw_file, checked_bytes, write_record = (
    _g[name] for name in ("require", "raw_file", "checked_bytes", "write_record")
)
legacy_stop = _g["stop_owned_group"]


def pin(path):
    raw = raw_file(path)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def read_pin(value):
    require(
        type(value) is dict and set(value) == {"path", "sha256", "bytes"},
        "Exact retained pin required",
    )
    require(type(value["bytes"]) is int, "Pin byte count must be integer")
    raw = checked_bytes(Path(value["path"]), value["sha256"])
    require(len(raw) == value["bytes"], "Pin byte count differs")
    return raw


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def owner():
    require(sys.platform == "darwin", "This prospective view is macOS-only")
    return {
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "pgid": os.getpgrp(),
        "session_id": os.getsid(0),
        "effective_uid": os.geteuid(),
        "platform": sys.platform,
    }


def analyse_inventory(receipt, stdout, stderr, caller, *, live_child=None):
    """Pure strict completeness/anchor checks; no signal or process operation."""
    require(
        receipt["argv"] == PS_ARGV
        and receipt["capture_complete"] is True
        and receipt["timed_out"] is False
        and type(receipt["exit_code"]) is int
        and receipt["exit_code"] == 0,
        "Inventory command incomplete or failed",
    )
    require(
        type(stdout) is bytes
        and type(stderr) is bytes
        and not stderr
        and 0 < len(stdout) <= MAX_BYTES
        and stdout.endswith(b"\n"),
        "Inventory stream incomplete, oversized, empty or diagnostic",
    )
    require(
        type(receipt["pid"]) is int and receipt["pid"] > 0 and receipt["pid"] != caller["pid"],
        "Inventory process anchor differs",
    )
    rows = {}
    for line in stdout.splitlines():
        match = re.fullmatch(rb"[ \t]*([0-9]+)[ \t]+([0-9]+)[ \t]+([0-9]+)[ \t]*", line)
        require(match is not None, "Malformed numeric process inventory")
        pid, ppid, pgid = (int(value) for value in match.groups())
        require(
            all(0 <= value <= 2147483647 for value in (pid, ppid, pgid)) and pid not in rows,
            "Repeated or invalid numeric process identity",
        )
        rows[pid] = {"pid": pid, "ppid": ppid, "pgid": pgid}
    require(
        rows.get(caller["pid"]) == {key: caller[key] for key in ("pid", "ppid", "pgid")},
        "Caller visibility/namespace anchor absent or different",
    )
    require(
        rows.get(receipt["pid"])
        == {"pid": receipt["pid"], "ppid": caller["pid"], "pgid": caller["pgid"]},
        "Inventory-child visibility/namespace anchor absent or different",
    )
    if live_child is not None:
        require(
            type(live_child) is int
            and live_child > 0
            and live_child not in (caller["pid"], receipt["pid"]),
            "Fresh owned child identity differs",
        )
        require(
            rows.get(live_child) == {"pid": live_child, "ppid": caller["pid"], "pgid": live_child},
            "Live owned child/group not visible before cleanup",
        )
    return rows


def capture_inventory(output, caller, *, live_child=None):
    """Exact unfiltered numeric ps; timeout never becomes an absence result.

    No signals are issued to the target or to the ps process. A ps timeout is
    retained with its PID and incomplete capture, then refused for owner review.
    The fixed read-only ps normally exits promptly; it is never silently killed.
    """
    _g["exact_path"](output)
    require(not os.path.lexists(output), "Exclusive inventory output required")
    output.mkdir(mode=0o700)
    started = datetime.now(timezone.utc).isoformat()
    out_path, err_path = output / "stdout", output / "stderr"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with (
        os.fdopen(os.open(out_path, flags, 0o600), "wb") as out,
        os.fdopen(os.open(err_path, flags, 0o600), "wb") as err,
    ):
        command = subprocess.Popen(
            PS_ARGV,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            env={**os.environ, "LC_ALL": "C"},
            start_new_session=False,
        )
        timed_out = False
        try:
            code = command.wait(timeout=3)
        except subprocess.TimeoutExpired:
            timed_out, code = True, command.poll()
        out.flush()
        os.fsync(out.fileno())
        err.flush()
        os.fsync(err.fileno())
    receipt = {
        "argv": PS_ARGV,
        "pid": command.pid,
        "exit_code": code,
        "timed_out": timed_out,
        "capture_complete": not timed_out and type(code) is int,
        "started_at_utc": started,
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    if timed_out:
        # Live streams are not pinned as complete immutable evidence.
        write_record(output / "INCOMPLETE.json", receipt)
        raise ValueError("Inventory command timed out; scope is unknown, no signal fallback")
    receipt.update(stdout=pin(out_path), stderr=pin(err_path))
    write_record(output / "RECEIPT.json", receipt)
    rows = analyse_inventory(
        receipt,
        read_pin(receipt["stdout"]),
        read_pin(receipt["stderr"]),
        caller,
        live_child=live_child,
    )
    return pin(output / "RECEIPT.json"), rows


def read_inventory(receipt_pin, caller, *, live_child=None):
    receipt = json.loads(read_pin(receipt_pin), object_pairs_hook=unique)
    rows = analyse_inventory(
        receipt,
        read_pin(receipt["stdout"]),
        read_pin(receipt["stderr"]),
        caller,
        live_child=live_child,
    )
    return receipt, rows


def establish_scope(child, output):
    """Call immediately after Popen readiness, while the exact child is live."""
    require(
        isinstance(child, subprocess.Popen) and child.poll() is None,
        "Live owned Popen child required",
    )
    caller = owner()
    before_pin, rows = capture_inventory(output, caller, live_child=child.pid)
    require(
        child.poll() is None and owner() == caller,
        "Child or caller changed during visibility preflight",
    )
    scope = {
        "kind": VIEW,
        "caller": caller,
        "child_pid": child.pid,
        "preflight": before_pin,
        "preflight_rows": len(rows),
        "scope_limit": "same observed process view; cooperative group membership; no universal namespace claim",
    }
    write_record(output / "SCOPE.json", scope)
    return pin(output / "SCOPE.json")


def validate_absence(scope, caller, child_pid, child_exit, rows):
    require(
        scope["kind"] == VIEW
        and scope["caller"] == caller
        and type(child_pid) is int
        and scope["child_pid"] == child_pid,
        "Current caller/owned child differs from preflight",
    )
    require(type(child_exit) is int, "Owned child terminal remains unknown")
    require(
        child_pid not in rows and not any(row["pgid"] == child_pid for row in rows.values()),
        "Owned group member or reused child PID remains in complete inventory",
    )


def stop_owned_group(child, scope_pin, output):
    """Original cleanup once; denied cleanup is retained, never equated to absence."""
    require(isinstance(child, subprocess.Popen), "Exact owned Popen child required")
    scope = json.loads(read_pin(scope_pin), object_pairs_hook=unique)
    caller = owner()
    require(
        scope["kind"] == VIEW and scope["caller"] == caller and scope["child_pid"] == child.pid,
        "Owned scope identity differs",
    )
    before_receipt, before_rows = read_inventory(scope["preflight"], caller, live_child=child.pid)
    require(len(before_rows) == scope["preflight_rows"], "Visibility preflight changed")
    _g["exact_path"](output)
    require(not os.path.lexists(output), "Exclusive cleanup result required")
    output.mkdir(mode=0o700)
    try:
        legacy_stop(child)
    except PermissionError as exc:
        denial = {
            "type": type(exc).__name__,
            "errno": exc.errno,
            "message": str(exc),
            "call_stage": "unchanged_legacy_stop_owned_group",
            "denied_syscall": "not_identified",
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "child_poll": child.poll(),
        }
        write_record(output / "DENIED-CLEANUP.json", denial)
        require(exc.errno == errno.EPERM, "Unexpected permission failure; cleanup scope unknown")
        terminal = child.poll()
        if terminal is None:
            try:
                terminal = child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                write_record(
                    output / "TERMINAL-UNKNOWN.json", {"child_pid": child.pid, "child_exit": None}
                )
                raise ValueError("Owned child terminal remains unknown after bounded wait") from exc
        require(type(terminal) is int, "Owned child terminal remains unknown")
        after_pin, rows = capture_inventory(output / "inventory-after", caller)
        validate_absence(scope, owner(), child.pid, terminal, rows)
        read_inventory(scope["preflight"], caller, live_child=child.pid)
        read_inventory(after_pin, caller)
        read_pin(scope_pin)
        result = {
            "status": "DATED_SCOPED_ABSENCE_AFTER_RETAINED_EPERM",
            "legacy_cleanup_returned": False,
            "denial": pin(output / "DENIED-CLEANUP.json"),
            "child_exit": terminal,
            "inventory_after": after_pin,
            "additional_signals_after_denial": 0,
        }
    else:
        terminal = child.poll()
        require(type(terminal) is int, "Returned legacy cleanup has no owned child terminal")
        result = {
            "status": "UNCHANGED_LEGACY_CLEANUP_RETURNED",
            "legacy_cleanup_returned": True,
            "denial": None,
            "child_exit": terminal,
            "inventory_after": None,
            "additional_signals_after_denial": 0,
        }
    require(owner() == caller, "Caller identity changed during cleanup")
    result.update(
        observed_at_utc=datetime.now(timezone.utc).isoformat(),
        scope=scope_pin,
        scope_limit=scope["scope_limit"],
        child_pid=child.pid,
        universal_visibility_claim=False,
        native_admission=False,
    )
    write_record(output / "RESULT.json", result)
    return result
