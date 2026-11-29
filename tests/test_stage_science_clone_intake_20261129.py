"""Synthetic offline intake boundaries; #220/#228/#206, 2026-11-29 UTC.

No retained research evidence, provider, actual clone, native SAVE or scoring.
Fixture repositories and private command state belong in the caller's durable
test root, outside the frozen scientific repository.
"""
import copy
import importlib.util
import json
import os
import stat
import subprocess
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location(
    "science_clone_intake", Path(__file__).parents[1]
    / "scripts/adhoc/stage_science_clone_intake_20261129.py")
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)
REAL_METADATA_LEASE = helper.metadata_lease


def encoded(value):
    return (json.dumps(value, sort_keys=True) + "\n").encode()


def put(path, raw, mode=0o400):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        path.chmod(0o600)
    path.write_bytes(raw)
    path.chmod(mode)


def git(root, *command):
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(root), *command],
        env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"},
        stderr=subprocess.PIPE).decode().strip()


@pytest.fixture
def intake(tmp_path, monkeypatch):
    owner = tmp_path / "owner"
    owner.mkdir(mode=0o700)
    tracked = {
        ".gitignore": b".temp/\n__pycache__/\n",
        "scripts/example.py": b"# synthetic execution member\n",
        "src/example.py": b"# second synthetic execution member\n",
        "reviews/structured/example/review.yaml": b"synthetic: true\n",
        "reviews/structured/example/review.md": b"Synthetic canonical pair\n",
    }
    for name, raw in tracked.items():
        put(owner / name, raw, 0o600)
    git(owner, "init", "-q")
    git(owner, "add", ".")
    git(owner, "-c", "user.name=Offline Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "Synthetic fixture")
    git(owner, "remote", "add", "origin", helper.ORIGIN)
    head, tree = git(owner, "rev-parse", "HEAD"), git(owner, "rev-parse", "HEAD^{tree}")
    durable = owner / ".temp"
    durable.mkdir(mode=0o700)
    source, target = durable / "source", durable / "destination"
    for root in (source, target):
        git(owner, "clone", "--local", "-q", str(owner), str(root))
        git(root, "remote", "set-url", "origin", helper.ORIGIN)
        (root / ".temp").mkdir(mode=0o700)
    claw = durable / "claw"
    claw.mkdir(mode=0o700)
    package = Path(".temp/package")
    private = {".temp/inputs/hidden.json": b'{"synthetic": true}\n',
               ".temp/inputs/writable.json": b'{"lineage": "synthetic"}\n'}
    for name, raw in private.items():
        put(source / name, raw)
    case = {"case_id": "example-01", "occurrence_id": "synthetic-occurrence"}
    view = str(package / "views/example-01.json")
    for name in helper.PACKAGE_NAMES - {"initial-manifest.json", "initial-plan.json"}:
        put(source / package / name, b"{}\n")
    put(source / view, encoded({"case_id": case["case_id"]}))
    instruction = {
        "schema": "edgemech-scientific-instructions/v1",
        "purpose": "scientific_calibration_candidate", "round_id": "synthetic-round",
        "manifest_path": str(package / "initial-manifest.json"),
        "read_paths": [".temp/inputs/hidden.json", view],
    }
    put(source / package / "initial-plan.json", encoded(instruction))
    files = []
    member_names = ["scripts/example.py", "src/example.py", *private, view,
                    str(package / "initial-plan.json"), str(package / "instructions.json"),
                    str(package / "retained-source-manifest.json")]
    for name in member_names:
        pin = {"path": name, "sha256": helper.digest((source / name).read_bytes()),
               "role": "proof_adapter" if name.startswith(("scripts/", "src/")) else "evidence",
               "visibility": "coordinator_only" if "hidden" in name else "reviewer"}
        if "writable" in name:
            pin["required_mode"] = "0600"
        files.append(pin)
    manifest = {
        "schema": "edgemech-calibration-round/v2",
        "package_purpose": "scientific_calibration_candidate", "scientific_status": "unassessed",
        "thresholds_changed": False, "round_id": "synthetic-round", "cases": [case], "files": files,
    }
    put(source / package / "initial-manifest.json", encoded(manifest))
    members = {pin["path"]: pin for pin in files}
    outputs = [
        {"path": str(path.relative_to(source)), "sha256": helper.digest(path.read_bytes()),
         "bytes": path.stat().st_size}
        for path in sorted((source / package).rglob("*")) if path.is_file()
    ]
    bindings = helper.tree_inventory(source)
    all_names = sorted(set(members) | {pin["path"] for pin in outputs})
    counts = {"verify_existing_committed_bytes": {"count": 0, "bytes": 0},
              "copy_exact_private_input": {"count": 0, "bytes": 0}}
    modes, rows = {}, []
    for name in all_names:
        path = source / name
        raw, info = path.read_bytes(), path.stat()
        committed = bindings.get(name)
        action = "verify_existing_committed_bytes" if committed else "copy_exact_private_input"
        counts[action]["count"] += 1
        counts[action]["bytes"] += len(raw)
        required = members.get(name, {}).get("required_mode", "0400")
        if not committed:
            modes[required] = modes.get(required, 0) + 1
        rows.append({
            "path": name, "sha256": helper.digest(raw), "bytes": len(raw),
            "source_mode": format(stat.S_IMODE(info.st_mode), "04o"),
            "source_uid": os.getuid(), "source_root": str(source), "destination_root": str(target),
            "action": action, "manifest_member": name in members,
            "package_output": name.startswith(str(package) + "/"),
            "role": members[name]["role"] if name in members else
                    helper.DESCRIPTIVE_ROLES[Path(name).name],
            "role_origin": "unchanged_manifest_metadata" if name in members else
                           "dossier_description_only_not_a_new_manifest_role",
            "manifest_metadata": copy.deepcopy(members.get(name)),
            "reviewer_read_path": name in instruction["read_paths"],
            "committed_binding": {"revision": head, "git_mode": committed["git_mode"],
                                  "git_blob": committed["git_blob"], "sha256": helper.digest(raw),
                                  "bytes": len(raw)} if committed else None,
            "destination_treatment": {"required_file_mode": required, "path_remapping": False,
                                      "overwrite_or_retry": False} if not committed else {},
        })
    canonical = []
    for name, raw in tracked.items():
        if name.startswith("reviews/"):
            canonical.append({"path": name, "sha256": helper.digest(raw), "bytes": len(raw),
                              "git_mode": bindings[name]["git_mode"],
                              "git_blob": bindings[name]["git_blob"]})
    data = {
        "schema": helper.SCHEMA, "executed_transfer": False, "actual_clone_runtime": None,
        "source_root": str(source), "destination_root": str(target), "origin": helper.ORIGIN,
        "head": head, "tree": tree,
        "manifest": {"path": str(package / "initial-manifest.json"),
                     "sha256": helper.digest(encoded(manifest))},
        "initial_instruction_plan": {"path": str(package / "initial-plan.json"),
                                     "sha256": helper.digest(encoded(instruction))},
        "additional_records_and_closure": {"additional_rows_are_copy_authorization": False},
        "package_output_bindings": outputs, "case_bindings": [case],
        "reviewer_read_paths": instruction["read_paths"], "reviewer_path_count": 2, "rows": rows,
        "canonical_preservation": {"head": head, "tree": tree, "pairs": [
            {"directory": "reviews/structured/example", "files": canonical}]},
        "counts": {
            "manifest_members": len(members), "package_output_files": len(outputs),
            "overlap_paths": len(set(members) & {pin["path"] for pin in outputs}),
            "deduplicated_paths": len(rows), "total_deduplicated_bytes": sum(r["bytes"] for r in rows),
            **counts, "private_destination_modes": modes,
            "canonical_membership_separate": {"files": 2, "pairs": 1,
                                              "bytes": sum(r["bytes"] for r in canonical)},
        },
    }
    dossier = durable / "intake.json"
    args = SimpleNamespace(
        owned_root=owner, owner_head=head, source=source, destination=target,
        intake=dossier, intake_sha256="", claw=claw, receipt=".temp/intake/attempt-01")
    state = {"enters": 0, "releases": 0, "refuse": False, "on_enter": None}

    def repin():
        put(dossier, encoded(data))
        args.intake_sha256 = helper.digest(dossier.read_bytes())

    @contextmanager
    def lease(_claw):
        state["enters"] += 1
        if state["refuse"]:
            raise RuntimeError("injected lock refusal")
        try:
            if state["on_enter"]:
                state["on_enter"]()
            yield
        finally:
            state["releases"] += 1

    monkeypatch.setattr(helper, "metadata_lease", lease)
    repin()
    return SimpleNamespace(args=args, data=data, repin=repin, state=state, source=source,
                           target=target, package=package, owner=owner, rows=rows)


def test_read_only_plan_exact_union_counts_and_no_receipt(intake):
    result = helper.prepare(intake.args)
    assert result["counts"]["deduplicated_paths"] == len(intake.rows)
    assert result["execution_members"] == 2
    assert result["counts"]["private_destination_modes"] == {"0400": 10, "0600": 1}
    assert result["producer"]["sha256"] == helper.digest(Path(SPEC.origin).read_bytes())
    assert not (intake.target / intake.args.receipt).exists()
    assert not (intake.target / intake.package).exists()
    assert intake.state["enters"] == 0 and result["production_coverage"] == 0

@pytest.mark.parametrize("configuration", ["absolute", "relative", "body-error"])
def test_real_lease_context_uses_configured_workspace_and_restores_environment(
        tmp_path, monkeypatch, configuration):
    import sys
    from types import ModuleType

    claw, workspace = tmp_path / "claw", tmp_path / "workspace"
    claw.mkdir()
    workspace.mkdir()
    calls = []
    prior = {"OPENCLAW_ORCHESTRATION_ROOT": "prior-root", "OPENCLAW_WORKSPACE": "prior-workspace"}
    for key, value in prior.items():
        monkeypatch.setenv(key, value)

    @contextmanager
    def lock(resource, operation, timeout):
        assert resource == "edgemech" and timeout == 120
        assert operation == "stage-exact-science-clone-intake"
        assert os.environ["OPENCLAW_WORKSPACE"] == str(workspace)
        assert os.environ["OPENCLAW_ORCHESTRATION_ROOT"] == str(claw)
        calls.append("acquired")
        try:
            yield
        finally:
            calls.append("released")

    parent = ModuleType("plugins")
    parent.__path__ = []
    locks, settings = ModuleType("plugins.lock_manager"), ModuleType("plugins.repository_settings")
    locks.LockManager = lambda: SimpleNamespace(lock=lock)
    settings.merged_repository_environment = lambda env_file: {
        "OPENCLAW_WORKSPACE": "relative" if configuration == "relative" else str(workspace)}
    monkeypatch.setitem(sys.modules, "plugins", parent)
    monkeypatch.setitem(sys.modules, "plugins.lock_manager", locks)
    monkeypatch.setitem(sys.modules, "plugins.repository_settings", settings)

    def invoke():
        with REAL_METADATA_LEASE(claw):
            if configuration == "body-error":
                raise OSError("injected body failure")

    if configuration == "absolute":
        invoke()
    else:
        with pytest.raises(ValueError if configuration == "relative" else OSError):
            invoke()
    assert {key: os.environ.get(key) for key in prior} == prior
    assert calls == ([] if configuration == "relative" else ["acquired", "released"])



def test_exact_copy_readback_preserves_source_and_committed_pairs(intake, monkeypatch):
    before = {r["path"]: ((intake.source / r["path"]).read_bytes(),
                         (intake.source / r["path"]).stat().st_mode) for r in intake.rows}
    called, real_git = [], helper.git

    def logged(root, *args):
        called.append(args[0])
        return real_git(root, *args)

    monkeypatch.setattr(helper, "git", logged)
    result = helper.apply(intake.args)
    assert result["status"] == "copied_and_read_back" and len(result["copied"]) == 11
    assert not result["scientific_authorization"] and intake.state["releases"] == 1
    assert set(called) <= {"rev-parse", "remote", "diff", "status", "ls-files", "ls-tree", "cat-file"}
    for row in intake.rows:
        source, target = intake.source / row["path"], intake.target / row["path"]
        assert (source.read_bytes(), source.stat().st_mode) == before[row["path"]]
        assert target.read_bytes() == source.read_bytes()
        if row["action"] == "copy_exact_private_input":
            assert stat.S_IMODE(target.stat().st_mode) == int(
                row["destination_treatment"]["required_file_mode"], 8)
    assert json.loads((intake.target / intake.args.receipt / "completion.json").read_bytes())[
        "intake_sha256"] == intake.args.intake_sha256
    with pytest.raises(ValueError, match="exists"):
        helper.apply(intake.args)


@pytest.mark.parametrize("boundary", ["lock", "owner-head", "owner-index", "source", "target"])
def test_main_mutation_boundary_refuses_state_change(intake, boundary):
    if boundary == "lock":
        intake.state["refuse"] = True
    elif boundary == "owner-head":
        intake.state["on_enter"] = lambda: setattr(intake.args, "owner_head", "1" * 40)
    elif boundary == "owner-index":
        def mutate_index():
            put(intake.owner / ".gitignore", b".temp/\n# changed index\n", 0o600)
            git(intake.owner, "add", ".gitignore")
        intake.state["on_enter"] = mutate_index
    elif boundary == "source":
        intake.state["on_enter"] = lambda: put(
            intake.source / ".temp/inputs/hidden.json", b"changed")
    else:
        intake.state["on_enter"] = lambda: put(
            intake.target / ".temp/inputs/hidden.json", b"existing")
    with pytest.raises((ValueError, RuntimeError)):
        helper.apply(intake.args)
    assert not (intake.target / intake.args.receipt).exists()
    assert not (intake.target / intake.package).exists()
    assert intake.state["releases"] == (0 if boundary == "lock" else 1)


@pytest.mark.parametrize("boundary", ["copy", "postcheck", "deadline"])
def test_partial_failure_preserved_no_retry_and_lock_release(intake, monkeypatch, boundary):
    original_write, original_prepare = helper.exclusive_bytes, helper.prepare
    writes = []

    def failing_write(path, raw, mode):
        if "/package/" in str(path):
            writes.append(path)
            if len(writes) == 2 and boundary == "copy":
                raise OSError("injected copy failure")
        original_write(path, raw, mode)

    def failing_prepare(args, **kw):
        if kw.get("persisted") and boundary == "postcheck":
            raise ValueError("injected postcheck failure")
        return original_prepare(args, **kw)

    monkeypatch.setattr(helper, "exclusive_bytes", failing_write)
    monkeypatch.setattr(helper, "prepare", failing_prepare)
    if boundary == "deadline":
        # Expiry after the durable plan, with no input copied.
        original_publish = helper.publish

        def expire_after_plan(path, value):
            original_publish(path, value)
            if path.name == "plan.json":
                monkeypatch.setattr(helper.time, "monotonic", lambda: 1e100)

        monkeypatch.setattr(helper, "publish", expire_after_plan)
    with pytest.raises((ValueError, OSError)):
        helper.apply(intake.args)
    attempt = intake.target / intake.args.receipt
    assert intake.state["releases"] == 1 and (attempt / "plan.json").is_file()
    if boundary != "deadline":
        failure = json.loads((attempt / "failure.json").read_bytes())
        assert failure["retry_or_cleanup_authorized"] is False
        assert failure["completed_copies"]
    assert not (attempt / "completion.json").exists()
    snapshot = {p: p.read_bytes() for p in attempt.iterdir() if p.is_file()}
    with pytest.raises(ValueError):
        helper.apply(intake.args)
    assert all(p.read_bytes() == raw for p, raw in snapshot.items())


@pytest.mark.parametrize("change", [
    "schema", "runtime", "roots", "supplemental", "omit", "extra", "duplicate", "hash",
    "count", "case", "navigation", "role", "visibility", "mode", "action", "committed",
])
def test_tampered_dossier_cannot_authorize_alternative_copy(intake, change):
    data = intake.data
    row = next(r for r in data["rows"] if r["path"] == ".temp/inputs/hidden.json")
    if change == "schema":
        data["schema"] = "unknown"
    elif change == "runtime":
        data["actual_clone_runtime"] = {}
    elif change == "roots":
        data["destination_root"] = str(intake.source)
    elif change == "supplemental":
        data["additional_records_and_closure"]["additional_rows_are_copy_authorization"] = True
    elif change == "omit":
        data["rows"].pop()
    elif change == "extra":
        data["rows"].append({**row, "path": ".temp/extra"})
    elif change == "duplicate":
        data["rows"].append(copy.deepcopy(row))
    elif change == "hash":
        row["sha256"] = "0" * 64
    elif change == "count":
        data["counts"]["total_deduplicated_bytes"] += 1
    elif change == "case":
        data["case_bindings"] = [{"case_id": "changed"}]
    elif change == "navigation":
        data["reviewer_read_paths"] = ["scripts/example.py"]
    elif change == "role":
        row["role"] = "reviewer_view"
    elif change == "visibility":
        row["manifest_metadata"]["visibility"] = "reviewer"
    elif change == "mode":
        row["destination_treatment"]["required_file_mode"] = "0600"
    elif change == "action":
        row["action"] = "verify_existing_committed_bytes"
    else:
        row["committed_binding"] = {"sha256": row["sha256"]}
    intake.repin()
    with pytest.raises(ValueError):
        helper.prepare(intake.args)
    assert not (intake.target / intake.package).exists()


@pytest.mark.parametrize("name", ["../escape", "/absolute", ".temp/../escape",
                                  ".temp//double", ".git/config", ".temp/back\\slash",
                                  ".temp/line\nbreak", ".temp/./dot"])
def test_noncanonical_paths_refused(name):
    with pytest.raises(ValueError):
        helper.relative(name)


@pytest.mark.parametrize("location", ["source", "destination", "dossier"])
@pytest.mark.parametrize("kind", ["symlink", "fifo", "directory"])
def test_nonregular_inputs_and_destinations_fail_without_blocking(intake, location, kind):
    path = (intake.args.intake if location == "dossier" else
            getattr(intake, "source" if location == "source" else "target")
            / ".temp/inputs/hidden.json")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        path.unlink()
    if kind == "symlink":
        path.symlink_to(path.parent / "missing")
    elif kind == "fifo":
        os.mkfifo(path)
    else:
        path.mkdir()
    with pytest.raises((ValueError, OSError)):
        helper.prepare(intake.args)
    assert not (intake.target / intake.args.receipt).exists()


@pytest.mark.parametrize("change", ["ignored-execution", "hidden-canonical",
                                  "canonical-bytes", "extra-package", "ancestor-link",
                                  "hidden-index", "foreign-origin"])
def test_ignored_inclusive_preservation_and_identity(intake, change):
    if change == "ignored-execution":
        put(intake.target / "scripts/__pycache__/hidden.py", b"# must be refused", 0o600)
    elif change == "hidden-canonical":
        git(intake.target, "config", "core.excludesFile", str(intake.owner / ".temp/ignore"))
        put(intake.owner / ".temp/ignore", b"review.extra\n")
        put(intake.target / "reviews/structured/example/review.extra", b"untracked")
    elif change == "canonical-bytes":
        put(intake.target / "reviews/structured/example/review.md", b"changed", 0o600)
    elif change == "extra-package":
        put(intake.source / intake.package / ".hidden", b"extra")
    elif change == "ancestor-link":
        (intake.target / ".temp/inputs").symlink_to(intake.source / ".temp/inputs")
    elif change == "hidden-index":
        git(intake.target, "update-index", "--assume-unchanged", "src/example.py")
    else:
        git(intake.target, "remote", "set-url", "origin", "https://example.invalid/repo")
    with pytest.raises(ValueError):
        helper.prepare(intake.args)


def test_duplicate_json_keys_are_rejected(intake):
    raw = intake.args.intake.read_bytes().rstrip()[:-1] + b', "schema": "shadow"}\n'
    put(intake.args.intake, raw)
    intake.args.intake_sha256 = helper.digest(raw)
    with pytest.raises(ValueError, match="Duplicate JSON"):
        helper.prepare(intake.args)


def test_receipt_cannot_overlap_payload(intake):
    intake.args.receipt = str(intake.package / "attempt")
    # This namespace is a child of the package, so it must not inject an extra
    # package member even though it does not overlap any existing leaf.
    with pytest.raises(ValueError, match="Receipt"):
        helper.prepare(intake.args)


@pytest.mark.parametrize("phase", ["pending-fsync", "link", "post-link-flush"])
def test_receipt_publication_failure_preserves_exact_evidence(tmp_path, monkeypatch, phase):
    final = tmp_path / "completion.json"
    original_flush, original_link, original_fsync = (
        helper.flush_directory, helper.os.link, helper.os.fsync)
    calls = {"flush": 0}

    def flush(path):
        calls["flush"] += 1
        if phase == "post-link-flush" and final.exists():
            raise OSError("injected post-link flush")
        original_flush(path)

    def link(*args, **kw):
        if phase == "link":
            raise OSError("injected link failure")
        original_link(*args, **kw)

    def fsync(fd):
        if phase == "pending-fsync" and stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("injected pending fsync")
        original_fsync(fd)

    monkeypatch.setattr(helper, "flush_directory", flush)
    monkeypatch.setattr(helper.os, "link", link)
    monkeypatch.setattr(helper.os, "fsync", fsync)
    with pytest.raises(OSError):
        helper.publish(final, {"complete": True})
    pending = tmp_path / ".completion.json.pending"
    assert pending.is_file()
    if phase == "post-link-flush":
        assert final.read_bytes() == pending.read_bytes()
    else:
        assert not final.exists()


def test_no_replace_publication_and_hash_readback_before_link(tmp_path, monkeypatch):
    final = tmp_path / "completion.json"
    helper.publish(final, {"first": True})
    original = final.read_bytes()
    with pytest.raises(FileExistsError):
        helper.publish(final, {"second": True})
    assert final.read_bytes() == original
    assert (tmp_path / ".completion.json.pending").exists()
    other = tmp_path / "other.json"
    read = helper.read_regular

    def corrupt_pending(path, *args, **kw):
        if Path(path).name == ".other.json.pending":
            raise ValueError("injected pending hash failure")
        return read(path, *args, **kw)

    monkeypatch.setattr(helper, "read_regular", corrupt_pending)
    with pytest.raises(ValueError, match="pending hash"):
        helper.publish(other, {})
    assert not other.exists()

def test_concurrent_attempts_have_only_one_writer(intake, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier, local

    # Cooperating shared lease is an additional guard. Even if two callers
    # reach the reservation together, exclusive mkdir must select one writer.
    barrier, per_thread = Barrier(2), local()
    real_prepare = helper.prepare
    (intake.target / ".temp/intake").mkdir(mode=0o700)

    def synchronized(args, **kwargs):
        result = real_prepare(args, **kwargs)
        per_thread.calls = getattr(per_thread, "calls", 0) + 1
        if per_thread.calls == 2:
            barrier.wait(timeout=20)
        return result

    monkeypatch.setattr(helper, "prepare", synchronized)

    def invoke():
        try:
            return helper.apply(intake.args)["status"]
        except FileExistsError:
            return "reservation_refused"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: invoke(), range(2)))
    assert sorted(results) == ["copied_and_read_back", "reservation_refused"]
    assert intake.state["releases"] == 2
    attempt = intake.target / intake.args.receipt
    assert (attempt / "completion.json").is_file()
    assert not (attempt / "failure.json").exists()


def test_post_link_failure_retains_complete_marker_and_forbids_retry(intake, monkeypatch):
    original = helper.flush_directory
    once = []
    attempt = intake.target / intake.args.receipt

    def fail_once(path):
        if (attempt / "completion.json").exists() and not once:
            once.append(True)
            raise OSError("injected completion directory flush")
        original(path)

    monkeypatch.setattr(helper, "flush_directory", fail_once)
    with pytest.raises(OSError, match="completion directory"):
        helper.apply(intake.args)
    complete = (attempt / "completion.json").read_bytes()
    failure = json.loads((attempt / "failure.json").read_bytes())
    assert failure["completion_marker_may_exist"] is True
    assert (attempt / ".completion.json.pending").read_bytes() == complete
    assert intake.state["releases"] == 1
    with pytest.raises(ValueError, match="exists"):
        helper.apply(intake.args)
    assert (attempt / "completion.json").read_bytes() == complete


def test_fifo_replacement_between_lstat_and_open_cannot_block(tmp_path, monkeypatch):
    path = tmp_path / "source.json"
    put(path, b"original")
    original = helper._read_handle

    @contextmanager
    def replaced(value):
        value.unlink()
        os.mkfifo(value)
        with original(value) as stream:
            yield stream

    monkeypatch.setattr(helper, "_read_handle", replaced)
    from kg_microbe_curation.identity import CurationError

    with pytest.raises(CurationError, match="regular"):
        helper.read_regular(path)


@pytest.mark.parametrize("change", ["overlap", "package-omit", "package-extra", "bytes", "source-mode",
                                  "source-uid", "canonical-pair", "canonical-blob"])
def test_secondary_inventory_and_file_pins_are_enforced(intake, change):
    data = intake.data
    if change == "overlap":
        next(p for p in data["package_output_bindings"]
             if p["path"].endswith("/instructions.json"))["sha256"] = "0" * 64
    elif change == "package-omit":
        data["package_output_bindings"].pop()
    elif change == "package-extra":
        data["package_output_bindings"].append(
            {"path": ".temp/package/extra", "sha256": "0" * 64, "bytes": 0})
    elif change in {"bytes", "source-mode", "source-uid"}:
        row = data["rows"][0]
        row[{"bytes": "bytes", "source-mode": "source_mode",
             "source-uid": "source_uid"}[change]] = (
            row["bytes"] + 1 if change == "bytes" else
            "0777" if change == "source-mode" else os.getuid() + 1)
    elif change == "canonical-pair":
        data["canonical_preservation"]["pairs"][0]["files"].pop()
    else:
        data["canonical_preservation"]["pairs"][0]["files"][0]["git_blob"] = "0" * 40
    intake.repin()
    with pytest.raises(ValueError):
        helper.prepare(intake.args)


def test_execution_inventory_suffixes_match_maintained_runtime():
    import ast

    path = Path(SPEC.origin).with_name("run_m5_review_worker_20261116.py")
    assignments = [node for node in ast.parse(path.read_bytes()).body
                   if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == "EXECUTION_SUFFIXES"
                           for target in node.targets)]
    assert len(assignments) == 1
    assert helper.EXECUTION_SUFFIXES == ast.literal_eval(assignments[0].value)


def test_main_parses_exact_inputs_and_remains_read_only(intake, monkeypatch, capsys):
    import sys

    monkeypatch.setattr(sys, "argv", [
        SPEC.origin, "--owned-root", str(intake.owner), "--source", str(intake.source),
        "--destination", str(intake.target), "--intake", str(intake.args.intake),
        "--intake-sha256", intake.args.intake_sha256, "--owner-head", intake.args.owner_head,
        "--claw", str(intake.args.claw), "--receipt", intake.args.receipt,
    ])
    previous_umask = os.umask(0o077)
    try:
        helper.main()
    finally:
        os.umask(previous_umask)
    assert json.loads(capsys.readouterr().out)["mode"] == "plan"
    assert not (intake.target / intake.args.receipt).exists()


def inject_target_package_member(intake, kind):
    directory = intake.target / intake.package
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    outside = intake.owner / ".temp/outside-original.txt"
    put(outside, b"outside bytes must remain unchanged\n")
    extra = directory / ".unlisted"
    if kind == "regular":
        put(extra, b"preexisting unknown bytes\n")
    elif kind == "symlink":
        extra.symlink_to(outside)
    elif kind == "fifo":
        os.mkfifo(extra)
    else:
        extra.mkdir(mode=0o700)
    return extra, outside


@pytest.mark.parametrize("stage", ["preflight", "lease"])
@pytest.mark.parametrize("kind", ["regular", "symlink", "fifo", "directory"])
def test_target_package_contamination_refused_before_payload_mutation(intake, kind, stage):
    retained = []

    def inject():
        retained.extend(inject_target_package_member(intake, kind))

    if stage == "preflight":
        inject()
    else:
        intake.state["on_enter"] = inject
    with pytest.raises(ValueError):
        helper.apply(intake.args)
    extra, outside = retained
    assert os.path.lexists(extra)
    assert outside.read_bytes() == b"outside bytes must remain unchanged\n"
    if kind == "regular":
        assert extra.read_bytes() == b"preexisting unknown bytes\n"
    assert not (intake.target / intake.args.receipt).exists()
    assert not (intake.target / intake.package / "initial-manifest.json").exists()
    assert not (intake.target / ".temp/inputs/hidden.json").exists()
    assert intake.state["releases"] == (0 if stage == "preflight" else 1)


@pytest.mark.parametrize("kind", ["regular", "symlink", "fifo", "directory"])
def test_target_package_postcopy_contamination_preserves_failure(intake, monkeypatch, kind):
    prepare, retained = helper.prepare, []

    def inject_on_readback(args, **kwargs):
        if kwargs.get("persisted"):
            retained.extend(inject_target_package_member(intake, kind))
        return prepare(args, **kwargs)

    monkeypatch.setattr(helper, "prepare", inject_on_readback)
    with pytest.raises(ValueError):
        helper.apply(intake.args)
    extra, outside = retained
    assert os.path.lexists(extra)
    assert outside.read_bytes() == b"outside bytes must remain unchanged\n"
    attempt = intake.target / intake.args.receipt
    assert not (attempt / "completion.json").exists()
    failure = json.loads((attempt / "failure.json").read_bytes())
    assert len(failure["completed_copies"]) == 11
    assert failure["retry_or_cleanup_authorized"] is False
    assert intake.state["releases"] == 1
    with pytest.raises(ValueError):
        helper.apply(intake.args)
    assert os.path.lexists(extra)


def test_target_package_expected_empty_parent_directories_are_allowed(intake):
    directory = intake.target / intake.package
    directory.mkdir(mode=0o700)
    (directory / "views").mkdir(mode=0o700)
    assert helper.prepare(intake.args)["mode"] == "plan"
    assert helper.apply(intake.args)["status"] == "copied_and_read_back"
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
