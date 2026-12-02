"""Disabled finite UN observation/lint/contracts/focused/build supervisor.
2026-12-02; issues220/228/267. Reuses retained shared child/stream/deadline cleanup.
No source edits, dependency downloads, qualification, real author or native SAVE.
"""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util
import importlib.util as _bootstrap_importlib
import json
import os
import signal
import subprocess
import sys
import time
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
    "run_short_bound_02",
    {"READY": "bool", "P": "path", "GUARD": "path", "GUARD_SHA": "digest"},
)
S = Path(__file__).absolute().parent
P = Path(_bound["P"])
GUARD = Path(_bound["GUARD"])
GUARD_SHA = _bound["GUARD_SHA"]
READY = _bound["READY"]
GRACES = [(signal.SIGINT, 15), (signal.SIGTERM, 10), (signal.SIGKILL, 5)]


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def need(x, m):
    if not x:
        raise ValueError(m)


def pin(path, expected=None):
    need(path.is_file() and not path.is_symlink(), "Expected regular input")
    raw = path.read_bytes()
    result = {"path": str(path), "bytes": len(raw), "sha256": sha(raw)}
    if expected is not None:
        need(result["sha256"] == expected, "Fixed source/plan differs: " + str(path))
    return result


def load(path, expected, name):
    pin(path, expected)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def save(path, value):
    raw = (json.dumps(value, indent=2) + "\n").encode()
    with path.open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return pin(path)


def group(pgid):
    result = subprocess.run(
        ["/bin/ps", "-axww", "-o", "pid=,ppid=,pgid=,stat=,lstart=,command="],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    return [
        line
        for line in result.stdout.splitlines()
        if len(line.split(None, 4)) >= 4 and line.split(None, 4)[2] == str(pgid)
    ]


def main():
    need(READY, "Disabled combined-native short validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", required=True, choices=["observe", "lint", "contracts", "focused", "build"]
    )
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--selection-sha256", required=True)
    a = parser.parse_args()
    own = pin(Path(__file__).absolute(), a.source_sha256)
    g = load(GUARD, GUARD_SHA, "combined_native_guard")
    selected, selection_pin = g.selection(a.selection_sha256)
    need(selected["helpers"]["short"] == own, "Selected short supervisor differs")
    need(
        Path.cwd() == g.ROOT and Path(sys.executable).absolute() == P and sys.dont_write_bytecode,
        "Exact cwd/P -B required",
    )
    before = g.checked()
    for ancestor in (g.V.parent, *g.V.parent.parents):
        need(ancestor.is_dir() and not ancestor.is_symlink(), "Indirect durable validation parent")
    namespace = {
        "profile": "combined-native-engineering-validation/v1",
        "root": str(g.ROOT),
        "installed": str(g.INSTALLED),
        "selection": selection_pin,
    }
    if not os.path.lexists(g.V):
        need(a.mode == "observe", "Runtime observation establishes the fresh validation namespace")
        g.V.mkdir(mode=0o700)
        g.save(g.V / "NAMESPACE.json", namespace)
    else:
        need(g.V.is_dir() and not g.V.is_symlink(), "Indirect existing validation namespace")
        need(
            json.loads(g.read(g.V / "NAMESPACE.json")) == namespace,
            "Existing namespace belongs to another selection",
        )
    attempt = g.V / ("command-" + a.mode + "-01")
    need(not os.path.lexists(attempt), "Existing/partial attempt preserved; no retry")
    if a.mode != "observe":
        previous = json.loads(g.read(g.V / "command-observe-01/TERMINAL.json"))
        need(
            previous["child_exit"] == 0
            and previous["reported_exit"] == 0
            and previous["post_guard"] == "MATCH"
            and not previous["errors"]
            and not previous["timed_out"]
            and previous["remaining_owned_group"] == [],
            "Actual successful runtime observation required",
        )
    if a.mode == "observe":
        item = selected["helpers"]["observer"]
        command = [str(P), "-B", item["path"], "--source-sha256", item["sha256"]]
    elif a.mode == "lint":
        command = [
            str(P),
            "-B",
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "src/edgemech",
            "tests",
            "scripts/adhoc",
        ]
    elif a.mode == "contracts":
        command = [str(P), "-B", "-m", "edgemech", "check-contracts"]
    elif a.mode == "focused":
        command = [
            str(P),
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--basetemp",
            str(attempt / "fixtures"),
            "tests/test_authority_role_union_context_candidate.py",
            "tests/test_authority_role_union_contract_candidate.py",
            "tests/test_occurrence_role_union_profile_candidate.py",
            "tests/test_occurrence_role_union_profile_compatibility.py",
        ]
    else:
        item = selected["helpers"]["build"]
        command = [
            str(P),
            "-B",
            item["path"],
            "--source-sha256",
            item["sha256"],
            "--selection-sha256",
            a.selection_sha256,
        ]
    attempt.mkdir(mode=0o700)
    (attempt / "tmp").mkdir(mode=0o700)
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
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTEST_ADDOPTS": "",
            "PYTHONPATH": os.pathsep.join(
                (str(g.ROOT / "src"), str(g.INSTALLED), str(g.ROOT / "scripts/adhoc"))
            ),
            "PYTHONPYCACHEPREFIX": str(attempt / "pycache"),
            "TMPDIR": str(attempt / "tmp"),
            "XDG_CACHE_HOME": str(attempt / "cache"),
            "UV_CACHE_DIR": str(attempt / "uv"),
            "RUFF_CACHE_DIR": str(attempt / "ruff"),
            "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "PIP_NO_INDEX": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        }
    )
    limit = 900 if a.mode == "focused" else 600 if a.mode == "build" else 300
    intent = save(
        attempt / "INTENT.json",
        {
            "started_at": now(),
            "command": command,
            "cwd": str(g.ROOT),
            "mode": a.mode,
            "source": own,
            "source_guard": before,
            "selection": selection_pin,
            "deadline_seconds": limit,
            "environment_overrides": {
                k: env[k]
                for k in (
                    "PYTHONPATH",
                    "PYTHONDONTWRITEBYTECODE",
                    "PYTHONNOUSERSITE",
                    "UV_OFFLINE",
                    "PYTEST_ADDOPTS",
                    "TMPDIR",
                )
            },
            "native_calls": 0,
            "qualification_calls": 0,
            "scientific_approval": False,
        },
    )
    started = now()
    tick = time.monotonic()
    child = None
    code = None
    timed_out = False
    errors = []
    signals = []
    remaining = None

    def cleanup():
        if child is None:
            return
        for sig, grace in GRACES:
            if child.poll() is not None:
                return
            need(os.getpgid(child.pid) == child.pid, "Owned child group identity changed")
            event = {"at": now(), "signal": signal.Signals(sig).name, "members": group(child.pid)}
            save(attempt / ("SIGNAL-" + str(len(signals) + 1) + ".json"), event)
            signals.append(event)
            os.killpg(child.pid, sig)
            try:
                child.wait(timeout=grace)
                return
            except subprocess.TimeoutExpired:
                pass
        need(child.poll() is not None, "Owned child did not end after bounded cleanup")

    def interrupted(signum, frame):
        raise InterruptedError(signal.Signals(signum).name)

    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        with (attempt / "stdout").open("xb") as out, (attempt / "stderr").open("xb") as err:
            try:
                child = subprocess.Popen(
                    command,
                    cwd=g.ROOT,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    start_new_session=True,
                )
                started_pin = save(
                    attempt / "STARTED.json",
                    {
                        "at": now(),
                        "pid": child.pid,
                        "pgid": os.getpgid(child.pid),
                        "intent": intent,
                        "owned_group": group(child.pid),
                    },
                )
                print(json.dumps({"started": started_pin}), flush=True)
                try:
                    code = child.wait(timeout=limit)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    cleanup()
                    code = child.returncode
            except BaseException as exc:
                errors.append(type(exc).__name__ + ": " + str(exc))
                try:
                    cleanup()
                except BaseException as cleanup_error:
                    errors.append("cleanup: " + str(cleanup_error))
            finally:
                code = None if child is None else child.poll()
                out.flush()
                err.flush()
                os.fsync(out.fileno())
                os.fsync(err.fileno())
    finally:
        signal.signal(signal.SIGTERM, previous)
    if child is not None:
        try:
            remaining = group(child.pid)
        except BaseException as exc:
            errors.append("owned group readback: " + str(exc))
    post = "NOT_CHECKED"
    try:
        need(g.checked() == before, "Source/installed postguard differs")
        need(g.selection(a.selection_sha256)[1] == selection_pin, "Selection changed")
        pin(Path(__file__).absolute(), a.source_sha256)
        post = "MATCH"
    except BaseException as exc:
        errors.append("postguard: " + str(exc))

    success = code == 0 and not timed_out and not errors and remaining == [] and post == "MATCH"
    terminal = {
        "started_at": started,
        "finished_at": now(),
        "elapsed_seconds": time.monotonic() - tick,
        "child_exit": code,
        "timed_out": timed_out,
        "errors": errors,
        "signals": signals,
        "remaining_owned_group": remaining,
        "post_guard": post,
        "mode": a.mode,
        "native_admission": False,
        "qualification_calls": 0,
        "scientific_approval": False,
        "reported_exit": 0 if success else (code if isinstance(code, int) and code > 0 else 1),
    }
    terminal_pin = save(attempt / "TERMINAL.json", terminal)
    receipt = save(
        attempt / "receipt.json",
        {
            **terminal,
            "intent": intent,
            "terminal": terminal_pin,
            "producer": own,
            "stdout": pin(attempt / "stdout"),
            "stderr": pin(attempt / "stderr"),
            "actual_command": command,
        },
    )
    print(
        json.dumps(
            {"receipt": receipt, "child_exit": code, "reported_exit": terminal["reported_exit"]}
        ),
        flush=True,
    )
    return terminal["reported_exit"]


if __name__ == "__main__":
    raise SystemExit(main())
