"""Finite exact shared union validation;2026-12-02;issues220/228/267.
Reuses shared202 process-group/deadline/streams and211 offline package mechanics.
Full mode runs directly, never inside the1800s audit wrapper. Other modes are
bounded short commands. No skipped tests, install, source edits or auto retry.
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
    "run_core_bound_02",
    {
        "READY": "bool",
        "CP": "path",
        "P": "path",
        "GUARD": "path",
        "OLD_OVERLAY_GUARD": "path",
        "OLD_PLAN": "path",
        "PLAN": "path",
        "GUARD_SHA": "digest",
        "OLD_OVERLAY_SHA": "digest",
        "OLD_PLAN_SHA": "digest",
        "UV": "path",
        "ADDENDUM_ROOT": "path",
        "ADDENDUM_REVIEW_PATH": "path",
        "ADDENDUM_SHA": "digest",
        "ADDENDUM_REVIEW_SHA": "digest",
        "EXPECTED_GROUP": "positive_int",
        "EXPECTED_ROW": "json",
        "FULL_RECEIPT_SHA": "digest",
    },
)

S = Path(__file__).absolute().parent
ADDENDUM_ROOT = Path(_bound["ADDENDUM_ROOT"])
ADDENDUM_SHA = _bound["ADDENDUM_SHA"]
ADDENDUM_REVIEW_PATH = _bound["ADDENDUM_REVIEW_PATH"]
ADDENDUM_REVIEW_SHA = _bound["ADDENDUM_REVIEW_SHA"]
ORCHESTRATION = S.parents[3]
CP = Path(_bound["CP"])
P = Path(_bound["P"])
GUARD = Path(_bound["GUARD"])
GUARD_SHA = _bound["GUARD_SHA"]
OLD_OVERLAY_GUARD = Path(_bound["OLD_OVERLAY_GUARD"])
OLD_OVERLAY_SHA = _bound["OLD_OVERLAY_SHA"]
OLD_PLAN = Path(_bound["OLD_PLAN"])
OLD_PLAN_SHA = _bound["OLD_PLAN_SHA"]
PLAN = Path(_bound["PLAN"])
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


def snapshot(g, expected, source_head, baseline_sha):
    pin(g.BUILD / "manifest.json", expected)
    m = json.loads((g.BUILD / "manifest.json").read_bytes())
    need(
        m["tracked_files"] == 2054
        and len(m["files"]) == 2054
        and m["source_head"] == source_head
        and m["baseline_sha256"] == baseline_sha,
        "Actual snapshot bindings differ",
    )
    need(len({x["path"] for x in m["files"]}) == 2054, "Duplicate snapshot member")
    for item in m["files"]:
        original = g.ROOT / item["path"]
        copy = g.BUILD / "source" / item["path"]
        x = os.readlink(original).encode() if item["mode"] == "120000" else g.raw(original)
        y = os.readlink(copy).encode() if item["mode"] == "120000" else g.raw(copy)
        need(
            x == y and sha(y) == item["sha256"] and len(y) == item["bytes"],
            "Snapshot source drift: " + item["path"],
        )
    return pin(g.BUILD / "manifest.json", expected)


def core_addendum(g, before):
    need(
        all(x is not None for x in (ADDENDUM_SHA, ADDENDUM_REVIEW_PATH, ADDENDUM_REVIEW_SHA)),
        "Actual group addendum and independent review remain unbound",
    )
    path = ADDENDUM_ROOT / "actual-group-readback-01/READBACK.json"
    addendum_pin = pin(path, ADDENDUM_SHA)
    review_pin = pin(Path(ADDENDUM_REVIEW_PATH), ADDENDUM_REVIEW_SHA)
    value = json.loads(path.read_bytes())
    need(
        value["status"] == "CURRENT_GROUP_ABSENT_SOURCE_MATCH"
        and value["group_id"] == _bound["EXPECTED_GROUP"]
        and value["remaining_owned_group"] == []
        and value["source_before_after"] == "MATCH"
        and value["source_guard"] == before
        and value["original_full_child_exit"] == 0
        and value["original_full_reported_exit"] == 1
        and value["full_result_rewritten"] is False,
        "Actual dated exact group/source addendum required",
    )
    need(
        value["original_full_receipt"]["sha256"] == _bound["FULL_RECEIPT_SHA"],
        "Different full result is ineligible",
    )
    for item in value["inputs"].values():
        pin(Path(item["path"]), item["sha256"])
    terminal = json.loads((g.V / "command-full-01/TERMINAL.json").read_bytes())
    need(
        terminal["child_exit"] == 0
        and terminal["reported_exit"] == 1
        and terminal["post_guard"] == "MATCH"
        and not terminal["errors"]
        and not terminal["timed_out"]
        and len(terminal["remaining_owned_group"]) == 1
        and terminal["remaining_owned_group"][0].split()[:4] == _bound["EXPECTED_ROW"],
        "Original exact terminal failure differs",
    )
    need(group(_bound["EXPECTED_GROUP"]) == [], "Current exact group view is not empty")
    coverage = pin(g.V / "coverage.dat", value["coverage"]["sha256"])
    need(coverage == value["coverage"], "Actual full coverage database changed")
    return {
        "addendum": addendum_pin,
        "independent_review": review_pin,
        "original_full_reported_exit": 1,
        "coverage": coverage,
        "original_full_result_preserved": True,
    }


def main():
    need(READY, "Disabled prospective shared validation supervisor")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["core"])
    p.add_argument("--source-sha256", required=True)
    p.add_argument("--source-head", required=True)
    p.add_argument("--baseline-sha256", required=True)
    p.add_argument("--expect-plan", required=True)
    p.add_argument("--manifest-sha256")
    a = p.parse_args()
    own = pin(Path(__file__).absolute(), a.source_sha256)
    plan_pin = pin(PLAN, a.expect_plan)
    plan = json.loads(PLAN.read_bytes())
    need(plan["status"] == "ROOT_SELECTED_ACTUAL_VALIDATION", "Unissued validation plan")
    need(
        a.source_head == plan["source_head"] and a.baseline_sha256 == plan["baseline_sha256"],
        "Actual source/baseline differs from reviewed plan",
    )
    for item in [*plan["helpers"], *plan["inputs"]]:
        need(
            type(item["sha256"]) is str
            and len(item["sha256"]) == 64
            and all(x in "0123456789abcdef" for x in item["sha256"]),
            "Unbound helper/input pin",
        )
    for item in plan["helpers"]:
        pin(Path(item["path"]), item["sha256"])
    for item in plan["inputs"]:
        pin(Path(item["path"]), item["sha256"])
    g = load(GUARD, GUARD_SHA, "category212_guard")
    before = g.checked("baseline-ready", a.source_head, a.baseline_sha256)
    overlay = load(OLD_OVERLAY_GUARD, OLD_OVERLAY_SHA, "category212_retained_overlay_guard")
    overlay.checked_overlays()
    pin(OLD_PLAN, OLD_PLAN_SHA)
    old = json.loads(OLD_PLAN.read_bytes())["future_commands"]
    need(
        Path(sys.executable).resolve() == CP.resolve(),
        "Supervisor must use retained CLAW interpreter",
    )
    pin(CP.resolve(), "b6019173e99ba481ce8a2852ffbf19cdaa9b7352d7e40c92bbd408d47da11b2b")
    for parent in (g.V.parent, *g.V.parent.parents):
        need(parent.is_dir() and not parent.is_symlink(), "External validation ancestor differs")
        need(
            not (
                (parent / "pyproject.toml").is_file()
                and (parent / "src/kg_microbe_fleet/fleet.yaml").is_file()
            ),
            "CLAW-marked fixture ancestor",
        )
    need(
        len(
            str(
                g.V
                / "p/test_csv_failure_replaces_prev0/m/proposals/v1/metpo_proposal_classes_robot.tsv"
            )
            + ":4: invalid TSV: "
        )
        < 200,
        "Fixture path consumes error excerpt",
    )
    namespace = {
        "profile": "shared-union-validation-namespace/v1",
        "root": str(g.ROOT),
        "source_head": a.source_head,
        "plan": plan_pin,
    }
    if not os.path.lexists(g.V):
        need(
            a.mode == "baseline-check",
            "First validation operation must establish baseline-check namespace",
        )
        g.V.mkdir(mode=0o700)
        save(g.V / "NAMESPACE.json", namespace)
    else:
        need(g.V.is_dir() and not g.V.is_symlink(), "External validation namespace is indirect")
        pin(g.V / "NAMESPACE.json")
        need(
            json.loads((g.V / "NAMESPACE.json").read_bytes()) == namespace,
            "Existing validation namespace belongs to another plan; preserve it",
        )
    attempt = g.V / ("command-" + a.mode + "-01")
    need(not os.path.lexists(attempt), "Prior attempt preserved; no retry in place")
    if a.mode == "full":
        for prior in ("baseline-check", "full-lint", "helper-lint", "listed-mypy", "targeted-mypy"):
            previous = json.loads(
                (g.V / ("command-" + prior + "-01") / "TERMINAL.json").read_bytes()
            )
            prior_intent = json.loads(
                (g.V / ("command-" + prior + "-01") / "INTENT.json").read_bytes()
            )
            need(
                previous["reported_exit"] == 0
                and previous["child_exit"] == 0
                and previous["post_guard"] == "MATCH"
                and previous["remaining_owned_group"] == []
                and not previous["errors"]
                and not previous["timed_out"],
                "All required short checks must pass before full launch",
            )
            need(
                prior_intent["source_guard"] == before and prior_intent["plan"] == plan_pin,
                "Short checks bind different source/plan",
            )
        need(
            not os.path.lexists(g.V / "p") and not os.path.lexists(g.V / "coverage.dat"),
            "Prior test state exists",
        )
        command = [
            str(CP),
            "-B",
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "--durations=20",
            "--cov=src",
            "--cov=cli.main",
            "--cov=plugins.repository_settings",
            "--cov=plugins.lock_manager",
            "--cov=plugins.git_integration",
            "--cov=plugins.just_runner",
            "--cov-report=term-missing",
            "--cov-fail-under=70",
            "--basetemp",
            str(g.V / "p"),
            "-o",
            "cache_dir=" + str(g.V / "c"),
        ]
    elif a.mode in {"core", "full-lint", "listed-mypy", "targeted-mypy"}:
        key = {
            "core": "core_coverage",
            "full-lint": "full_ruff",
            "listed-mypy": "listed_mypy",
            "targeted-mypy": "targeted_mypy",
        }[a.mode]
        command = list(old[key])
        if a.mode.endswith("mypy"):
            command[command.index("--cache-dir") + 1] = str(g.V / a.mode)
            if a.mode == "targeted-mypy":
                command[-1] = (
                    "src/kg_microbe_governance/artifacts/scripts/authority_role_union_witness_qualification.py"
                )
        if a.mode == "core":
            core_prerequisite = core_addendum(g, before)
            # The exact original reported_exit1 remains immutable; only this
            # independently reviewed dated group/source addendum permits core.
    elif a.mode == "helper-lint":
        command = [
            str(P),
            "-B",
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "tests/test_authority_role_union_packaging.py",
        ]
    elif a.mode == "baseline-check":
        command = [
            str(CP),
            "-B",
            "-m",
            "kg_microbe_skills.template_cli",
            "check-baseline",
            "--source-root",
            str(g.ROOT),
        ]
    elif a.mode == "snapshot":
        need(not os.path.lexists(g.BUILD), "Prior build snapshot exists")
        command = [
            str(CP),
            "-B",
            str(S / "snapshot_shared_union_bound_02.py"),
            "--source-head",
            a.source_head,
            "--baseline-sha256",
            a.baseline_sha256,
        ]
    else:
        need(a.manifest_sha256 is not None, "Actual manifest digest required")
        snapshot(g, a.manifest_sha256, a.source_head, a.baseline_sha256)
        if a.mode == "build":
            need(not os.path.lexists(g.BUILD / "dist"), "Prior build distribution exists")
            command = [
                _bound["UV"],
                "build",
                "--offline",
                "--no-build-isolation",
                "--no-python-downloads",
                "--python",
                str(CP),
                "--out-dir",
                str(g.BUILD / "dist"),
                str(g.BUILD / "source"),
            ]
        else:
            need(
                not os.path.lexists(g.BUILD / "wheel-readback.json"),
                "Prior package readback exists",
            )
            command = [
                str(CP),
                "-B",
                str(S / "readback_wheel_shared_union_bound_02.py"),
                "--manifest-sha256",
                a.manifest_sha256,
                "--source-head",
                a.source_head,
                "--baseline-sha256",
                a.baseline_sha256,
            ]
    need(
        a.mode in {"build", "readback"} or a.manifest_sha256 is None, "Unexpected manifest argument"
    )
    attempt.mkdir(mode=0o700)
    (attempt / "tmp").mkdir()
    env = os.environ.copy()
    env.update(
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTEST_ADDOPTS": "",
            "PYTHONPATH": ":".join(
                [str(g.ROOT / "src"), str(g.ROOT), *(str(x) for x in overlay.OVERLAYS)]
            ),
            "COVERAGE_FILE": str(g.V / "coverage.dat"),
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
    limit = 10800 if a.mode == "full" else 300
    intent = save(
        attempt / "INTENT.json",
        {
            "started_at": now(),
            "native_argv": sys.orig_argv,
            "command": command,
            "cwd": str(g.ROOT),
            "mode": a.mode,
            "source_guard": before,
            "plan": plan_pin,
            "deadline_seconds": limit,
            "environment_overrides": {
                k: env[k]
                for k in (
                    "PYTHONPATH",
                    "COVERAGE_FILE",
                    "PYTHONPYCACHEPREFIX",
                    "TMPDIR",
                    "UV_OFFLINE",
                    "PYTEST_ADDOPTS",
                )
            },
            "aggregate_threshold": 70,
            "separate_core_threshold": 60,
            "inherited_environment_not_serialized": True,
            "core_prerequisite": core_prerequisite,
            "actual_core_source": own,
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
        need(
            g.checked("baseline-ready", a.source_head, a.baseline_sha256) == before,
            "Source postguard differs",
        )
        overlay.checked_overlays()
        pin(PLAN, a.expect_plan)
        for item in plan["helpers"]:
            pin(Path(item["path"]), item["sha256"])
        for item in plan["inputs"]:
            pin(Path(item["path"]), item["sha256"])
        if a.mode in {"build", "readback"}:
            snapshot(g, a.manifest_sha256, a.source_head, a.baseline_sha256)
        need(core_addendum(g, before) == core_prerequisite, "Core prerequisite/coverage changed")
        pin(Path(__file__).absolute(), a.source_sha256)
        post = "MATCH"
    except BaseException as exc:
        errors.append("postguard: " + str(exc))
    collection = None
    if a.mode == "full" and (g.V / "c/v/cache/nodeids").is_file():
        try:
            nodeids = json.loads((g.V / "c/v/cache/nodeids").read_bytes())
            need(
                isinstance(nodeids, list)
                and all(type(x) is str for x in nodeids)
                and len(nodeids) == len(set(nodeids)),
                "Malformed actual collected nodeIDs",
            )
            collection = {
                "pin": pin(g.V / "c/v/cache/nodeids"),
                "count": len(nodeids),
                "count_is_not_execution_or_pass_count": True,
            }
        except BaseException as exc:
            errors.append("collection readback: " + str(exc))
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
        "actual_collection": collection,
        "mode": a.mode,
        "native_admission": False,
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
            "producer": pin(Path(__file__)),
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
