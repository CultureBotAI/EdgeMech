"""Read-only exact applied12 plus installed345 guard;2026-12-02 issues220/228/267.
Reuse the actual application's reviewed inputs/after_state functions unchanged.
No publication, lease, import of project packages, test, fixture or cleanup call.
"""

import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
import os
import stat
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
    "guard_canary_runtime_bound_02",
    {
        "ROOT": "path",
        "P": "path",
        "INSTALLED": "path",
        "V": "path",
        "AR": "path",
        "IR": "path",
        "FUTURE": "path",
        "CONTRACT": "path",
        "FIXED": "json",
        "FUTURE_SHA": "digest",
        "FINAL_MANIFEST_SHA": "digest",
        "CONTRACT_SHA": "digest",
        "APPLY_GUARD": "path",
    },
)
ROOT = Path(_bound["ROOT"])
P = Path(_bound["P"])
INSTALLED = Path(_bound["INSTALLED"])
V = Path(_bound["V"])
AR = Path(_bound["AR"])
IR = Path(_bound["IR"])
FIXED = _bound["FIXED"]
FUTURE = Path(_bound["FUTURE"])
FUTURE_SHA = _bound["FUTURE_SHA"]
FINAL_MANIFEST_REL = ".temp/science-v4-ro2200-union-source-20261202/package/initial-manifest.json"
FINAL_MANIFEST_SHA = _bound["FINAL_MANIFEST_SHA"]
CONTRACT = Path(_bound["CONTRACT"])
CONTRACT_SHA = _bound["CONTRACT_SHA"]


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


def save(path, value):
    raw = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    require(
        not any(p.is_symlink() for p in (path.parent, *path.parent.parents)),
        "Indirect output parent",
    )
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fchmod(f.fileno(), 0o400)
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return pin(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def load_apply():
    path = Path(_bound["APPLY_GUARD"])
    raw = read(path, FIXED[str(path)]["sha256"])
    data = {"__name__": "retained_applied_twelve_guard_only", "__file__": str(path)}
    exec(compile(raw, str(path), "exec"), data)
    require(data["ROOT"] == ROOT and data["PYTHON"] == P, "Fixed guard identity differs")
    return data


def checked():
    require(
        sys.dont_write_bytecode and Path(sys.executable).absolute() == P,
        "Exact retained P -B required",
    )
    interpreter = pin(
        P.resolve(), "b6019173e99ba481ce8a2852ffbf19cdaa9b7352d7e40c92bbd408d47da11b2b"
    )
    require(sys.version_info[:3] == (3, 13, 2), "Wrong actual interpreter")
    records = {k: pin(Path(k), v["sha256"]) for k, v in FIXED.items()}
    future = json.loads(read(FUTURE, FUTURE_SHA))
    for label in ("overlay_intent", "overlay_completion", "package_completion", "source_review"):
        value = future[label]
        require(
            type(value["path"]) is str and type(value["sha256"]) is str,
            "Actual " + label + " remains unbound",
        )
        records[value["path"]] = pin(Path(value["path"]), value["sha256"])
    g = load_apply()
    inputs = g["inputs"]()
    intent = json.loads(
        read(Path(future["overlay_intent"]["path"]), future["overlay_intent"]["sha256"])
    )
    before = intent["before"]
    done = json.loads(
        read(Path(future["overlay_completion"]["path"]), future["overlay_completion"]["sha256"])
    )
    require(
        intent["root"] == str(ROOT)
        and intent["head"] == g["HEAD"]
        and intent["branch"] == g["BRANCH"],
        "Actual canary overlay identity differs",
    )
    selected = g["after_state"](before)
    require(
        done["files"] == selected
        and done["other_base_index_head_canonical"] == "MATCH"
        and done["metadata_lease_context_exited"] is True,
        "Actual canary overlay correspondence differs",
    )
    files = {
        **before["files"],
        **{k: {x: v[x] for x in ("sha256", "bytes", "mode")} for k, v in selected.items()},
    }
    require(
        len(files) == 716 and len(before["canonical"]) == 14,
        "Expected 716 sources/14 canonical files",
    )
    package = json.loads(
        read(Path(future["package_completion"]["path"]), future["package_completion"]["sha256"])
    )
    require(
        package["root"] == str(ROOT)
        and package["head"] == g["HEAD"]
        and package["branch"] == g["BRANCH"]
        and package["manifest_members"] == 427
        and package["exclusive_copies"] == 232
        and package["target_physical_files"] == 948
        and package["target_runtime_index_canonical_source_and_IR"] == "MATCH"
        and package["metadata_lease_context_exited"] is True,
        "Actual closed package placement differs",
    )
    require(
        package["local_manifest_path"] == str(ROOT / FINAL_MANIFEST_REL)
        and package["manifest"]["sha256"] == FINAL_MANIFEST_SHA,
        "Transported final manifest differs",
    )
    manifest = json.loads(read(ROOT / FINAL_MANIFEST_REL, FINAL_MANIFEST_SHA))
    contract = json.loads(read(CONTRACT, CONTRACT_SHA))
    require(
        manifest["files"] == contract["manifest_members"]
        and manifest["cases"] == contract["cases"]
        and manifest["presentations"] == contract["presentations"],
        "Frozen 427-member contract changed",
    )
    new_members = {r["path"]: r for r in manifest["files"] if r["path"] not in files}
    require(
        len(new_members) == 231
        and set(package["new_files"]) == set(new_members) | {FINAL_MANIFEST_REL},
        "Actual exact232 transported paths differ",
    )
    for rel, row in package["new_files"].items():
        require(
            row["sha256"]
            == (FINAL_MANIFEST_SHA if rel == FINAL_MANIFEST_REL else new_members[rel]["sha256"])
            and row["mode"] == 0o400,
            "Transported tuple changed",
        )
    for row in manifest["files"]:
        require(
            (files.get(row["path"]) or package["new_files"].get(row["path"]))["sha256"]
            == row["sha256"],
            "Manifest/runtime overlap differs",
        )
    physical = {**files, **package["new_files"]}
    seen = set()
    require(len(physical) == 948, "Closed physical target count differs")
    for directory, dirs, leaves in os.walk(ROOT, followlinks=False):
        require(
            not Path(directory).is_symlink()
            and all(not (Path(directory) / d).is_symlink() for d in dirs),
            "Indirect canary directory",
        )
        for name in leaves:
            path = Path(directory) / name
            rel = str(path.relative_to(ROOT))
            if rel == ".git":
                continue
            require(rel in physical, "Unexpected canary file including ignored paths")
            actual = pin(path, physical[rel]["sha256"])
            require(
                actual["bytes"] == physical[rel]["bytes"]
                and stat.S_IMODE(path.stat().st_mode) == physical[rel]["mode"],
                "Exact target tuple differs",
            )
            seen.add(rel)
    require(seen == set(physical), "Missing target physical member")
    installation = json.loads(read(IR / "actual-install-01/COMPLETION.json"))
    inventory = json.loads(read(IR / "actual-install-01/INSTALLED-BYTES.json"))
    require(
        installation["child_exit"] == 0
        and installation["reported_exit"] == 0
        and installation["post_guard"] == "MATCH"
        and not installation["timed_out"]
        and not installation["errors"]
        and installation["remaining_owned_group"] == [],
        "Successful actual isolated install required",
    )
    require(
        inventory["file_count"] == 345
        and len(inventory["files"]) == 345
        and inventory["baseline_bindings"] == 71
        and inventory["baseline_sha256"]
        == "68f4e8845f8e8c3135426d10fc927398a02e00a3eb49f5d2960698132ff0a6f0",
        "Exact installed inventory differs",
    )
    require(
        INSTALLED.is_dir() and not any(p.is_symlink() for p in (INSTALLED, *INSTALLED.parents)),
        "Indirect installed root",
    )
    names = set()
    for directory, dirs, leaves in os.walk(INSTALLED, followlinks=False):
        require(
            not Path(directory).is_symlink()
            and all(not (Path(directory) / d).is_symlink() for d in dirs),
            "Indirect installed directory",
        )
        for name in leaves:
            names.add(str((Path(directory) / name).relative_to(INSTALLED)))
    require(
        names == set(inventory["files"]), "Installed membership differs, including ignored files"
    )
    installed = {}
    for name, expected in inventory["files"].items():
        path = Path(name)
        require(
            not path.is_absolute() and ".." not in path.parts and str(path) == name,
            "Unsafe installed member",
        )
        actual = pin(INSTALLED / name, expected["sha256"])
        require(actual == expected, "Installed tuple differs")
        installed[name] = {**actual, "mode": stat.S_IMODE((INSTALLED / name).lstat().st_mode)}
    for name, expected in inventory["required_resources"].items():
        require(installed[name]["sha256"] == expected, "Required resource differs")
    return {
        "root": str(ROOT),
        "head": g["HEAD"],
        "branch": g["BRANCH"],
        "files": files,
        "canonical": before["canonical"],
        "installed": installed,
        "required_resources": inventory["required_resources"],
        "input_records": records,
        "application_inputs": inputs,
        "python": interpreter,
        "package_manifest": {"path": str(ROOT / FINAL_MANIFEST_REL), "sha256": FINAL_MANIFEST_SHA},
        "package_member_count": 427,
        "target_physical_file_count": 948,
    }
