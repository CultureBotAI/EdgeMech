"""Disabled exact12 reviewed Edge worktree application;2026-12-02 issues220/228/267.
Short configured473 lease, worktree-only patch, no staging/testing/runtime/native operation.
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
    "apply_canary_twelve_bound_02",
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
        "SOURCE_REVIEW": "json",
        "FILES": "json",
        "CREATION_SHA": "digest",
        "PATCH_SHA": "digest",
        "MANIFEST_SHA": "digest",
        "PRIMITIVE_SHA": "digest",
        "CREATOR_SHA": "digest",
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
FILES = _bound["FILES"]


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


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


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


def inputs():
    require(CREATION_SHA is not None, "Actual worktree creation receipt remains unbound")
    creation = json.loads(read(CREATION, CREATION_SHA)[0])
    expected = {
        "status": "created",
        "owner": str(OWNER),
        "owner_head": OWNER_HEAD,
        "base": HEAD,
        "branch": BRANCH,
        "destination": str(ROOT),
        "helper_sha256": CREATOR_SHA,
        "canonical_head": CANONICAL_HEAD,
        "worker_input": False,
        "canonical_save": False,
    }
    require(
        all(creation.get(k) == v for k, v in expected.items()),
        "Exact actual creation receipt differs",
    )
    manifest = json.loads(read(MANIFEST, MANIFEST_SHA)[0])
    require(
        manifest["base_commit"] == HEAD
        and manifest["base_tree"] == TREE
        and manifest["selected_path_count"] == 12
        and manifest["modified"] == 6
        and manifest["added"] == 6,
        "Selected manifest scope differs",
    )
    require(
        {row["repository_path"]: row for row in manifest["files"]} == FILES,
        "Selected file map differs",
    )
    read(PATCH, PATCH_SHA, 141599)
    read(PRIMITIVE, PRIMITIVE_SHA)
    for relative, digest in CLAW_MODULE_PINS.items():
        read(CLAW / relative, digest)
    for name, row in FILES.items():
        read(
            Path(row["selected_copy"]["path"]),
            row["selected_copy"]["sha256"],
            row["selected_copy"]["bytes"],
        )
        if row["base_beforeimage"]:
            pin = row["base_beforeimage"]
            read(Path(pin["path"]), pin["sha256"], pin["bytes"])
    return {
        "creation": read(CREATION, CREATION_SHA)[1],
        "manifest": read(MANIFEST, MANIFEST_SHA)[1],
        "patch": read(PATCH, PATCH_SHA, 141599)[1],
    }


def before_state():
    owner_identity()
    require(
        git("status", "--porcelain=v1", "-z", "--untracked-files=all") == b"",
        "Initial tracked/index/untracked state is not clean",
    )
    require(git("diff", "--cached", "--name-only", "-z") == b"", "Index differs from HEAD")
    baseline = {}
    for row in git("ls-tree", "-r", "-z", HEAD).split(b"\0"):
        if not row:
            continue
        meta, name = row.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        require(kind == "blob" and mode in {"100644", "100755"}, "Unsupported base member")
        baseline[name.decode()] = {"git_mode": mode, "git_blob": oid}
    current = index()
    require(current == baseline and len(current) == 710, "Exact base710 index required")
    working = {}
    for name, pin in current.items():
        raw, record = read(ROOT / name)
        require(
            blob(raw) == pin["git_blob"]
            and bool(record["mode"] & 0o111) == (pin["git_mode"] == "100755"),
            "Base working bytes/mode differ",
        )
        working[name] = record
    canon = canonical()
    require(
        len(canon) == 14
        and set(canon) == {name for name in baseline if name.startswith("reviews/structured/")},
        "Exact original canonical14 membership required",
    )
    modified = {name for name, row in FILES.items() if row["operation"] == "modify"}
    added = {name for name, row in FILES.items() if row["operation"] == "add"}
    require(
        len(modified) == len(added) == 6 and not modified & added,
        "Exact six/six partition required",
    )
    for name in modified:
        row = FILES[name]
        pin = row["base_beforeimage"]
        require(
            current[name] == {"git_mode": row["base_git_mode"], "git_blob": row["base_git_blob"]},
            "Selected baseline index differs",
        )
        read(ROOT / name, pin["sha256"], pin["bytes"])
    for name in added:
        path = ROOT / name
        require(
            name not in current and not os.path.lexists(path),
            "New destination exists, including ignored entries",
        )
        require(not any(p.is_symlink() for p in path.parents), "Indirect new destination ancestor")
    return {"index": current, "files": working, "canonical": canon}


def after_state(before):
    owner_identity()
    require(index() == before["index"], "Index changed during worktree-only application")
    require(git("diff", "--cached", "--name-only", "-z") == b"", "Index unexpectedly staged")
    require(
        canonical() == before["canonical"],
        "Original canonical files including ignored entries changed",
    )
    observed = {}
    for name, old in before["files"].items():
        if name not in FILES:
            require(read(ROOT / name)[1] == old, "Unrelated original file bytes/mode changed")
    modified = {name for name, row in FILES.items() if row["operation"] == "modify"}
    added = {name for name, row in FILES.items() if row["operation"] == "add"}
    require(
        set(git("diff", "--name-only", "-z").split(b"\0")) - {b""}
        == {name.encode() for name in modified},
        "Unexpected modified tracked path",
    )
    expected = {b" M " + name.encode() for name in modified} | {
        b"?? " + name.encode() for name in added
    }
    require(
        set(git("status", "--porcelain=v1", "-z", "--untracked-files=all").split(b"\0")) - {b""}
        == expected,
        "Unexpected final tracked/index/untracked status",
    )
    for name, row in FILES.items():
        pin = row["selected_copy"]
        raw, record = read(ROOT / name, pin["sha256"], pin["bytes"])
        require(
            record["mode"] == 0o644
            and row["target_git_mode"] == "100644"
            and blob(raw) == row["target_git_blob"],
            "Exact selected result mode/blob differs",
        )
        observed[name] = {
            **record,
            "git_blob": blob(raw),
            "git_mode": row["target_git_mode"],
            "operation": row["operation"],
        }
    return observed


def physical_state(expected):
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
            require(actual["mode"] == r["mode"], "Physical target mode changed")
            seen.add(rel)
    require(seen == set(expected), "Target physical closure differs")
    return len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    args = parser.parse_args()
    require(READY, "Disabled exact twelve-file application; Root selection required")
    require(
        sys.dont_write_bytecode
        and Path.cwd() == ROOT
        and Path(sys.executable).absolute() == PYTHON,
        "Exact root/interpreter/-B required",
    )
    require(
        os.environ.get("PYTHONPATH") == str(CLAW) + ":" + str(CLAW / "src"),
        "Exact retained CLAW module path required",
    )
    source = read(Path(__file__).absolute(), args.source_sha256)[1]
    require(
        type(SOURCE_REVIEW["path"]) is str and type(SOURCE_REVIEW["sha256"]) is str,
        "Source review remains unbound",
    )
    read(Path(SOURCE_REVIEW["path"]), SOURCE_REVIEW["sha256"])
    selected = inputs()
    require(not os.path.lexists(ATTEMPT), "Existing or partial attempt refused; no retry")
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "exact_native_union_apply_primitive473", PRIMITIVE
    )
    primitive = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(primitive)
    before = before_state()
    physical_state(before["files"])
    attempt_created = False
    apply_invoked = False
    apply_returned_zero = False
    try:
        with primitive.metadata_lease(CLAW), primitive.bounded(120):
            require(
                inputs() == selected and before_state() == before,
                "Exact state changed before lease",
            )
            physical_state(before["files"])
            require(not os.path.lexists(ATTEMPT), "Attempt appeared before lease")
            ATTEMPT.mkdir(mode=0o700)
            attempt_created = True
            write(
                "INTENT.json",
                {
                    "started_at_utc": now(),
                    "source": source,
                    "inputs": selected,
                    "root": str(ROOT),
                    "owner": str(OWNER),
                    "head": HEAD,
                    "tree": TREE,
                    "branch": BRANCH,
                    "patch_sha256": PATCH_SHA,
                    "before": before,
                    "selected_paths": FILES,
                    "operation": "worktree-only exact12 patch; no index write",
                    "lease_seconds": 120,
                    "retry_cleanup_stage_commit_push_authorized": False,
                },
            )
            check = subprocess.run(
                [
                    "/usr/bin/git",
                    "--no-optional-locks",
                    "-C",
                    str(ROOT),
                    "apply",
                    "--check",
                    "--whitespace=warn",
                    str(PATCH),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
                timeout=30,
            )
            write("git-apply-check.stdout", check.stdout)
            write("git-apply-check.stderr", check.stderr)
            write(
                "GIT-APPLY-CHECK-TERMINAL.json",
                {
                    "finished_at_utc": now(),
                    "exit_code": check.returncode,
                    "stdout": {"sha256": sha(check.stdout), "bytes": len(check.stdout)},
                    "stderr": {"sha256": sha(check.stderr), "bytes": len(check.stderr)},
                },
            )
            require(check.returncode == 0, "Exact patch applicability refused; retained attempt")
            require(
                inputs() == selected and before_state() == before,
                "State changed before sole application",
            )
            physical_state(before["files"])
            apply_invoked = True
            result = subprocess.run(
                [
                    "/usr/bin/git",
                    "--no-optional-locks",
                    "-C",
                    str(ROOT),
                    "apply",
                    "--whitespace=warn",
                    str(PATCH),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
                timeout=30,
                umask=0o022,
            )
            write("git-apply.stdout", result.stdout)
            write("git-apply.stderr", result.stderr)
            write(
                "GIT-APPLY-TERMINAL.json",
                {
                    "finished_at_utc": now(),
                    "exit_code": result.returncode,
                    "stdout": {"sha256": sha(result.stdout), "bytes": len(result.stdout)},
                    "stderr": {"sha256": sha(result.stderr), "bytes": len(result.stderr)},
                },
            )
            require(
                result.returncode == 0, "Exact patch application failed; preserve partial state"
            )
            apply_returned_zero = True
            observed = after_state(before)
            physical_state(
                {
                    **before["files"],
                    **{
                        p: {k: r[k] for k in ("sha256", "bytes", "mode")}
                        for p, r in observed.items()
                    },
                }
            )
            require(inputs() == selected, "Selected source/receipt inputs changed")
        write(
            "COMPLETION.json",
            {
                "finished_at_utc": now(),
                "status": "EXACT_TWELVE_REVIEWED_EDGE_FILES_APPLIED_NOT_STAGED",
                "files": observed,
                "head": HEAD,
                "tree": TREE,
                "branch": BRANCH,
                "patch_sha256": PATCH_SHA,
                "base_files": 710,
                "original_canonical_files": 14,
                "added_paths": 6,
                "modified_paths": 6,
                "other_base_index_head_canonical": "MATCH",
                "metadata_lease_context_exited": True,
                "stage_commit_push": False,
                "tests": 0,
                "builds": 0,
                "runtime_installs": 0,
                "native_calls": 0,
                "qualification_issued": False,
            },
        )
        print(
            json.dumps(
                {
                    "status": "EXACT_TWELVE_FILES_APPLIED_NOT_STAGED",
                    "completion": str(ATTEMPT / "COMPLETION.json"),
                },
                sort_keys=True,
            )
        )
    except BaseException as error:
        if attempt_created:
            write(
                "FAILURE.json",
                {
                    "observed_at_utc": now(),
                    "error_type": type(error).__name__,
                    "apply_invoked": apply_invoked,
                    "apply_returned_zero": apply_returned_zero,
                    "partial_state_preserved": True,
                    "retry_cleanup_stage_commit_push_authorized": False,
                },
            )
        raise


if __name__ == "__main__":
    main()
