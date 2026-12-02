#!/usr/bin/env python3
"""2026-12-02 issues220/228/267: exact offline snapshot/build, no live-tree writes.
Reuses source-equality/exclusive snapshot/offline flags of retained native236
final_validation_01.py1a8462d8. No installed dependencies changed or downloaded.
"""

import argparse
import datetime
import hashlib
import hashlib as _bootstrap_hashlib
import importlib.util as _bootstrap_importlib
import json
import os
import signal
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath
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
    "build_snapshot_bound_02",
    {
        "READY": "bool",
        "ROOT": "path",
        "PATTERN": "path",
        "P": "path",
        "UV": "path",
        "OUT": "path",
        "GUARD": "path",
        "GUARD_SHA": "digest",
    },
)
HERE = Path(__file__).resolve().parent
ROOT = Path(_bound["ROOT"])
PATTERN = Path(_bound["PATTERN"])
P = Path(_bound["P"])
UV = Path(_bound["UV"])
HEAD = "3082a6694617f42d71adf8b4aab7c3be44588f50"
BRANCH = "campaign/science-ro-union-native-20261202"
SOURCE = "src/edgemech/authority_role_definition_candidate.py"
TEST = "tests/test_authority_role_union_context_candidate.py"
PINS = {
    SOURCE: "420c77f6e97d400f70afeebaabc718ee7f4b1b126a4741f51e66515952f80b5c",
    TEST: "3c108e3fa3862c09a26e8d74edfba4edcdefa204d293aa3578df9447465a3165",
}
OUT = Path(_bound["OUT"])
SNAPSHOT = OUT / "source"
READY = _bound["READY"]
GUARD = Path(_bound["GUARD"])
GUARD_SHA = _bound["GUARD_SHA"]
G = None
SELECTION_SHA = None


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    assert not any(x.is_symlink() for x in (p, *p.parents)), str(p)
    s = p.stat()
    assert stat.S_ISREG(s.st_mode) and s.st_size <= 64 * 1024 * 1024
    b = p.read_bytes()
    t = p.stat()
    assert (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) == (
        t.st_dev,
        t.st_ino,
        t.st_size,
        t.st_mtime_ns,
    )
    return b


def put(p, b, mode=0o600):
    if not isinstance(b, bytes):
        b = (json.dumps(b, sort_keys=True, indent=2) + "\n").encode()
    p.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(
        os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode), "wb"
    ) as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(p, mode)
    return {"path": str(p), "sha256": sha(b), "bytes": len(b)}


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", str(ROOT), *args], timeout=60
    )


def relative(n):
    p = PurePosixPath(n)
    assert n == str(p) and not p.is_absolute() and ".." not in p.parts
    return n


def checked():
    assert G is not None
    G["selection"](SELECTION_SHA)
    state = G["checked"]()
    files = {
        name: {
            "sha256": item["sha256"],
            "bytes": item["bytes"],
            "git_mode": "100755" if item["mode"] & 0o111 else "100644",
        }
        for name, item in state["files"].items()
    }
    assert len(files) == 716
    return files


def stop(child):
    if child.poll() is None:
        os.killpg(child.pid, signal.SIGTERM)
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=10)


def main():
    global G, SELECTION_SHA
    assert READY, "Disabled prospective combined offline build"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--selection-sha256", required=True)
    a = parser.parse_args()
    assert sha(read(Path(__file__).absolute())) == a.source_sha256
    assert sha(read(GUARD)) == GUARD_SHA
    G = {"__name__": "combined_build_guard", "__file__": str(GUARD)}
    exec(compile(read(GUARD), str(GUARD), "exec"), G)
    SELECTION_SHA = a.selection_sha256
    selected, _ = G["selection"](SELECTION_SHA)
    assert selected["helpers"]["build"]["sha256"] == a.source_sha256 and selected["helpers"][
        "build"
    ]["path"] == str(Path(__file__).absolute())
    assert sha(read(UV)) == "667f5a889869ae467868a6cd2394140fa2727b1d5e08afeb5661799d0341c794"
    assert Path(sys.executable).absolute() == P and sys.dont_write_bytecode
    assert sha(read(PATTERN)) == "1a8462d81fa612db35d41c48af454090bc18544f99c443953d3b4d7af66bef11"
    files = checked()
    OUT.mkdir(mode=0o700)
    SNAPSHOT.mkdir(mode=0o700)
    put(
        OUT / "INTENT.json",
        {
            "started_at_utc": now(),
            "source_sha256": sha(read(Path(__file__).absolute())),
            "pattern": {"path": str(PATTERN), "sha256": sha(read(PATTERN))},
            "head": HEAD,
            "source_count": len(files),
            "live_tree_mutation": False,
            "offline": True,
        },
    )
    for name, item in files.items():
        raw = read(ROOT / name)
        assert sha(raw) == item["sha256"]
        put(SNAPSHOT / name, raw, 0o755 if item["git_mode"] == "100755" else 0o644)
    manifest = put(
        OUT / "SNAPSHOT.json",
        {
            "created_at_utc": now(),
            "root": str(ROOT),
            "snapshot": str(SNAPSHOT),
            "files": files,
            "source_count": len(files),
        },
    )
    assert {str(p.relative_to(SNAPSHOT)) for p in SNAPSHOT.rglob("*") if p.is_file()} == set(files)
    assert checked() == files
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
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        UV_OFFLINE="1",
        UV_PYTHON_DOWNLOADS="never",
    )
    for key, name in {
        "TMPDIR": "tmp",
        "XDG_CACHE_HOME": "cache",
        "UV_CACHE_DIR": "uv-cache",
    }.items():
        (OUT / name).mkdir(mode=0o700)
        env[key] = str(OUT / name)
    command = [
        str(UV),
        "build",
        "--offline",
        "--no-build-isolation",
        "--no-python-downloads",
        "--python",
        str(P),
        "--out-dir",
        str(OUT / "dist"),
        str(SNAPSHOT),
    ]
    started = now()
    put(
        OUT / "COMMAND.json",
        {
            "argv": command,
            "cwd": str(SNAPSHOT),
            "started_at_utc": started,
            "offline": True,
            "snapshot": manifest,
        },
    )
    with open(OUT / "stdout", "xb") as out, open(OUT / "stderr", "xb") as err:
        child = subprocess.Popen(
            command,
            cwd=SNAPSHOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        try:
            try:
                code = child.wait(timeout=300)
            except subprocess.TimeoutExpired:
                stop(child)
                code = 124
        finally:
            stop(child)
    terminal = put(
        OUT / "TERMINAL.json",
        {
            "started_at_utc": started,
            "finished_at_utc": now(),
            "reported_exit": code,
            "actual_child_exit": child.returncode,
            "stdout": {
                "sha256": sha(read(OUT / "stdout")),
                "bytes": (OUT / "stdout").stat().st_size,
            },
            "stderr": {
                "sha256": sha(read(OUT / "stderr")),
                "bytes": (OUT / "stderr").stat().st_size,
            },
        },
    )
    assert checked() == files
    for name, item in files.items():
        assert sha(read(SNAPSHOT / name)) == item["sha256"]
    if code:
        put(
            OUT / "FAILURE.json",
            {
                "status": "BUILD_FAILED_PRESERVED_NO_RETRY",
                "terminal": terminal,
                "source_equality": "MATCH",
            },
        )
        return code
    wheels = list((OUT / "dist").glob("*.whl"))
    sdists = list((OUT / "dist").glob("*.tar.gz"))
    assert len(wheels) == len(sdists) == 1
    wheel = wheels[0]
    sdist = sdists[0]
    wheel_matches = {}
    sdist_matches = {}
    generated = []
    with zipfile.ZipFile(wheel) as z:
        assert len(z.namelist()) == len(set(z.namelist()))
        for info in z.infolist():
            name = relative(info.filename)
            assert not info.is_dir()
            assert stat.S_IFMT(info.external_attr >> 16) in {0, stat.S_IFREG}
            source = "src/" + name
            if source in files:
                raw = z.read(info)
                assert sha(raw) == files[source]["sha256"]
                wheel_matches[source] = sha(raw)
            else:
                assert ".dist-info/" in name
    assert set(
        [
            "src/edgemech/authority_role_definition_candidate.py",
            "src/edgemech/authority_role_union_definition_candidate.py",
            "src/edgemech/authority_role_union_witness_composition.py",
            "src/edgemech/occurrence_review_v3.py",
            "src/edgemech/occurrence_review_v4.py",
            "src/edgemech/occurrence_profile.py",
        ]
    ) <= set(wheel_matches)
    with tarfile.open(sdist, "r:gz") as tar:
        seen = set()
        for member in tar:
            name = relative(member.name)
            assert name not in seen
            seen.add(name)
            assert member.isdir() or member.isfile()
            if member.isdir():
                continue
            root, slash, rel = name.partition("/")
            assert slash and root == "edgemech-0.1.0"
            raw = tar.extractfile(member).read()
            if rel in files:
                assert sha(raw) == files[rel]["sha256"]
                sdist_matches[rel] = sha(raw)
            else:
                assert rel in {"PKG-INFO", "setup.cfg"} or rel.startswith("src/edgemech.egg-info/")
                generated.append({"path": rel, "sha256": sha(raw), "bytes": len(raw)})
    assert set(
        [
            "src/edgemech/authority_role_definition_candidate.py",
            "src/edgemech/authority_role_union_definition_candidate.py",
            "src/edgemech/authority_role_union_witness_composition.py",
            "src/edgemech/occurrence_review_v3.py",
            "src/edgemech/occurrence_review_v4.py",
            "src/edgemech/occurrence_profile.py",
            "tests/test_authority_role_union_context_candidate.py",
            "tests/test_authority_role_union_contract_candidate.py",
            "tests/test_occurrence_role_union_profile_candidate.py",
            "tests/test_occurrence_role_union_profile_compatibility.py",
        ]
    ) <= set(sdist_matches)
    assert checked() == files
    post = {
        "status": "OFFLINE_SOURCE_EQUAL_BUILD_PASS_NOT_INSTALLED_OR_NATIVE_ADMITTED",
        "finished_at_utc": now(),
        "snapshot": manifest,
        "terminal": terminal,
        "source_files": len(files),
        "source_before_after": "MATCH",
        "snapshot_original_files": "MATCH",
        "canonical_files": sum(n.startswith("reviews/structured/") for n in files),
        "wheel": {
            "sha256": sha(read(wheel)),
            "bytes": wheel.stat().st_size,
            "source_members": wheel_matches,
        },
        "sdist": {
            "sha256": sha(read(sdist)),
            "bytes": sdist.stat().st_size,
            "source_members": sdist_matches,
            "generated_metadata": generated,
        },
        "new_dependencies_downloaded": False,
        "native_calls": 0,
        "installation_performed": False,
    }
    result = put(OUT / "READBACK.json", post)
    print(
        json.dumps(
            {
                "result": result,
                "wheel_source_count": len(wheel_matches),
                "sdist_source_count": len(sdist_matches),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
