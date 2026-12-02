"""Disabled dated shared groupselected-owned-group/source-state addendum;2026-12-02 issues220/228/267.
Read only the completed full result and one exact current owned-group view, with
the existing source/overlay guards before/after. Never signal/reap or rerun tests.
Original reported_exit1 and its retained process row are not rewritten.
"""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util
import importlib.util as _bootstrap_importlib
import json
import os
import stat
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
    __file__,
    "read_group_state_bound_02",
    {
        "READY": "bool",
        "SOURCE_REVIEW_PATH": "path",
        "SOURCE_REVIEW_SHA": "digest",
        "FIXED": "json",
        "OLD": "path",
        "V": "path",
        "CP": "path",
        "OUTPUT": "path",
        "EXPECTED_GROUP": "positive_int",
        "EXPECTED_ROW": "json",
    },
)
READY = _bound["READY"]
SOURCE_REVIEW_PATH = _bound["SOURCE_REVIEW_PATH"]
SOURCE_REVIEW_SHA = _bound["SOURCE_REVIEW_SHA"]
S = Path(__file__).absolute().parent
OLD = Path(_bound["OLD"])
V = Path(_bound["V"])
CP = Path(_bound["CP"])
FIXED = _bound["FIXED"]


def need(x, m):
    if not x:
        raise ValueError(m)


def read(path, expected=None):
    path = Path(path)
    need(
        path.is_absolute() and not any(x.is_symlink() for x in (path, *path.parents)),
        "Direct path required",
    )
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        a = os.fstat(f.fileno())
        need(
            stat.S_ISREG(a.st_mode) and a.st_size <= 64 * 1024 * 1024,
            "Bounded regular input required",
        )
        raw = f.read(64 * 1024 * 1024 + 1)
        z = os.fstat(f.fileno())
    need(
        (a.st_dev, a.st_ino, a.st_size, a.st_mode, a.st_mtime_ns)
        == (z.st_dev, z.st_ino, z.st_size, z.st_mode, z.st_mtime_ns)
        and len(raw) == a.st_size,
        "Input changed",
    )
    need(expected is None or hashlib.sha256(raw).hexdigest() == expected, "Raw pin differs")
    return raw


def pin(path, expected=None):
    raw = read(path, expected)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def save(path, value):
    raw = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400), "wb"
    ) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return pin(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def load(path, sha, name):
    _raw = read(path, sha)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def checked_completed():
    pins = {k: pin(Path(v["path"]), v["sha256"]) for k, v in FIXED.items()}
    full = json.loads(read(FIXED["full_receipt"]["path"]))
    terminal = json.loads(read(FIXED["full_terminal"]["path"]))
    intent = json.loads(read(FIXED["full_intent"]["path"]))
    need(
        full["child_exit"] == terminal["child_exit"] == 0
        and full["reported_exit"] == terminal["reported_exit"] == 1
        and full["post_guard"] == terminal["post_guard"] == "MATCH"
        and full["timed_out"] is False
        and terminal["timed_out"] is False
        and not full["errors"]
        and not terminal["errors"],
        "Different terminal failure",
    )
    need(
        full["remaining_owned_group"] == terminal["remaining_owned_group"]
        and len(full["remaining_owned_group"]) == 1
        and full["remaining_owned_group"][0].split()[:4] == _bound["EXPECTED_ROW"],
        "Only the exact retained owned-group row permits this addendum",
    )
    for key in ("stdout", "stderr"):
        p = full[key]
        pins["full_" + key] = pin(Path(p["path"]), p["sha256"])
    need(
        full["intent"] == FIXED["full_intent"] and full["terminal"] == FIXED["full_terminal"],
        "Actual full linkage differs",
    )
    return pins, full, intent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    a = parser.parse_args()
    need(
        READY and SOURCE_REVIEW_PATH is not None and SOURCE_REVIEW_SHA is not None,
        "Disabled/unreviewed addendum",
    )
    need(
        Path(sys.executable).absolute() == CP and sys.dont_write_bytecode, "Retained CP -B required"
    )
    own = pin(Path(__file__).absolute(), a.source_sha256)
    review = pin(Path(SOURCE_REVIEW_PATH), SOURCE_REVIEW_SHA)
    pins, full, intent = checked_completed()
    old = load(
        Path(FIXED["supervisor"]["path"]),
        FIXED["supervisor"]["sha256"],
        "retained_shared_group_api",
    )
    g = old.load(old.GUARD, old.GUARD_SHA, "retained_shared_source_guard")
    plan = json.loads(read(FIXED["plan"]["path"]))
    for item in plan["helpers"] + plan["inputs"]:
        pin(Path(item["path"]), item["sha256"])
    before = g.checked("baseline-ready", plan["source_head"], plan["baseline_sha256"])
    need(before == intent["source_guard"], "Current source state differs from actual full")
    overlay = old.load(old.OLD_OVERLAY_GUARD, old.OLD_OVERLAY_SHA, "retained_shared_overlay_guard")
    overlay.checked_overlays()
    coverage = pin(V / "coverage.dat")
    need(coverage["bytes"] > 0, "Actual completed coverage database required")
    out = Path(_bound["OUTPUT"])
    need(not os.path.lexists(out), "Preserve existing/partial addendum; no retry")
    out.mkdir(mode=0o700)
    save(
        out / "INTENT.json",
        {
            "started_at_utc": now(),
            "source": own,
            "review": review,
            "inputs": pins,
            "source_guard": before,
            "coverage": coverage,
            "only_group": _bound["EXPECTED_GROUP"],
            "requested_operation": "one unchanged group(selected-owned-group) read plus source guards",
            "signals": 0,
            "tests": 0,
        },
    )
    try:
        started = now()
        rows = old.group(_bound["EXPECTED_GROUP"])
        observed = now()
        after = g.checked("baseline-ready", plan["source_head"], plan["baseline_sha256"])
        overlay.checked_overlays()
        need(after == before and checked_completed()[0] == pins, "Source/completed input changed")
        need(
            pin(V / "coverage.dat") == coverage
            and pin(Path(__file__).absolute(), a.source_sha256) == own,
            "Coverage/source changed",
        )
        result = {
            "status": "CURRENT_GROUP_ABSENT_SOURCE_MATCH"
            if rows == []
            else "CURRENT_GROUP_STILL_OBSERVED_SOURCE_MATCH",
            "group_observation_started_at_utc": started,
            "group_observed_at_utc": observed,
            "group_id": _bound["EXPECTED_GROUP"],
            "remaining_owned_group": rows,
            "process_view": "unchanged successful ps -axww group-filtered view, not universal PID-namespace proof",
            "original_full_child_exit": 0,
            "original_full_reported_exit": 1,
            "original_full_receipt": pins["full_receipt"],
            "original_row_preserved": full["remaining_owned_group"],
            "source_guard": after,
            "source_before_after": "MATCH",
            "coverage": coverage,
            "inputs": pins,
            "source": own,
            "source_review": review,
            "full_result_rewritten": False,
            "core_check_performed": False,
            "tests": 0,
            "signals": 0,
            "native_admission": False,
        }
        rp = save(out / "READBACK.json", result)
        print(json.dumps({"readback": rp, "status": result["status"]}))
        return 0 if rows == [] else 2
    except BaseException as error:
        save(
            out / "FAILURE.json",
            {
                "observed_at_utc": now(),
                "error_type": type(error).__name__,
                "error": str(error),
                "partial_preserved": True,
                "tests": 0,
                "signals": 0,
                "full_result_rewritten": False,
            },
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
