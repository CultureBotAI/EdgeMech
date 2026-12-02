"""Offline real-file/Git transport controls; no package, validator or science.

Issues220/228/267, 2026-12-02. Default to the retained repository473 primitive;
an explicit EDGEMECH_ASSOCIATION_INTAKE_PRIMITIVE override keeps the same hash guard.
The actual maintained file/state functions run; only the lock service is a
controlled local fixture. Explicit fault injection occurs at named boundaries.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = next(path for path in Path(__file__).resolve().parents
            if (path / "pyproject.toml").is_file())
SCRIPTS = ROOT / "scripts/adhoc"
sys.path.insert(0, str(SCRIPTS))
NAV_SPEC = importlib.util.spec_from_file_location(
    "association_navigation_loader", SCRIPTS / "intake_authoring_navigation_20261130.py")
navigation = importlib.util.module_from_spec(NAV_SPEC)
NAV_SPEC.loader.exec_module(navigation)
encoded, load = navigation.encoded, navigation.load

DEFAULT = Path(__file__).with_name("intake_scientific_associations_20261202.py")
HELPER = Path(os.environ.get("EDGEMECH_ASSOCIATION_TEST_HELPER",
                            str(DEFAULT if DEFAULT.is_file() else SCRIPTS / DEFAULT.name)))
SPEC = importlib.util.spec_from_file_location("association_intake_test", HELPER)
transport = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(transport)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)


def put(path, raw, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_bytes(raw)
    path.chmod(mode)


def repo(root):
    root.mkdir(mode=0o700)
    git(root, "init", "-b", "campaign/association-test")
    git(root, "remote", "add", "origin", "https://github.com/CultureBotAI/EdgeMech.git")
    put(root / ".gitignore", b".temp/\n", 0o644)
    put(root / "runtime.txt", b"retained synthetic runtime\n", 0o600)
    put(root / "reviews/structured/prior/review.yaml", b"retained canonical YAML\n", 0o600)
    put(root / "reviews/structured/prior/review.md", b"retained canonical Markdown\n", 0o600)
    git(root, "add", ".")
    git(root, "-c", "user.name=Intake Test", "-c", "user.email=intake@example.invalid",
        "commit", "-m", "synthetic retained base")


def inventory(root):
    result = {}
    for row in git(root, "ls-tree", "-rz", "HEAD").split(b"\0"):
        if not row:
            continue
        meta, name = row.split(b"\t", 1)
        mode, kind, blob = meta.decode().split()
        assert kind == "blob"
        raw = (root / name.decode()).read_bytes()
        result[name.decode()] = {"sha256": digest(raw), "bytes": len(raw),
                               "git_mode": mode, "git_blob": blob}
    return result


@pytest.fixture
def case(tmp_path, monkeypatch):
    primitive_path = Path(os.environ.get("EDGEMECH_ASSOCIATION_INTAKE_PRIMITIVE",
                                        str(SCRIPTS / "stage_science_clone_intake_20261129.py")))
    m = load(primitive_path, transport.PRIMITIVE_SHA, "actual_association_primitive")
    state_path = SCRIPTS / "intake_occurrence_profile_inputs_20261201.py"
    h = load(state_path, transport.STATE_SHA, "actual_association_state")
    owner = tmp_path / "owner"
    repo(owner)
    private = owner / ".temp"
    private.mkdir(mode=0o700)
    target, historical, neutral = [private / name for name in ("target", "historical", "neutral")]
    for root in (target, historical, neutral):
        repo(root)
    rows = []

    def association(name, source, disposition, mode):
        raw = source.read_bytes()
        rows.append({"destination_relative": name, "disposition": disposition,
                     "source": {"path": str(source), "sha256": digest(raw),
                                "bytes": len(raw), "mode": mode}})

    association("runtime.txt", target / "runtime.txt", "current_runtime_candidate", 0o600)
    put(historical / ".temp/inputs/original.raw", b"unchanged synthetic assertion\n", 0o400)
    put(historical / ".temp/inputs/alias.raw", b"unchanged synthetic assertion\n", 0o600)
    put(neutral / ".temp/assets/blank.json", b'{"value":"UNBOUND"}\n', 0o644)
    association(".temp/inputs/original.raw", historical / ".temp/inputs/original.raw",
                "unchanged_historical_input", 0o400)
    association(".temp/inputs/alias.raw", historical / ".temp/inputs/alias.raw",
                "exact_historical349_manifest_not_restamped", 0o600)
    association(".temp/authoring/blank.json", neutral / ".temp/assets/blank.json",
                "reviewed_neutral_schema_asset_non_executable_placeholders", 0o644)
    mapping = {"associations": rows, "cases": [], "fixed_auto_paths": [],
               "historical_presentations_unchanged": True, "original349": {}, "runtime_paths": []}
    map_path = private / "associations.json"
    put(map_path, encoded(mapping))
    data = {"schema": transport.SCHEMA,
            "owner": {"root": str(owner), "head": git(owner, "rev-parse", "HEAD").decode().strip()},
            "destination": {"root": str(target), "head": git(target, "rev-parse", "HEAD").decode().strip(),
                            "tree": git(target, "rev-parse", "HEAD^{tree}").decode().strip(),
                            "branch": "campaign/association-test", "origin": m.ORIGIN},
            "base_files": inventory(target),
            "associations": {"path": str(map_path), "sha256": digest(map_path.read_bytes())},
            "donors": {label: {"root": str(root), "head": git(root, "rev-parse", "HEAD").decode().strip()}
                       for label, root in (("historical", historical), ("neutral", neutral))},
            "private_modes": {row["destination_relative"]: 0o400 if index == 1 else 0o600
                              for index, row in enumerate(rows) if index},
            "expected": {"runtime_files": 1, "private_files": 3,
                         "total_bytes": sum(row["source"]["bytes"] for row in rows)},
            "attempt_dir": str(private / "attempt")}
    request = private / "request.json"
    args = SimpleNamespace(owned_root=owner, owner_head=data["owner"]["head"], request=request,
                           request_sha256=None, intake_module=primitive_path,
                           intake_module_sha256=transport.PRIMITIVE_SHA, state_module=state_path,
                           state_module_sha256=transport.STATE_SHA, claw=private,
                           apply=False, expected_plan_sha256=None)
    lease = {"entered": 0, "released": 0, "refuse": False, "on_enter": None}

    @contextmanager
    def lock(_):
        if lease["refuse"]:
            raise ValueError("Lease refused")
        lease["entered"] += 1
        try:
            if lease["on_enter"]:
                lease["on_enter"]()
            yield
        finally:
            lease["released"] += 1

    monkeypatch.setattr(m, "metadata_lease", lock)

    def refresh():
        put(map_path, encoded(mapping))
        data["associations"]["sha256"] = digest(map_path.read_bytes())
        put(request, encoded(data))
        args.request_sha256 = digest(request.read_bytes())

    def plan():
        args.apply = False
        return transport.execute(m, h, args)

    def apply():
        args.expected_plan_sha256 = plan()["plan_sha256"]
        args.apply = True
        return transport.execute(m, h, args)

    refresh()
    return SimpleNamespace(m=m, h=h, args=args, data=data, mapping=mapping, rows=rows,
                           target=target, owner=owner, historical=historical, neutral=neutral,
                           attempt=Path(data["attempt_dir"]), lease=lease,
                           refresh=refresh, plan=plan, apply=apply)


def test_plan_then_exact_apply_preserves_runtime_aliases_and_donors(case):
    before = inventory(case.target)
    modes = {name: stat.S_IMODE((case.target / name).stat().st_mode) for name in before}
    planned = case.plan()
    assert planned["mutation"] is False and not case.attempt.exists()
    assert not (case.target / ".temp").exists()
    result = case.apply()
    assert result["verified_runtime_files"] == 1 and result["files_copied"] == 3
    assert result["native_calls"] == 0 and result["native_admission"] is False
    assert result["metadata_context_released"] is True
    assert inventory(case.target) == before
    assert {name: stat.S_IMODE((case.target / name).stat().st_mode) for name in before} == modes
    for row in case.rows[1:]:
        source = Path(row["source"]["path"])
        target = case.target / row["destination_relative"]
        assert target.read_bytes() == source.read_bytes()
        assert stat.S_IMODE(source.stat().st_mode) == row["source"]["mode"]
        assert stat.S_IMODE(target.stat().st_mode) == case.data["private_modes"][row["destination_relative"]]
    assert case.lease["entered"] == case.lease["released"] == 1
    assert (case.attempt / "COMPLETION.json").is_file()
    with pytest.raises(ValueError, match="Attempt exists"):
        case.apply()


@pytest.mark.parametrize("fault", ["runtime", "canonical", "donor", "donor_mode",
                                  "donor_head", "destination", "nonregular", "duplicate",
                                  "owner", "plan_hash"])
def test_precopy_refusal_preserves_existing_files(case, fault):
    case.args.expected_plan_sha256 = case.plan()["plan_sha256"]
    case.args.apply = True
    if fault == "runtime":
        (case.target / "runtime.txt").write_bytes(b"changed")
    elif fault == "canonical":
        put(case.target / "reviews/structured/extra/hidden", b"unexpected ignored-inclusive member")
    elif fault == "donor":
        Path(case.rows[1]["source"]["path"]).chmod(0o600)
        put(Path(case.rows[1]["source"]["path"]), b"changed", 0o400)
    elif fault == "donor_mode":
        Path(case.rows[1]["source"]["path"]).chmod(0o600)
    elif fault == "donor_head":
        git(case.historical, "-c", "user.name=Intake Test", "-c", "user.email=intake@example.invalid",
            "commit", "--allow-empty", "-m", "changed donor")
    elif fault == "destination":
        put(case.target / case.rows[1]["destination_relative"], b"retain this existing file")
    elif fault == "nonregular":
        path = Path(case.rows[2]["source"]["path"])
        path.unlink()
        path.symlink_to(Path(case.rows[1]["source"]["path"]))
    elif fault == "duplicate":
        case.mapping["associations"].append(case.rows[1])
        case.refresh()
    elif fault == "owner":
        git(case.owner, "remote", "set-url", "origin", "https://example.invalid/changed")
    else:
        case.args.expected_plan_sha256 = "0" * 64
    with pytest.raises(ValueError):
        transport.execute(case.m, case.h, case.args)
    assert not case.attempt.exists() and case.lease["entered"] == 0
    if fault == "destination":
        assert (case.target / case.rows[1]["destination_relative"]).read_bytes() == b"retain this existing file"


def test_lock_refusal_has_no_attempt_or_private_copy(case):
    case.lease["refuse"] = True
    with pytest.raises(ValueError, match="Lease refused"):
        case.apply()
    assert not case.attempt.exists() and not (case.target / ".temp").exists()


def test_owner_drift_on_lease_entry_refuses_before_any_copy(case):
    case.lease["on_enter"] = lambda: put(case.owner / "untracked-owner.txt", b"state drift")
    with pytest.raises(ValueError):
        case.apply()
    assert not case.attempt.exists() and not (case.target / ".temp").exists()
    assert case.lease["entered"] == case.lease["released"] == 1


@pytest.mark.parametrize("interrupted", [False, True])
def test_partial_failure_is_preserved_and_lease_released(case, monkeypatch, interrupted):
    original = case.m.exclusive_bytes
    second = case.target / case.rows[2]["destination_relative"]
    error = KeyboardInterrupt if interrupted else OSError

    def stop(path, raw, mode):
        if path == second:
            raise error("injected second-copy interruption")
        return original(path, raw, mode)

    monkeypatch.setattr(case.m, "exclusive_bytes", stop)
    with pytest.raises(error, match="injected second-copy"):
        case.apply()
    first = case.rows[1]["destination_relative"]
    assert (case.target / first).read_bytes() == Path(case.rows[1]["source"]["path"]).read_bytes()
    assert not second.exists() and not (case.attempt / "COMPLETION.json").exists()
    failure = json.loads((case.attempt / "FAILURE.json").read_bytes())
    assert failure["copied"] == [first] and failure["attempting"] == str(second.relative_to(case.target))
    assert failure["partial_state_preserved"] is True and failure["retry_or_cleanup_authorized"] is False
    assert case.lease["entered"] == case.lease["released"] == 1
    with pytest.raises(ValueError, match="Attempt exists"):
        case.apply()
