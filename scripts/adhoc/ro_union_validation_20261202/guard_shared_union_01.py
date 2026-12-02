"""2026-12-02 issues220/228/267: exact shared union source/baseline guards.
Eight readonly primitives retained from category212. Actual source commit is
pinned; only maintained baseline69-to71 working update is admitted. No mutation.
"""

import ast
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
import os
import re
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
    "guard_shared_union_01",
    {"ROOT": "path", "OWNER": "path", "V": "path", "BUILD": "path", "COMMIT_COMPLETION": "path"},
)

B = None
ROOT = Path(_bound["ROOT"])
OWNER = Path(_bound["OWNER"])
BASE = "d1d3ac010da3998a3914b97aa6bbdfccab496674"
SOURCE_HEAD = "6c3bbf7cdc9a34c880d5aa9189bf95af0501a062"
BRANCH = "campaign/ro-union-qualification-20261202"
BASELINE = "src/kg_microbe_skills/template_baseline.json"
BASELINE_BEFORE = "b29a606c8d4f253ced2b3d049af552813ae6188a49c9c0087ca04013b3dc6584"
TEMPLATE = "src/kg_microbe_skills/template.py"
TEMPLATE_SHA = "f7b13500cc71c863deced58473db2a9f54440fa0a76be898060586413fb4ecf5"
V = Path(_bound["V"])
BUILD = Path(_bound["BUILD"])
COMMIT_COMPLETION = Path(_bound["COMMIT_COMPLETION"])
COMMIT_COMPLETION_SHA = "7a5396aaec1f947f786496add8356d2339997afc57cc063e4164c2491c667434"
FILES = {
    "src/kg_microbe_governance/artifacts/scripts/authority_role_union_witness_qualification.py": "b39b646503b3b54274e659231a9b0344b64fd86196ce0d3d07d4757e9670b6dc",
    "src/kg_microbe_governance/artifacts/schema/authority_role_union_witness_qualification.yaml": "edcb3bbd616ef9e8d8af4a730c3e940b39c41312c164b9e2bcf18ea33dfdfca5",
    "tests/test_authority_role_union_packaging.py": "10133e3e10b1e5ee6938a40758dfe5fec70dd9bf2306fc5c50128cde196d7ff8",
}


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def raw(path):
    for parent in (path, *path.parents):
        need(not parent.is_symlink(), "Symlink refused: " + str(parent))
    need(stat.S_ISREG(path.lstat().st_mode), "Expected regular file: " + str(path))
    return path.read_bytes()


def pin(path, expected=None):
    value = raw(path)
    result = {"path": str(path), "sha256": sha(value), "bytes": len(value)}
    if expected is not None:
        need(result["sha256"] == expected, "Exact source/evidence drift: " + str(path))
    return result


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], timeout=30)


def tree(ref):
    result = {}
    for row in git("ls-tree", "-rz", ref).split(b"\0"):
        if not row:
            continue
        metadata, name = row.split(b"\t", 1)
        mode, kind, oid = metadata.decode().split()
        need(kind == "blob" and mode in {"100644", "100755", "120000"}, "Unexpected tracked type")
        result[name.decode()] = (mode, oid)
    return result


def index():
    result = {}
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        metadata, name = row.split(b"\t", 1)
        mode, oid, stage = metadata.decode().split()
        need(stage == "0", "Unmerged index")
        result[name.decode()] = (mode, oid)
    return result


def working(name, mode):
    path = ROOT / name
    if mode == "120000":
        need(path.is_symlink(), "Expected tracked symlink")
        value = os.readlink(path).encode()
    else:
        value = raw(path)
        need(
            bool(path.stat().st_mode & 0o111) == (mode == "100755"),
            "Tracked executable mode changed",
        )
    return hashlib.sha1(b"blob " + str(len(value)).encode() + b"\0" + value).hexdigest()


def checked(state, source_head=None, baseline_sha=None):
    need(
        state in {"source-committed", "baseline-ready"},
        "Exact source or refreshed baseline state only",
    )
    for name in (
        "GIT_INDEX_FILE",
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    ):
        need(name not in os.environ, "Unexpected Git location override")
    need(ROOT.resolve() == ROOT and ROOT.is_dir(), "Owned root differs")
    need(
        git("remote", "get-url", "origin").decode().strip()
        == "https://github.com/CultureBotAI/culturebotai-claw.git",
        "Origin differs",
    )
    need(git("branch", "--show-current").decode().strip() == BRANCH, "Branch differs")
    need(
        git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
        == str(OWNER / ".git"),
        "Source owner differs",
    )
    need(
        all(x.startswith("H ") for x in git("ls-files", "-v").decode().splitlines()),
        "Hidden index flags",
    )
    pin(COMMIT_COMPLETION, COMMIT_COMPLETION_SHA)
    completion = json.loads(raw(COMMIT_COMPLETION))
    need(
        completion["post"]["head"] == SOURCE_HEAD
        and completion["post"]["state"] == "committed"
        and completion["files"] == FILES
        and completion["pushes"] == 0,
        "Actual source commit receipt differs",
    )
    need(
        source_head == SOURCE_HEAD and git("rev-parse", "HEAD").decode().strip() == SOURCE_HEAD,
        "Actual selected source HEAD differs",
    )
    need(
        git("show", "-s", "--format=%P", SOURCE_HEAD).decode().strip() == BASE,
        "Source sole parent differs",
    )
    need(
        set(git("diff", "--name-only", BASE, SOURCE_HEAD).decode().splitlines()) == set(FILES),
        "Source commit is not exact three additions",
    )
    base_tree = tree(BASE)
    current = tree(SOURCE_HEAD)
    need(
        len(base_tree) == 2051
        and len(current) == 2054
        and set(current) == set(base_tree) | set(FILES),
        "Exact source membership differs",
    )
    need(
        all(current[name] == entry for name, entry in base_tree.items()),
        "Original base commit tuples changed",
    )
    need(
        index() == current and not git("diff", "--cached", "--name-only"),
        "Unexpected index differences",
    )
    need(not git("ls-files", "--others", "--exclude-standard"), "Unexpected public untracked files")
    need(
        set(git("diff", "--name-only").decode().splitlines())
        == ({BASELINE} if state == "baseline-ready" else set()),
        "Only actual maintained baseline update permitted",
    )
    for name, (mode, oid) in current.items():
        if state == "baseline-ready" and name == BASELINE:
            continue
        need(working(name, mode) == oid, "Current working source differs: " + name)
    for name, h in FILES.items():
        pin(ROOT / name, h)
    oldraw = git("show", BASE + ":" + BASELINE)
    need(sha(oldraw) == BASELINE_BEFORE, "Original baseline69 changed")
    old = json.loads(oldraw)
    need(
        len(old["sources"]) == 69
        and old["source_ref"] == "9f9257ad32099933b9c7292ea3df74aff2025ede",
        "Original baseline69 lineage differs",
    )
    pin(ROOT / TEMPLATE, TEMPLATE_SHA)
    declarations = [
        n
        for n in ast.parse(raw(ROOT / TEMPLATE)).body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "AUTHORITY_GROUPS" for t in n.targets)
    ]
    need(len(declarations) == 1, "Maintained authority declaration differs")
    inventory = {}
    for package, patterns in ast.literal_eval(declarations[0].value).items():
        for pattern in patterns:
            for path in sorted((ROOT / "src" / package).glob(pattern)):
                if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
                    continue
                if path.is_file():
                    inventory[path.relative_to(ROOT).as_posix()] = pin(path)["sha256"]
    resources = {name: h for name, h in FILES.items() if name.startswith("src/")}
    need(
        len(resources) == 2 and inventory == {**old["sources"], **resources},
        "Actual authority inventory differs from exact69 plus new2",
    )
    for name, h in inventory.items():
        need(
            sha(git("show", SOURCE_HEAD + ":" + name)) == h,
            "Current source commit cannot authenticate authority",
        )
    if state == "baseline-ready":
        need(
            type(baseline_sha) is str and re.fullmatch("[0-9a-f]{64}", baseline_sha),
            "Actual baseline digest required",
        )
        pin(ROOT / BASELINE, baseline_sha)
        document = json.loads(raw(ROOT / BASELINE))
        need(
            document == {**old, "source_ref": SOURCE_HEAD, "sources": inventory},
            "Maintained baseline71 successor differs",
        )
    else:
        need(baseline_sha is None, "Pre-refresh baseline hash must be unset")
        pin(ROOT / BASELINE, BASELINE_BEFORE)
    return {
        "state": state,
        "head": SOURCE_HEAD,
        "original_base": BASE,
        "candidate_files": FILES,
        "source_file_count": 2054,
        "base_tracked_unchanged": 2051,
        "baseline_sha256": pin(ROOT / BASELINE)["sha256"],
        "baseline_sources": 71 if state == "baseline-ready" else 69,
        "actual_authority_sources": 71,
        "baseline_source_ref": json.loads(raw(ROOT / BASELINE))["source_ref"],
        "native_admission": False,
        "scientific_approval": False,
    }


if __name__ == "__main__":
    raise SystemExit("Guard library only; no standalone execution selected")
