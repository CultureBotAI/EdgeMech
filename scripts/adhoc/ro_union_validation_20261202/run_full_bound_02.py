"""Disabled exact combined-source full suite;2026-12-02 issues220/228/267.
One direct 7200-second owned child, retained scoped cleanup, external durable
fixtures; no1800-second audit wrapper, old-attempt retry or scientific credit.
"""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
import os
import stat
import subprocess
import sys
import time
import traceback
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
    __file__,
    "run_full_bound_02",
    {
        "READY": "bool",
        "ROOT": "path",
        "P": "path",
        "GUARDS": "path",
        "OUTPUT": "path",
        "LONG": "path",
        "CLEANUP": "path",
        "GUARDS_SHA": "digest",
        "LONG_SHA": "digest",
        "CLEANUP_SHA": "digest",
    },
)
ROOT = Path(_bound["ROOT"])
HERE = Path(__file__).absolute().parent
P = Path(_bound["P"])
GUARDS = Path(_bound["GUARDS"])
GUARDS_SHA = _bound["GUARDS_SHA"]
OUTPUT = Path(_bound["OUTPUT"])
READY = _bound["READY"]
DEADLINE_SECONDS = 7200
LONG = Path(_bound["LONG"])
LONG_SHA = _bound["LONG_SHA"]
CLEANUP = Path(_bound["CLEANUP"])
CLEANUP_SHA = _bound["CLEANUP_SHA"]


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, expected=None):
    path = Path(path)
    require(
        path.is_absolute() and not any(p.is_symlink() for p in (path, *path.parents)),
        "Absolute non-symlink input required",
    )
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        a = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(a.st_mode) and a.st_size <= 64 * 1024 * 1024,
            "Bounded regular input required",
        )
        raw = stream.read(64 * 1024 * 1024 + 1)
        b = os.fstat(stream.fileno())
    require(
        (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns, a.st_mode)
        == (b.st_dev, b.st_ino, b.st_size, b.st_mtime_ns, b.st_mode)
        and len(raw) == a.st_size,
        "Input changed",
    )
    require(expected is None or sha(raw) == expected, "Input hash differs")
    return raw


def pin(path, expected=None):
    raw = read(path, expected)
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def load_guard_library():
    raw = read(GUARDS, GUARDS_SHA)
    g = {"__name__": "ro_retained_guard_library", "__file__": str(GUARDS)}
    exec(compile(raw, str(GUARDS), "exec"), g)
    require(g["ROOT"] == ROOT and g["P"] == P, "Guard root/interpreter differs")
    return g


def child_with_scope(command, env, output, retained, adapter):
    """One owned child; scope check precedes parent wait, not child execution."""
    started = datetime.now(timezone.utc).isoformat()
    print(
        json.dumps(
            {
                "event": "guarded_command_intent",
                "started_at_utc": started,
                "command": command,
                "cwd": str(ROOT),
                "inner_deadline_seconds": DEADLINE_SECONDS,
            }
        ),
        flush=True,
    )
    tick = time.monotonic()
    process = None
    scope = None
    resolution = None
    code = None
    timed_out = False
    primary_error = None
    primary_traceback = None
    cleanup_error = None
    cleanup_traceback = None
    cleanup_attempted = False
    cleanup_confirmed = False
    phase = "Popen"

    def detail(exc):
        return {
            "type": type(exc).__name__,
            "message": str(exc),
            "errno": getattr(exc, "errno", None),
            "traceback": traceback.format_exc(),
        }

    try:
        process = subprocess.Popen(
            command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, start_new_session=True
        )
        print(
            json.dumps({"event": "owned_child_started", "pid": process.pid, "pgid": process.pid}),
            flush=True,
        )
        phase = "immediate_post_Popen_scope"
        # The child starts concurrently. This check is not a child execution barrier.
        scope = adapter["establish_scope"](process, output / "inventory-before")
        phase = "wait"
        try:
            code = process.wait(timeout=max(0.0, DEADLINE_SECONDS - (time.monotonic() - tick)))
        except subprocess.TimeoutExpired:
            timed_out, code = True, 124
    except BaseException as exc:
        primary_error, primary_traceback = exc, exc.__traceback__
        primary_detail = detail(exc)
    finally:
        try:
            if process is not None:
                cleanup_attempted = True
                if scope is None:
                    # Scope hook failed: do not leave the started pytest unhandled.
                    # Exactly one unchanged owned-group cleanup; never adapter retry.
                    retained["stop_owned_group"](process)
                    resolution = {
                        "status": "UNCHANGED_CLEANUP_AFTER_SCOPE_REFUSAL",
                        "legacy_cleanup_returned": True,
                        "child_exit": process.returncode,
                        "scope_established": False,
                        "additional_signals_after_denial": 0,
                    }
                else:
                    resolution = adapter["stop_owned_group"](
                        process, scope, output / "cleanup-resolution"
                    )
                cleanup_confirmed = True
        except BaseException as exc:
            cleanup_error, cleanup_traceback = exc, exc.__traceback__
            cleanup_detail = detail(exc)
        finally:
            # No retry or alternate signaling follows either cleanup exception.
            terminal = {
                "event": "owned_child_terminal",
                "started_at_utc": started,
                "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                "elapsed_seconds": time.monotonic() - tick,
                "child_exit": process.returncode if process is not None else None,
                "reported_exit": code,
                "timed_out": timed_out,
                "owned_group_remaining": not cleanup_confirmed,
                "owned_group_remaining_is_conservative_if_cleanup_refused": True,
                "pid": process.pid if process is not None else None,
                "pgid": process.pid if process is not None else None,
                "phase_at_wait_or_refusal": phase,
                "scope": scope,
                "scope_check_is_not_child_execution_barrier": True,
                "cleanup_attempted": cleanup_attempted,
                "cleanup_resolution": resolution,
                "primary_error": primary_detail if primary_error is not None else None,
                "cleanup_error": cleanup_detail if cleanup_error is not None else None,
                "cleanup_retries": 0,
                "alternate_signaling": False,
                "native_admission": False,
            }
            retained["write_record"](output / "CHILD-TERMINAL.json", terminal)
            print(json.dumps(terminal), flush=True)
    if cleanup_error is not None:
        raise cleanup_error.with_traceback(cleanup_traceback)
    if primary_error is not None:
        raise primary_error.with_traceback(primary_traceback)
    require(
        scope is not None and cleanup_confirmed and type(code) is int,
        "Complete child/scope/cleanup outcome required",
    )
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--selection-sha256", required=True)
    parser.add_argument("--record-parent-exit", type=int)
    a = parser.parse_args()
    require(READY, "Disabled combined full suite")
    require(Path(sys.executable).absolute() == P and sys.dont_write_bytecode, "Exact P -B required")
    own = pin(Path(__file__).absolute(), a.source_sha256)
    g = load_guard_library()
    selected, selection_pin = g["selection"](a.selection_sha256)
    require(selected["helpers"]["full"] == own, "Selected full source differs")
    if a.record_parent_exit is not None:
        require(
            0 <= a.record_parent_exit <= 255 and OUTPUT.is_dir(),
            "Exact launched output/exit required",
        )
        g["save"](
            OUTPUT / "PARENT-TERMINAL.json",
            {
                "observed_at_utc": g["now"](),
                "shell_observed_parent_exit": a.record_parent_exit,
                "source": own,
                "streams": {k: pin(OUTPUT / k) for k in ("stdout", "stderr")},
                "child_terminal": pin(OUTPUT / "CHILD-TERMINAL.json")
                if (OUTPUT / "CHILD-TERMINAL.json").exists()
                else None,
                "result": pin(OUTPUT / "RESULT.json")
                if (OUTPUT / "RESULT.json").exists()
                else None,
                "selection": selection_pin,
                "outer_native_tool_exit": "SEPARATE_OBSERVATION",
                "child_exit_not_inferred_from_parent": True,
                "native_admission": False,
            },
        )
        return 0
    require(Path.cwd() == ROOT, "Exact UN cwd required")
    before = g["checked"]()
    for mode in ("observe", "lint", "contracts", "focused"):
        previous = OUTPUT.parent / ("command-" + mode + "-01")
        terminal = json.loads(read(previous / "TERMINAL.json"))
        intent = json.loads(read(previous / "INTENT.json"))
        require(
            terminal["child_exit"] == 0
            and terminal["reported_exit"] == 0
            and terminal["remaining_owned_group"] == []
            and terminal["post_guard"] == "MATCH"
            and not terminal["errors"]
            and not terminal["timed_out"],
            "Required short check did not pass",
        )
        require(
            intent["source_guard"] == before and intent["selection"] == selection_pin,
            "Prior check binds another source/selection",
        )
    require(
        OUTPUT.is_dir() and {p.name for p in OUTPUT.iterdir()} == {"stdout", "stderr"},
        "Exclusive caller-owned fresh console output required",
    )
    for path in (OUTPUT, *OUTPUT.parents):
        require(not path.is_symlink(), "Indirect output")
    read(LONG, LONG_SHA)
    adapter = {"__name__": "combined_retained_scoped_cleanup", "__file__": str(CLEANUP)}
    exec(compile(read(CLEANUP, CLEANUP_SHA), str(CLEANUP), "exec"), adapter)
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "PATH",
            "HOME",
            "USER",
            "LOGNAME",
            "SHELL",
            "LANG",
            "LC_ALL",
            "LC_CTYPE",
            "TZ",
            "RO_UNION_HELPER_INPUTS",
            "RO_UNION_HELPER_INPUTS_SHA256",
        }
    }
    env.update(
        PYTHONPATH=os.pathsep.join(
            (str(ROOT / "src"), str(g["INSTALLED"]), str(ROOT / "scripts/adhoc"))
        ),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        PYTEST_ADDOPTS="",
        UV_OFFLINE="1",
        UV_PYTHON_DOWNLOADS="never",
        PIP_NO_INDEX="1",
    )
    for key, name in {
        "TMPDIR": "tmp",
        "XDG_CACHE_HOME": "cache",
        "UV_CACHE_DIR": "uv-cache",
        "RUFF_CACHE_DIR": "ruff-cache",
        "PYTHONPYCACHEPREFIX": "pycache",
    }.items():
        directory = OUTPUT / name
        directory.mkdir(mode=0o700)
        env[key] = str(directory)
    command = [
        str(P),
        "-B",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "--basetemp",
        str(OUTPUT / "fixtures"),
    ]
    started = g["now"]()
    g["save"](
        OUTPUT / "INTENT.json",
        {
            "started_at_utc": started,
            "argv": command,
            "cwd": str(ROOT),
            "source": own,
            "before": before,
            "selection": selection_pin,
            "retained_child_source": pin(LONG, LONG_SHA),
            "cleanup_adapter": pin(CLEANUP, CLEANUP_SHA),
            "deadline_seconds": 7200,
            "outer_deadline_seconds": None,
            "kind": "DIRECT_NATIVE_TOOL_GUARDED_FULL",
            "attempt_limit": 1,
            "selected_environment": {
                k: env[k]
                for k in (
                    "PYTHONPATH",
                    "PYTHONDONTWRITEBYTECODE",
                    "PYTHONNOUSERSITE",
                    "PYTEST_ADDOPTS",
                    "UV_OFFLINE",
                    "UV_PYTHON_DOWNLOADS",
                    "TMPDIR",
                    "XDG_CACHE_HOME",
                )
            },
            "native_calls": 0,
            "retained_RO_replay": False,
            "scientific_approval": False,
            "calibration_credit": 0,
            "production_credit": 0,
        },
    )
    tick = time.monotonic()
    try:
        code = child_with_scope(command, env, OUTPUT, adapter["_g"], adapter)
    except BaseException as error:
        g["save"](
            OUTPUT / "REFUSAL.json",
            {
                "observed_at_utc": g["now"](),
                "error_type": type(error).__name__,
                "error": str(error),
                "traceback": traceback.format_exc(),
                "postguard_completed": False,
                "cleanup_repeated": False,
                "native_admission": False,
            },
        )
        raise
    after = g["checked"]()
    require(
        after == before and g["selection"](a.selection_sha256)[1] == selection_pin,
        "Postguard/input differs",
    )
    require(pin(Path(__file__).absolute(), a.source_sha256) == own, "Supervisor source changed")
    child = json.loads(read(OUTPUT / "CHILD-TERMINAL.json"))
    g["save"](
        OUTPUT / "POST-GUARD.json",
        {
            "status": "MATCH",
            "source_and_installed": after,
            "child_reported_exit": code,
            "native_admission": False,
        },
    )
    result = {
        "started_at_utc": started,
        "finished_at_utc": g["now"](),
        "child_exit": child["child_exit"],
        "reported_exit": code,
        "timed_out": child["timed_out"],
        "elapsed_seconds": time.monotonic() - tick,
        "before_after": "MATCH",
        "source_files": 716,
        "canonical_files": 14,
        "installed_files": 345,
        "mode": "suite",
        "deadline_seconds": 7200,
        "native_calls": 0,
        "retained_RO_replay": False,
        "scientific_approval": False,
        "calibration_credit": 0,
        "production_credit": 0,
    }
    g["save"](OUTPUT / "RESULT.json", result)
    print(json.dumps(result), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
