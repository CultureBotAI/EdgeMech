"""Disabled exclusive full-package transport after exact12 overlay; no grants or native calls."""

import argparse
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util
import importlib.util as _bootstrap_importlib
import json
import os
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from pathlib import Path as _BootstrapPath

# Prospective parameterized source; not historically executed.
_bootstrap_path = _BootstrapPath(__file__).absolute().parent / "ro_union_package_inputs_20261202.py"
if (
    _bootstrap_path.is_symlink()
    or _bootstrap_hashlib.sha256(_bootstrap_path.read_bytes()).hexdigest()
    != "3da52ef1e506534ad4eeca131c6e8d0822d75952bee3831bf77709da043ee146"
):
    raise ValueError("Input boundary source differs")
_bootstrap_spec = _bootstrap_importlib.spec_from_file_location(
    "ro_union_package_input_boundary", _bootstrap_path
)
_bootstrap_module = _bootstrap_importlib.module_from_spec(_bootstrap_spec)
_bootstrap_spec.loader.exec_module(_bootstrap_module)
_bound = _bootstrap_module.bind(
    __file__,
    "place_canary_package_bound_03",
    {
        "ROOT": "path",
        "OWNER": "path",
        "CLAW": "path",
        "PYTHON": "path",
        "HERE": "path",
        "ATTEMPT": "path",
        "PATCH": "path",
        "MANIFEST": "path",
        "PRIMITIVE": "path",
        "CREATION": "path",
        "DATA": "path",
        "GUARDS": "path",
        "BINDINGS": "path",
        "FUTURE": "path",
        "OVERLAY": "path",
        "DONOR_GUARD": "path",
        "SOURCE_REVIEW": "json",
        "CREATION_SHA": "digest",
        "PATCH_SHA": "digest",
        "MANIFEST_SHA": "digest",
        "PRIMITIVE_SHA": "digest",
        "CREATOR_SHA": "digest",
        "GUARDS_SHA": "digest",
        "BINDINGS_SHA": "digest",
        "FUTURE_SHA": "digest",
        "OVERLAY_SHA": "digest",
        "DONOR_GUARD_SHA": "digest",
        "READY": "bool",
    },
)
ROOT = Path(_bound["ROOT"])
OWNER = Path(_bound["OWNER"])
CLAW = Path(_bound["CLAW"])
PYTHON = Path(_bound["PYTHON"])
HERE = Path(_bound["HERE"])
ATTEMPT = Path(_bound["ATTEMPT"])
PATCH = Path(_bound["PATCH"])
MANIFEST = Path(_bound["MANIFEST"])
PRIMITIVE = Path(_bound["PRIMITIVE"])
CREATION = Path(_bound["CREATION"])
READY = _bound["READY"]
SOURCE_REVIEW = _bound["SOURCE_REVIEW"]
CREATION_SHA = _bound["CREATION_SHA"]
HEAD = "3082a6694617f42d71adf8b4aab7c3be44588f50"
TREE = "f56439b1a0b9c26d3a459e0397d77ecc90746f20"
OWNER_HEAD = "7510827b2f21df1603e1f6697456ffb0d4f45a09"
CANONICAL_HEAD = "f841b1dff874e78d1a14075413be6a92c90f1378"
BRANCH = "campaign/science-ro-union-canary-20261202"
ORIGIN = "https://github.com/CultureBotAI/EdgeMech.git"
PATCH_SHA = _bound["PATCH_SHA"]
MANIFEST_SHA = _bound["MANIFEST_SHA"]
PRIMITIVE_SHA = _bound["PRIMITIVE_SHA"]
CREATOR_SHA = _bound["CREATOR_SHA"]
CLAW_MODULE_PINS = {
    "plugins/repository_settings.py": "bc305a8b2d1f8f57d2d6ba15bde9b28c679caadff24974512b7a698671586359",
    "plugins/lock_manager.py": "6cf8b187f727d85b500478e9486c7fbc43b42a17b3b08527d9f59d33f85c9059",
}

DATA = Path(_bound["DATA"])
GUARDS = Path(_bound["GUARDS"])
GUARDS_SHA = _bound["GUARDS_SHA"]
BINDINGS = Path(_bound["BINDINGS"])
BINDINGS_SHA = _bound["BINDINGS_SHA"]
FUTURE = Path(_bound["FUTURE"])
FUTURE_SHA = _bound["FUTURE_SHA"]
OVERLAY = Path(_bound["OVERLAY"])
OVERLAY_SHA = _bound["OVERLAY_SHA"]
DONOR_GUARD = Path(_bound["DONOR_GUARD"])
DONOR_GUARD_SHA = _bound["DONOR_GUARD_SHA"]
FINAL_MANIFEST_REL = ".temp/science-v4-ro2200-union-source-20261202/package/initial-manifest.json"


def require(value, message):
    if not value:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, expected=None, size=None):
    path = Path(path)
    require(
        path.is_absolute() and not any(p.is_symlink() for p in (path, *path.parents)),
        "Indirect input refused",
    )
    before = path.stat()
    require(
        stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid(),
        "Owned regular input required",
    )
    raw = path.read_bytes()
    after = path.stat()
    require(
        (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns),
        "Input changed while read",
    )
    require(expected is None or sha(raw) == expected, "Raw hash differs")
    require(size is None or len(raw) == size, "Raw size differs")
    return raw, {"sha256": sha(raw), "bytes": len(raw), "mode": stat.S_IMODE(after.st_mode)}


def write(name, value):
    raw = (
        value
        if isinstance(value, bytes)
        else (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    )
    fd = os.open(ATTEMPT / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fchmod(f.fileno(), 0o400)
        os.fsync(f.fileno())
    fd = os.open(ATTEMPT, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def git(*args):
    return subprocess.check_output(
        ["/usr/bin/git", "--no-optional-locks", "-C", str(ROOT), *args],
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
        timeout=60,
    )


def identity():
    require(
        git("rev-parse", "--show-toplevel").decode().strip() == str(ROOT), "Wrong publication root"
    )
    require(git("rev-parse", "HEAD").decode().strip() == HEAD, "Publication HEAD changed")
    require(git("rev-parse", "HEAD^{tree}").decode().strip() == TREE, "Publication tree changed")
    require(git("branch", "--show-current").decode().strip() == BRANCH, "Wrong publication branch")
    require(
        git("remote", "get-url", "origin").decode().strip() == ORIGIN, "Wrong publication origin"
    )
    require(
        all(row.startswith(b"H ") for row in git("ls-files", "-v", "-z").split(b"\0") if row),
        "Skip-worktree or assume-unchanged index flags refused",
    )


def index():
    result = {}
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        meta, name = row.split(b"\t", 1)
        mode, blob, stage = meta.decode().split()
        path = name.decode()
        require(stage == "0" and mode in {"100644", "100755"}, "Unmerged/nonregular index refused")
        require(not Path(path).is_absolute() and ".." not in Path(path).parts, "Unsafe index path")
        result[path] = {"git_mode": mode, "git_blob": blob}
    return result


def canonical():
    result = {}
    for directory, dirs, files in os.walk(ROOT / "reviews/structured", followlinks=False):
        require(
            not Path(directory).is_symlink()
            and all(not (Path(directory) / d).is_symlink() for d in dirs),
            "Indirect canonical path",
        )
        for name in files:
            path = Path(directory) / name
            result[str(path.relative_to(ROOT))] = read(path)[1]
    return result


def owner_identity():
    identity()
    require(
        not any(p.is_symlink() for p in (OWNER, OWNER / ".git", *OWNER.parents)),
        "Indirect common owner refused",
    )
    command = ["/usr/bin/git", "--no-optional-locks", "-C", str(OWNER)]
    require(
        subprocess.check_output(command + ["rev-parse", "HEAD"], timeout=30).decode().strip()
        == OWNER_HEAD,
        "Common owner HEAD differs",
    )
    require(
        subprocess.check_output(command + ["remote", "get-url", "origin"], timeout=30)
        .decode()
        .strip()
        == ORIGIN,
        "Common owner origin differs",
    )
    common = Path(git("rev-parse", "--git-common-dir").decode().strip())
    if not common.is_absolute():
        common = ROOT / common
    require(common.resolve() == OWNER / ".git", "Wrong common Git owner")


def load_guard(name, path, digest):
    read(path, digest)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def metadata():
    b = json.loads(read(BINDINGS, BINDINGS_SHA)[0])
    g = json.loads(read(GUARDS, GUARDS_SHA)[0])
    f = json.loads(read(FUTURE, FUTURE_SHA)[0])
    for label in (
        "overlay_intent",
        "overlay_completion",
        "final_freeze_completion",
        "final_manifest",
        "final_freeze_actual_review",
        "source_review",
    ):
        r = f[label]
        require(
            type(r["path"]) is str and type(r["sha256"]) is str,
            "Actual " + label + " remains unbound",
        )
        read(Path(r["path"]), r["sha256"])
    require(
        f["final_manifest"]["path"] == str(DATA / FINAL_MANIFEST_REL),
        "Final manifest donor differs",
    )
    intent = json.loads(read(Path(f["overlay_intent"]["path"]), f["overlay_intent"]["sha256"])[0])
    applied = json.loads(
        read(Path(f["overlay_completion"]["path"]), f["overlay_completion"]["sha256"])[0]
    )
    require(
        intent["root"] == str(ROOT)
        and intent["branch"] == BRANCH
        and intent["head"] == HEAD
        and intent["patch_sha256"] == PATCH_SHA,
        "Actual overlay intent differs",
    )
    require(
        applied["head"] == HEAD
        and applied["branch"] == BRANCH
        and applied["patch_sha256"] == PATCH_SHA
        and applied["other_base_index_head_canonical"] == "MATCH"
        and len(applied["files"]) == 12,
        "Actual overlay completion differs",
    )
    final = json.loads(
        read(Path(f["final_freeze_completion"]["path"]), f["final_freeze_completion"]["sha256"])[0]
    )
    require(
        final["manifest"]["path"] == f["final_manifest"]["path"]
        and final["manifest"]["sha256"] == f["final_manifest"]["sha256"],
        "Actual frozen manifest differs",
    )
    require(
        final["source_freeze_calls"] == 1
        and final["source_verify_calls"] == 1
        and final["manifest_members"] == 427
        and final["data_file_count"] == 430
        and final["existing422_UN716_index710_canonical14_IR345_post_guard"] == "MATCH",
        "Actual final freeze scope differs",
    )
    manifest = json.loads(read(Path(f["final_manifest"]["path"]), f["final_manifest"]["sha256"])[0])
    require(
        manifest["files"] == b["manifest_members"]
        and manifest["cases"] == b["cases"]
        and manifest["presentations"] == b["presentations"],
        "Exact final closed package differs",
    )
    require(
        manifest["schema"] == "edgemech-calibration-round/v2"
        and manifest["scientific_status"] == "unassessed"
        and manifest["thresholds_changed"] is False,
        "Package status differs",
    )
    base = json.loads(
        read(Path(b["source_completion"]["path"]), b["source_completion"]["sha256"])[0]
    )
    pres = json.loads(
        read(Path(b["presentation_completion"]["path"]), b["presentation_completion"]["sha256"])[0]
    )
    inventories = [base["target_files"], pres["new_files"], final["new_files"]]
    require([len(r) for r in inventories] == [415, 7, 8], "Actual data inventory portions differ")
    allfiles = {}
    for part in inventories:
        require(set(part).isdisjoint(allfiles), "Data inventory overlap")
        allfiles.update(part)
    require(len(allfiles) == 430, "Actual final data inventory differs")
    require(
        b["existing_overlay_members"]
        == [r for r in b["manifest_members"] if r["path"] in g["UN_current_files"]],
        "Overlay intersection changed",
    )
    require(
        b["exclusive_package_members"]
        == [r for r in b["manifest_members"] if r["path"] not in g["UN_current_files"]],
        "Exclusive package set changed",
    )
    for row in b["manifest_members"]:
        require(
            allfiles[row["path"]]["sha256"] == row["sha256"], "Frozen donor/member hash differs"
        )
    for row in b["existing_overlay_members"]:
        require(
            g["UN_current_files"][row["path"]]["sha256"] == row["sha256"],
            "Runtime/package collision",
        )
    require(
        len(b["existing_overlay_members"]) == 196 and len(b["exclusive_package_members"]) == 231,
        "Exact package partition differs",
    )
    require(
        all(r["path"].startswith(".temp/") for r in b["exclusive_package_members"]),
        "New package path escaped fixed private prefix",
    )
    require(
        allfiles[FINAL_MANIFEST_REL]["sha256"] == f["final_manifest"]["sha256"],
        "Data manifest digest differs",
    )
    for key in ("route", "dispatch", "package_review"):
        r = b[key]
        read(Path(r["path"]), r["sha256"])
    read(PRIMITIVE, PRIMITIVE_SHA)
    for rel, h in CLAW_MODULE_PINS.items():
        read(CLAW / rel, h)
    return b, g, f, intent, {"target_files": allfiles}


def target_state(overlay, intent, g, extras):
    overlay.after_state(intent["before"])
    require(
        index() == g["UN_index"] and canonical() == g["UN_canonical"],
        "Target index/canonical differs from exact original baseline",
    )
    expected = dict(g["UN_current_files"])
    expected.update(extras)
    seen = set()
    for parent, dirs, names in os.walk(ROOT, followlinks=False):
        require(
            not Path(parent).is_symlink()
            and all(not (Path(parent) / n).is_symlink() for n in dirs),
            "Indirect target directory",
        )
        for name in names:
            p = Path(parent) / name
            rel = str(p.relative_to(ROOT))
            if rel == ".git":
                continue
            require(rel in expected, "Unexpected target file, including ignored files")
            r = expected[rel]
            actual = read(p, r["sha256"], r["bytes"])[1]
            require(actual["mode"] == r["mode"], "Target mode differs")
            seen.add(rel)
    require(seen == set(expected), "Target physical closure incomplete")
    return {
        "files": len(seen),
        "index": 710,
        "canonical": 14,
        "overlay": "MATCH",
        "package_additions": len(extras),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    args = parser.parse_args()
    require(READY, "Disabled exact canary package placement")
    require(
        sys.dont_write_bytecode
        and Path(sys.executable).absolute() == PYTHON
        and Path.cwd() == ROOT,
        "Exact canary root/interpreter/-B required",
    )
    require(
        os.environ.get("PYTHONPATH") == str(CLAW) + ":" + str(CLAW / "src")
        and os.environ.get("PYTHONNOUSERSITE") == "1",
        "Closed metadata import environment required",
    )
    source = read(Path(__file__).absolute(), args.source_sha256)[1]
    b, g, f, intent, data = metadata()
    overlay = load_guard("canary_exact_overlay_guard", OVERLAY, OVERLAY_SHA)
    donor = load_guard("canary_donor_runtime_guard", DONOR_GUARD, DONOR_GUARD_SHA)
    overlay.inputs()
    donor.runtime_guard(g)
    donor.data_inventory(data)
    before = target_state(overlay, intent, g, {})
    expected_additions = b["exclusive_package_members"] + [
        {"path": FINAL_MANIFEST_REL, "sha256": f["final_manifest"]["sha256"]}
    ]
    require(
        len(expected_additions) == 232 and len({r["path"] for r in expected_additions}) == 232,
        "Closed232 transport outputs differ",
    )
    require(
        not os.path.lexists(ATTEMPT)
        and all(not os.path.lexists(ROOT / r["path"]) for r in expected_additions),
        "Existing/partial transport refused",
    )
    primitive = load_guard("canary_package_primitive473", PRIMITIVE, PRIMITIVE_SHA)
    attempted = False
    copies = 0
    extras = {}
    try:
        with primitive.metadata_lease(CLAW), primitive.bounded(120):
            require(metadata() == (b, g, f, intent, data), "Input metadata changed before lease")
            overlay.inputs()
            donor.runtime_guard(g)
            donor.data_inventory(data)
            require(
                target_state(overlay, intent, g, {}) == before, "Canary state changed before lease"
            )
            require(
                not os.path.lexists(ATTEMPT)
                and all(not os.path.lexists(ROOT / r["path"]) for r in expected_additions),
                "Output appeared before lease",
            )
            primitive.directory(HERE)
            ATTEMPT.mkdir(mode=0o700)
            primitive.flush_directory(HERE)
            attempted = True
            write(
                "INTENT.json",
                {
                    "started_at_utc": now(),
                    "source": source,
                    "bindings_sha256": BINDINGS_SHA,
                    "actual_bindings_sha256": FUTURE_SHA,
                    "root": str(ROOT),
                    "head": HEAD,
                    "branch": BRANCH,
                    "existing_runtime_files": 716,
                    "retained_package_members": 196,
                    "copies": expected_additions,
                    "scientific_native_calls": 0,
                    "grants": 0,
                },
            )
            for row in expected_additions:
                rel = row["path"]
                record = data["target_files"][rel]
                raw = read(DATA / rel, row["sha256"], record["bytes"])[0]
                primitive.ensure_parents(ROOT, Path(rel).parent)
                p = primitive.confined(ROOT, rel, missing=True)
                primitive.exclusive_bytes(p, raw, 0o400)
                extras[rel] = read(p, row["sha256"], record["bytes"])[1]
                copies += 1
            require(metadata() == (b, g, f, intent, data), "Metadata changed after transport")
            overlay.inputs()
            donor.runtime_guard(g)
            donor.data_inventory(data)
            after = target_state(overlay, intent, g, extras)
            require(after["files"] == 948 and copies == 232, "Closed final target count differs")
        write(
            "COMPLETION.json",
            {
                "finished_at_utc": now(),
                "status": "EXACT_FROZEN_PACKAGE_TRANSPORTED_NOT_ACCESS_GRANT_OR_NATIVE_ADMISSION",
                "root": str(ROOT),
                "head": HEAD,
                "branch": BRANCH,
                "manifest": f["final_manifest"],
                "local_manifest_path": str(ROOT / FINAL_MANIFEST_REL),
                "manifest_members": 427,
                "existing_package_members_reused": 196,
                "exclusive_copies": copies,
                "target_physical_files": 948,
                "new_files": extras,
                "target_runtime_index_canonical_source_and_IR": "MATCH",
                "metadata_lease_context_exited": True,
                "imports_of_project_runtime": 0,
                "author_calls": 0,
                "scientific_validate_calls": 0,
                "SAVE_calls": 0,
                "read_grants": 0,
                "new_sessions": 0,
                "canary_runtime_observation": None,
            },
        )
        print(
            json.dumps(
                {
                    "completion": str(ATTEMPT / "COMPLETION.json"),
                    "exclusive_copies": copies,
                    "target_files": 948,
                    "native_calls": 0,
                },
                sort_keys=True,
            )
        )
    except BaseException as error:
        if attempted:
            write(
                "FAILURE.json",
                {
                    "observed_at_utc": now(),
                    "error_type": type(error).__name__,
                    "error": str(error)[:4096],
                    "completed_copies": copies,
                    "new_files": extras,
                    "partial_outputs_preserved": True,
                    "retry_overwrite_cleanup": False,
                },
            )
        raise


if __name__ == "__main__":
    main()
