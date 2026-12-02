import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
import os
import stat
import subprocess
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
    "combined_applied_source_guard",
    {
        "READY": "bool",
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
        "CREATION_SHA": "digest",
        "PATCH_SHA": "digest",
        "MANIFEST_SHA": "digest",
        "FILES": "json",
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
CREATION_SHA = _bound["CREATION_SHA"]
HEAD = "3082a6694617f42d71adf8b4aab7c3be44588f50"
TREE = "f56439b1a0b9c26d3a459e0397d77ecc90746f20"
OWNER_HEAD = "7510827b2f21df1603e1f6697456ffb0d4f45a09"
CANONICAL_HEAD = "f841b1dff874e78d1a14075413be6a92c90f1378"
BRANCH = "campaign/science-ro-union-native-20261202"
ORIGIN = "https://github.com/CultureBotAI/EdgeMech.git"
PATCH_SHA = _bound["PATCH_SHA"]
MANIFEST_SHA = _bound["MANIFEST_SHA"]
PRIMITIVE_SHA = "473779993ab114e1279699fccaa9102c7fb1c203826f110b5de0cc37bff5ffa0"
CREATOR_SHA = "7daba1dd3bb5b71a3df3427c4eedbab9b623ceb07231806d5d93b8f590c6f9f3"
CLAW_MODULE_PINS = {
    "plugins/repository_settings.py": "bc305a8b2d1f8f57d2d6ba15bde9b28c679caadff24974512b7a698671586359",
    "plugins/lock_manager.py": "6cf8b187f727d85b500478e9486c7fbc43b42a17b3b08527d9f59d33f85c9059",
}
FILES = _bound["FILES"]


def require(value, message):
    if not value:
        raise ValueError(message)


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
