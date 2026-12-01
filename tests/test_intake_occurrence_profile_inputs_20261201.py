"""Synthetic transport boundaries with real Git/files and a controlled lease.

The maintained primitive implementation has its own tests. This adapter's tests
exercise its closed request, preservation and copy decisions without a live
CLAW lease, scientific source, native validator or SAVE.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from edgemech.census import _read_handle

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts/adhoc"
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location(
    "occurrence_input_transport_test", SCRIPTS / "intake_occurrence_profile_inputs_20261201.py")
transport = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(transport)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode()


def require(value, message):
    if not value:
        raise ValueError(message)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)


def put(path, raw, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_bytes(raw)
    path.chmod(mode)


def repo(root):
    root.mkdir(parents=True)
    git(root, "init", "-b", "campaign/transport-test")
    git(root, "remote", "add", "origin", "https://github.com/CultureBotAI/EdgeMech.git")
    put(root / ".gitignore", b".temp/\n", 0o644)
    put(root / "base.txt", b"retained base\n", 0o644)
    put(root / "reviews/structured/prior/review.yaml", b"prior YAML\n", 0o644)
    put(root / "reviews/structured/prior/review.md", b"prior Markdown\n", 0o644)
    git(root, "add", ".")
    git(root, "-c", "user.name=Transport Test", "-c", "user.email=transport@example.invalid",
        "commit", "-m", "synthetic base")


def inventory(root):
    result = {}
    for row in git(root, "ls-tree", "-rz", "HEAD").split(b"\0"):
        if row:
            meta, name = row.split(b"\t")
            mode, kind, blob = meta.decode().split()
            assert kind == "blob"
            path = root / name.decode()
            raw = path.read_bytes()
            result[name.decode()] = {"sha256": sha(raw), "bytes": len(raw),
                                     "mode": stat.S_IMODE(path.stat().st_mode),
                                     "git_mode": mode, "git_blob": blob}
    return result


@pytest.fixture
def case(tmp_path):
    owner = tmp_path / "owner"
    repo(owner)
    private = owner / ".temp"
    private.mkdir(mode=0o700)
    target, source, controls = private / "target", private / "donor", private / "records"
    repo(target)
    source.mkdir(mode=0o700)
    controls.mkdir(mode=0o700)
    scientific = {}
    for name, raw in ((".temp/inputs/one.json", b'{"retained":1}\n'),
                      (".temp/inputs/two.raw", b"unchanged raw context\n")):
        put(source / name, raw)
        scientific[name] = {"sha256": sha(raw), "bytes": len(raw), "mode": 0o600}
    head = git(target, "rev-parse", "HEAD").decode().strip()
    review = {"source": {"git_revision": head, "state": "working_tree",
                          "inputs": [{"path": name, "sha256": item["sha256"]}
                                     for name, item in scientific.items()]},
              "unchanged_judgment": "partial-needs-curation"}
    anchors = {"source_inputs": {name: item["sha256"] for name, item in scientific.items()},
               "review_sha256": sha(canonical(review))}
    control_rows = {}
    for label, value in (("review", review), ("anchors", anchors),
                         ("registration", {"unissued_transport_fixture": True})):
        raw = encoded(value)
        put(controls / (label + ".json"), raw)
        control_rows[label] = {"source_path": label + ".json",
                               "path": ".temp/control/" + label + ".json",
                               "sha256": sha(raw), "bytes": len(raw), "mode": 0o600}
    base_path, scientific_path = private / "base-inventory.json", private / "scientific-inventory.json"
    put(base_path, encoded({"files": inventory(target)}))
    put(scientific_path, encoded({"files": scientific}))
    data = {"schema": transport.SCHEMA,
            "owner": {"root": str(owner), "head": git(owner, "rev-parse", "HEAD").decode().strip()},
            "source_root": str(source), "controls_root": str(controls),
            "destination": {"root": str(target), "head": head,
                            "tree": git(target, "rev-parse", "HEAD^{tree}").decode().strip(),
                            "branch": "campaign/transport-test",
                            "origin": "https://github.com/CultureBotAI/EdgeMech.git"},
            "base_inventory": {"path": str(base_path), "sha256": sha(base_path.read_bytes())},
            "scientific_inventory": {"path": str(scientific_path), "sha256": sha(scientific_path.read_bytes())},
            "control_inputs": control_rows}
    manifest = private / "request.json"
    args = SimpleNamespace(owned_root=owner, owner_head=data["owner"]["head"], manifest=manifest,
                           manifest_sha256=None, intake_module_sha256=transport.PRIMITIVE_SHA256,
                           claw=private, attempt_dir=private / "attempt", apply=False,
                           expected_plan_sha256=None)
    lease = {"entered": 0, "released": 0, "refuse": False}

    def directory(path):
        path = Path(path)
        require(path.is_absolute() and ".." not in path.parts, "Absolute directory required")
        require(all(p.is_dir() and not p.is_symlink() for p in (path, *path.parents)), "Directory required")
        return path

    def relative(name):
        require(type(name) is str and name and "\\" not in name, "Unsafe path")
        path = Path(name)
        require(not path.is_absolute() and str(path) == name
                and all(p not in {"..", ".", ".git"} for p in path.parts), "Unsafe path")
        return path

    def confined(root, name, **_):
        path = root / relative(name)
        require(not any(p.is_symlink() for p in (path, *path.parents)), "Symlink refused")
        return path

    def read_regular(path, expected=None, size=None):
        require(stat.S_ISREG(path.lstat().st_mode), "Regular file required")
        with _read_handle(path) as stream:
            raw = stream.read(64 * 1024 * 1024 + 1)
        require(len(raw) <= 64 * 1024 * 1024, "File too large")
        require(expected is None or sha(raw) == expected, "Input hash differs")
        require(size is None or len(raw) == size, "Input size differs")
        return raw

    def owner_state(root, expected):
        require(git(root, "rev-parse", "HEAD").decode().strip() == expected, "Owner HEAD changed")
        require(git(root, "remote", "get-url", "origin").decode().strip()
                == "https://github.com/CultureBotAI/EdgeMech.git", "Owner origin changed")
        return {"head": expected, "index": sha(git(root, "diff", "--cached", "--binary")),
                "status": sha(git(root, "status", "--porcelain", "--untracked-files=all"))}

    def checkout(root, expected_head, tree):
        require(git(root, "rev-parse", "HEAD").decode().strip() == expected_head, "HEAD changed")
        require(git(root, "rev-parse", "HEAD^{tree}").decode().strip() == tree, "Tree changed")
        require(git(root, "remote", "get-url", "origin").decode().strip()
                == "https://github.com/CultureBotAI/EdgeMech.git", "Origin changed")
        require(not git(root, "status", "--porcelain", "--untracked-files=all"), "Checkout not clean")
        require(all(row.startswith(b"H ") for row in git(root, "ls-files", "-v").splitlines()),
                "Hidden index entry")
        return {name: {"kind": "blob", "git_mode": item["git_mode"], "git_blob": item["git_blob"]}
                for name, item in inventory(root).items()}

    def ensure_parents(root, parent):
        current = root
        for part in parent.parts:
            current /= part
            if not current.exists():
                current.mkdir(mode=0o700)
            require(current.is_dir() and not current.is_symlink()
                    and stat.S_IMODE(current.stat().st_mode) == 0o700, "Private mode differs")

    def exclusive_bytes(path, raw, mode):
        with path.open("xb") as stream:
            stream.write(raw)
        path.chmod(mode)
        require(read_regular(path) == raw, "Readback differs")

    @contextmanager
    def bounded(_):
        yield

    @contextmanager
    def metadata_lease(_):
        require(not lease["refuse"], "Lease refused")
        lease["entered"] += 1
        try:
            yield
        finally:
            lease["released"] += 1

    m = SimpleNamespace(require=require, SHA=re.compile(r"[0-9a-f]{64}"),
                        COMMIT=re.compile(r"[0-9a-f]{40}"), MAX_FILE_BYTES=64 * 1024 * 1024,
                        MAX_TOTAL_BYTES=128 * 1024 * 1024, directory=directory, relative=relative,
                        confined=confined, read_regular=read_regular, git=git, owner_state=owner_state,
                        checkout=checkout, ORIGIN="https://github.com/CultureBotAI/EdgeMech.git",
                        digest=sha, document=json.loads, bounded=bounded, metadata_lease=metadata_lease,
                        ensure_parents=ensure_parents, exclusive_bytes=exclusive_bytes,
                        flush_directory=lambda _: None, utc=lambda: "2026-12-01T00:00:00Z")
    m.publish = lambda path, value: exclusive_bytes(path, encoded(value), 0o400)

    def refresh():
        put(manifest, encoded(data))
        args.manifest_sha256 = sha(manifest.read_bytes())

    def apply():
        args.apply = False
        planned = transport.execute(m, args)
        args.expected_plan_sha256 = planned["plan_sha256"]
        args.apply = True
        return transport.execute(m, args)

    refresh()
    return SimpleNamespace(owner=owner, target=target, source=source, controls=controls,
                           data=data, args=args, m=m, lease=lease, refresh=refresh, apply=apply,
                           scientific=scientific, base=inventory(target))


def test_exact_copy_preserves_science_controls_and_git(case):
    put(case.controls / "unrelated-retained.json", b"do not scan unrelated control root")
    result = case.apply()
    assert result["files_copied"] == 5 and result["control_files"] == 3
    assert result["native_calls"] == 0 and result["native_admission"] is False
    assert inventory(case.target) == case.base
    assert case.lease == {"entered": 1, "released": 1, "refuse": False}
    for name, item in case.scientific.items():
        assert sha((case.target / name).read_bytes()) == item["sha256"]
        assert (case.source / name).read_bytes() == (case.target / name).read_bytes()
        assert stat.S_IMODE((case.target / name).stat().st_mode) == 0o600
    with pytest.raises(ValueError, match="Attempt exists"):
        transport.execute(case.m, case.args)


@pytest.mark.parametrize("fault", ["manifest_pin", "owner", "source", "base", "canonical",
                                  "hidden_index", "origin", "branch", "duplicate", "mode",
                                  "control_missing", "source_extra", "control_science", "anchor"])
def test_refusals_precede_copy(case, fault):
    if fault == "manifest_pin":
        case.args.manifest_sha256 = "0" * 64
    elif fault == "owner":
        case.args.owner_head = "0" * 40
    elif fault == "source":
        (case.source / next(iter(case.scientific))).write_bytes(b"drift")
    elif fault in {"base", "canonical"}:
        name = "base.txt" if fault == "base" else "reviews/structured/prior/review.yaml"
        (case.target / name).write_bytes(b"drift")
    elif fault == "hidden_index":
        git(case.target, "update-index", "--assume-unchanged", "base.txt")
    elif fault == "origin":
        git(case.target, "remote", "set-url", "origin", "https://github.com/Other/repo.git")
    elif fault == "branch":
        git(case.target, "branch", "-m", "campaign/wrong")
    elif fault == "duplicate":
        case.data["control_inputs"]["registration"]["path"] = case.data["control_inputs"]["review"]["path"]
    elif fault == "mode":
        case.data["control_inputs"]["registration"]["mode"] = 0o644
    elif fault == "control_missing":
        del case.data["control_inputs"]["registration"]
    elif fault == "source_extra":
        put(case.source / ".temp/inputs/unlisted", b"extra")
    elif fault == "control_science":
        case.data["control_inputs"]["registration"]["path"] = next(iter(case.scientific))
    elif fault == "anchor":
        path = case.controls / "anchors.json"
        value = json.loads(path.read_bytes())
        value["review_sha256"] = "0" * 64
        put(path, encoded(value))
        case.data["control_inputs"]["anchors"].update(sha256=sha(path.read_bytes()), bytes=path.stat().st_size)
    if fault not in {"manifest_pin", "owner"}:
        case.refresh()
    with pytest.raises(ValueError):
        case.apply()
    assert not case.args.attempt_dir.exists()
    assert not (case.target / ".temp").exists()


@pytest.mark.parametrize("path", ["/absolute.json", "../escape", ".git/config",
                                  "reviews/structured/new/review.yaml", ".temp/control"])
def test_invalid_destination_paths(case, path):
    case.data["control_inputs"]["registration"]["path"] = path
    case.refresh()
    with pytest.raises(ValueError):
        case.apply()
    assert not case.args.attempt_dir.exists()


@pytest.mark.parametrize("kind", ["regular", "symlink", "fifo", "extra"])
def test_occupied_or_nonregular_destination(case, kind):
    path = case.target / next(iter(case.scientific))
    path.parent.mkdir(parents=True, mode=0o700)
    (case.target / ".temp").chmod(0o700)
    if kind == "regular":
        path.write_bytes(b"already exists")
    elif kind == "symlink":
        path.symlink_to(case.source / next(iter(case.scientific)))
    elif kind == "fifo":
        os.mkfifo(path)
    else:
        path.with_name("extra").write_bytes(b"unlisted")
    with pytest.raises(ValueError):
        case.apply()
    assert not case.args.attempt_dir.exists()


def test_wrong_plan_and_lease_refusal_do_not_write(case):
    case.args.apply = True
    case.args.expected_plan_sha256 = "0" * 64
    with pytest.raises(ValueError, match="reviewed plan"):
        transport.execute(case.m, case.args)
    case.lease["refuse"] = True
    with pytest.raises(ValueError, match="Lease refused"):
        case.apply()
    assert not case.args.attempt_dir.exists()
    assert not (case.target / ".temp").exists()


def test_partial_failure_is_preserved_and_context_released(case, monkeypatch):
    original = case.m.exclusive_bytes
    copies = []

    def fail_second(path, raw, mode):
        copies.append(str(path))
        if len(copies) == 2:
            raise OSError("injected second-copy failure")
        original(path, raw, mode)

    monkeypatch.setattr(case.m, "exclusive_bytes", fail_second)
    with pytest.raises(OSError, match="second-copy"):
        case.apply()
    failure = json.loads((case.args.attempt_dir / "FAILURE.json").read_bytes())
    assert len(failure["copied"]) == 1 and failure["retry_or_cleanup_authorized"] is False
    first = case.target / failure["copied"][0]
    before = first.read_bytes()
    assert case.lease["entered"] == case.lease["released"] == 1
    with pytest.raises(ValueError, match="Attempt exists"):
        transport.execute(case.m, case.args)
    assert first.read_bytes() == before and inventory(case.target) == case.base


def test_above_metadata_cap_source_uses_bounded_raw_reader(case):
    name = next(iter(case.scientific))
    raw = b"x" * (2 * 1024 * 1024 + 17)
    put(case.source / name, raw)
    case.scientific[name].update(sha256=sha(raw), bytes=len(raw))
    source_pin = case.data["scientific_inventory"]
    put(Path(source_pin["path"]), encoded({"files": case.scientific}))
    source_pin["sha256"] = sha(Path(source_pin["path"]).read_bytes())
    review_path = case.controls / "review.json"
    review = json.loads(review_path.read_bytes())
    review["source"]["inputs"] = [{"path": n, "sha256": p["sha256"]} for n, p in case.scientific.items()]
    anchors = {"source_inputs": {n: p["sha256"] for n, p in case.scientific.items()},
               "review_sha256": sha(canonical(review))}
    for label, value in (("review", review), ("anchors", anchors)):
        path = case.controls / (label + ".json")
        put(path, encoded(value))
        case.data["control_inputs"][label].update(sha256=sha(path.read_bytes()), bytes=path.stat().st_size)
    case.refresh()
    assert case.apply()["files_copied"] == 5
    assert (case.target / name).read_bytes() == raw


def test_owner_drift_on_lease_entry_refuses_before_copy(case, monkeypatch):
    original = case.m.metadata_lease

    @contextmanager
    def changed_owner(claw):
        with original(claw):
            (case.owner / "base.txt").write_bytes(b"independent owner update\n")
            git(case.owner, "add", "base.txt")
            git(case.owner, "-c", "user.name=Transport Test", "-c",
                "user.email=transport@example.invalid", "commit", "-m", "owner advanced")
            yield

    monkeypatch.setattr(case.m, "metadata_lease", changed_owner)
    with pytest.raises(ValueError, match="Owner HEAD changed"):
        case.apply()
    assert not case.args.attempt_dir.exists()
    assert not (case.target / ".temp").exists()
    assert case.lease["entered"] == case.lease["released"] == 1
    assert inventory(case.target) == case.base


def test_interruption_retains_partial_failure_and_releases_lease(case, monkeypatch):
    original = case.m.exclusive_bytes
    copies = []

    def interrupt_second(path, raw, mode):
        copies.append(str(path))
        if len(copies) == 2:
            raise KeyboardInterrupt("injected catchable copy interruption")
        original(path, raw, mode)

    monkeypatch.setattr(case.m, "exclusive_bytes", interrupt_second)
    with pytest.raises(KeyboardInterrupt, match="catchable copy"):
        case.apply()
    failure = json.loads((case.args.attempt_dir / "FAILURE.json").read_bytes())
    assert failure["error_type"] == "KeyboardInterrupt" and len(failure["copied"]) == 1
    assert failure["partial_state_preserved"] is True
    assert (case.target / failure["copied"][0]).is_file()
    assert case.lease["entered"] == case.lease["released"] == 1
    assert inventory(case.target) == case.base
