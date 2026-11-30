"""Synthetic exact-input and real process/lease lifetime boundaries; #220/#228/M80.

All fixtures, copies and subprocess output remain in the caller's durable test
root. No real research inputs, configured production locks or scientific actions.
"""
import copy
import fcntl
import importlib.util
import json
import os
import select
import signal
import stat
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("EDGE_RETAINED_HELPER_UNDER_TEST",
                             ROOT / "scripts/adhoc/stage_retained_science_inputs_20261129.py"))
SPEC = importlib.util.spec_from_file_location("retained_candidate", SOURCE)
helper = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = helper
exec(compile(SOURCE.read_bytes(), str(SOURCE), "exec"), helper.__dict__)
PROBE = ROOT / "scripts/adhoc/probe_retained_input_lifetime_20261129.py"


def git(root, *args):
    return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", "-C", str(root), *args],
                                   stderr=subprocess.PIPE).decode().strip()


def put(path, raw, mode=0o400):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        path.chmod(0o600)
    path.write_bytes(raw)
    path.chmod(mode)


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (tmp_path / "SYNTHETIC-ONLY").write_bytes(b"retained-input-test-fixture\n")
    owner = tmp_path / "owner"
    owner.mkdir(mode=0o700)
    git(owner, "init", "-q", "-b", "campaign/owner-fixture")
    put(owner / ".gitignore", b".temp/\n**/.ignored\n")
    put(owner / "reviews/structured/example/review.yaml", b"synthetic: true\n")
    put(owner / "reviews/structured/example/review.md", b"Synthetic pair\n")
    git(owner, "add", ".")
    git(owner, "-c", "user.name=Offline Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "Synthetic fixture")
    git(owner, "remote", "add", "origin", helper.ORIGIN)
    subtree = owner / ".temp/restart-20261120"
    subtree.mkdir(parents=True, mode=0o700)
    owner.joinpath(".temp").chmod(0o700)
    source, target = subtree / "source", subtree / "destination"
    for name, root in (("source", source), ("destination", target)):
        git(owner, "clone", "--local", "-q", str(owner), str(root))
        git(root, "remote", "set-url", "origin", helper.ORIGIN)
        git(root, "checkout", "-qb", "campaign/" + name)
        (root / ".temp").mkdir(mode=0o700)
    originals = {".temp/retained/a.json": b'{"synthetic": true}\n',
                 ".temp/retained/nested/b.xml": b"<synthetic/>\n"}
    for name, raw in originals.items():
        put(source / name, raw)
    def pin(root):
        return {"root": str(root), "head": git(root, "rev-parse", "HEAD"),
                "tree": git(root, "rev-parse", "HEAD^{tree}"),
                "branch": git(root, "branch", "--show-current")}
    manifest = {"schema": helper.SCHEMA,
                "owner": {"root": str(owner), "head": git(owner, "rev-parse", "HEAD"),
                          "staged_diff_sha256": helper.digest(b"")},
                "source": pin(source), "destination": pin(target),
                "directories": [".temp/retained", ".temp/retained/nested"],
                "members": [{"path": name, "bytes": len(raw), "sha256": helper.digest(raw)}
                            for name, raw in originals.items()],
                "historical_proposal_sha256": "a" * 64,
                "historical_commands_sha256": "b" * 64}
    path = owner / ".temp/manifest.json"
    put(path, helper.encoded(manifest))
    workspace = tmp_path / "workspace"
    workspace.mkdir(mode=0o700)
    claw = tmp_path / "claw"
    put(claw / ".env", ("OPENCLAW_WORKSPACE=" + str(workspace) + "\n").encode())
    monkeypatch.setenv("OPENCLAW_WORKSPACE", str(workspace))
    args = SimpleNamespace(manifest=path, manifest_sha256=helper.digest(path.read_bytes()),
                           owned_root=owner, claw=claw, attempt="retained-input-intake-fixture",
                           plan=owner / ".temp/frozen-plan.json", plan_sha256=None,
                           seconds=30, lease_seconds=90, recovery_seconds=5, receipt_seconds=3,
                           clock_tolerance=0.2, recovery_owner="synthetic-owner",
                           outer_deadline_monotonic_ns=0)
    return SimpleNamespace(root=tmp_path, owner=owner, source=source, target=target,
                           manifest=manifest, originals=originals, args=args, workspace=workspace)


def freeze(case):
    with helper.Budget(30) as budget:
        value = helper.plan(case.args, budget)
    put(case.args.plan, helper.encoded(value))
    case.args.plan_sha256 = helper.digest(case.args.plan.read_bytes())
    return value


def run(case):
    case.args.outer_deadline_monotonic_ns = time.monotonic_ns() + int((case.args.seconds + 10) * 1e9)
    with helper.Budget(case.args.seconds) as budget:
        return helper.apply(case.args, budget)


def change_manifest(case, change):
    value = copy.deepcopy(case.manifest)
    change(value)
    put(case.args.manifest, helper.encoded(value))
    case.args.manifest_sha256 = helper.digest(case.args.manifest.read_bytes())


def historical(case, mutation=None):
    """Historical format: mkdir block, hash-bound copy block, mode block, flush."""
    proposal = {"bounded_input_intake": {
        "source_root": str(case.source), "destination_root": str(case.target),
        "count": len(case.originals),
        "pins": {name: helper.digest(raw) for name, raw in case.originals.items()}}}
    commands = [{"operation": "mkdir", "argv": ["/bin/mkdir", "-m", "700", str(case.target / name)]}
                for name in case.manifest["directories"]]
    for name, raw in case.originals.items():
        commands.append({"operation": "copy_no_clobber",
                         "argv": ["/bin/cp", "-n", str(case.source / name), str(case.target / name)],
                         "expected_sha256": helper.digest(raw)})
    for name, raw in case.originals.items():
        commands.append({"operation": "chmod_exact_private_leaf",
                         "argv": ["/bin/chmod", "400", str(case.target / name)],
                         "expected_sha256": helper.digest(raw)})
    commands.append({"operation": "flush", "argv": ["/bin/sync"]})
    utilities = {"schema": "coordinator-private-native-utility-input-intake/v1",
                 "owner": case.manifest["owner"],
                 "source": {k: case.manifest["source"][k] for k in ("root", "head")},
                 "destination": {k: case.manifest["destination"][k] for k in ("root", "head")},
                 "expected_new_members": {"files": len(case.originals), "directories": 2},
                 "exact_utility_commands": commands}
    if mutation:
        mutation(proposal, utilities)
    for label, value in (("source_proposal", proposal), ("utility_manifest", utilities)):
        path = case.owner / ".temp" / (label + ".json")
        raw = helper.encoded(value)
        put(path, raw)
        setattr(case.args, label, path)
        setattr(case.args, label + "_sha256", helper.digest(raw))
    return proposal, utilities


def test_historical_batch_derivation_preserves_paths_and_aliases_without_mutation(case, monkeypatch):
    alias = ".temp/retained/alias.json"
    case.originals[alias] = case.originals[".temp/retained/a.json"]
    put(case.source / alias, case.originals[alias])
    historical(case)
    def refuse(*a, **kw):
        raise AssertionError("Derivation must not acquire a lease or write a target")
    monkeypatch.setattr(helper.LockManager, "lock", refuse)
    monkeypatch.setattr(helper, "exclusive", refuse)
    with helper.Budget(30) as budget:
        result = helper.derive_manifest(case.args, budget)
    assert result["directories"] == case.manifest["directories"]
    assert result["source"] == case.manifest["source"]
    assert result["destination"] == case.manifest["destination"]
    assert [r["path"] for r in result["members"]] == list(case.originals)
    assert len(result["members"]) == 3
    assert result["members"][0]["sha256"] == result["members"][2]["sha256"]
    assert result["historical_commands_sha256"] == case.args.utility_manifest_sha256
    assert result["historical_proposal_sha256"] == case.args.source_proposal_sha256
    assert all(r["bytes"] == len(case.originals[r["path"]]) for r in result["members"])
    assert not (case.target / ".temp/retained").exists()
    assert not (case.workspace / "locks").exists()


@pytest.mark.parametrize("mutation", [
    lambda p, u: u["exact_utility_commands"][2].update(expected_sha256="f" * 64),
    lambda p, u: u["exact_utility_commands"][4].update(expected_sha256="f" * 64),
    lambda p, u: u["exact_utility_commands"][4]["argv"].__setitem__(1, "600"),
    lambda p, u: u["exact_utility_commands"][2]["argv"].__setitem__(1, "-f"),
    lambda p, u: u["exact_utility_commands"][2]["argv"].__setitem__(3, str(case_path(u) / ".temp/outside")),
    lambda p, u: u["exact_utility_commands"].insert(3, copy.deepcopy(u["exact_utility_commands"][2])),
    lambda p, u: u["exact_utility_commands"].pop(3),
    lambda p, u: u["exact_utility_commands"].append({"operation": "flush", "argv": ["/bin/sync"]}),
    lambda p, u: u["exact_utility_commands"].__setitem__(0, None),
    lambda p, u: p["bounded_input_intake"].update(count=1),
    lambda p, u: u["expected_new_members"].update(files=True),
    lambda p, u: p["bounded_input_intake"].update(source_root=u["destination"]["root"]),
])
def test_derivation_rejects_changed_historical_bindings_before_target_write(case, mutation):
    historical(case, mutation)
    with helper.Budget(30) as budget, pytest.raises(ValueError):
        helper.derive_manifest(case.args, budget)
    assert not (case.target / ".temp/retained").exists()
    assert not (case.workspace / "locks").exists()


def case_path(utilities):
    return Path(utilities["destination"]["root"])


def test_derivation_requires_actual_source_bytes_and_absent_target(case):
    historical(case)
    name, raw = next(iter(case.originals.items()))
    put(case.source / name, b"modified")
    with helper.Budget(30) as budget, pytest.raises(ValueError, match="hash changed"):
        helper.derive_manifest(case.args, budget)
    put(case.source / name, raw)
    (case.target / ".temp/retained").mkdir(mode=0o700)
    with helper.Budget(30) as budget, pytest.raises(ValueError, match="already exists"):
        helper.derive_manifest(case.args, budget)


def test_derivation_cli_emits_semantic_manifest_without_lease(case):
    historical(case)
    command = [sys.executable, "-B", str(SOURCE), "--derive-manifest", "--owned-root", str(case.owner),
               "--claw", str(case.args.claw), "--attempt", case.args.attempt,
               "--source-proposal", str(case.args.source_proposal),
               "--source-proposal-sha256", case.args.source_proposal_sha256,
               "--utility-manifest", str(case.args.utility_manifest),
               "--utility-manifest-sha256", case.args.utility_manifest_sha256]
    result = subprocess.run(command, capture_output=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["schema"] == helper.SCHEMA
    assert not (case.workspace / "locks").exists()
    assert not (case.target / ".temp/retained").exists()
    refusal = subprocess.run(command + ["--apply"], capture_output=True, timeout=30, check=False)
    assert refusal.returncode == 1


def test_exact_plan_and_copy_are_distinct_release_verified_and_retry_refuses(case):
    planned = freeze(case)
    assert not (case.workspace / "locks").exists()
    assert not (case.target / ".temp/retained").exists()
    result = run(case)
    assert result["status"] == "copied_read_back_released"
    assert result["completed_members"] == 2
    assert not (case.workspace / "locks/edgemech.lock").exists()
    for name, raw in case.originals.items():
        assert (case.target / name).read_bytes() == raw
        assert stat.S_IMODE((case.target / name).stat().st_mode) == 0o400
    attempt = Path(planned["attempt"])
    marker = json.loads((attempt / "data-complete.json").read_bytes())
    assert marker["status"] == "copied_read_back_release_not_yet_proven"
    assert (attempt / ".data-complete.json.pending").exists()
    with pytest.raises(ValueError, match="exists"):
        run(case)


@pytest.mark.parametrize("mutation", [
    lambda m: m["members"].append(copy.deepcopy(m["members"][0])),
    lambda m: m["directories"].append(m["directories"][0]),
    lambda m: m["directories"].append(".temp/extra"),
    lambda m: m["members"][0].update(path="../outside"),
    lambda m: m["members"][0].update(bytes=True),
    lambda m: m["members"][0].update(sha256="f" * 64),
    lambda m: m["source"].update(root=m["destination"]["root"]),
])
def test_manifest_refuses_ambiguous_or_changed_input_before_mutation(case, mutation):
    change_manifest(case, mutation)
    with pytest.raises(ValueError):
        freeze(case)
    assert not (case.target / ".temp/retained").exists()
    assert not (case.workspace / "locks").exists()


def test_duplicate_json_keys_are_not_silently_collapsed(case):
    raw = case.args.manifest.read_bytes().replace(b'"schema":', b'"schema":"duplicate","schema":', 1)
    put(case.args.manifest, raw)
    case.args.manifest_sha256 = helper.digest(raw)
    with pytest.raises(ValueError, match="Duplicate"):
        freeze(case)


@pytest.mark.parametrize("kind", ["fifo", "symlink", "changed", "writable"])
def test_bad_source_type_or_identity_refuses_before_intake(case, kind):
    path = case.source / next(iter(case.originals))
    path.unlink()
    if kind == "fifo":
        os.mkfifo(path)
    elif kind == "symlink":
        path.symlink_to(case.source / list(case.originals)[1])
    else:
        put(path, b"changed" if kind == "changed" else case.originals[next(iter(case.originals))],
            mode=0o600 if kind == "writable" else 0o400)
    started = time.monotonic()
    with pytest.raises(ValueError):
        freeze(case)
    assert time.monotonic() - started < 5
    assert not (case.target / ".temp/retained").exists()


def test_existing_target_even_identical_is_never_reused(case):
    name, raw = next(iter(case.originals.items()))
    put(case.target / name, raw)
    with pytest.raises(ValueError, match="exists"):
        freeze(case)
    assert (case.target / name).read_bytes() == raw


@pytest.mark.parametrize("role", ["source", "destination"])
def test_detached_or_invalid_branch_cannot_be_planned_or_derived(case, role):
    root = case.source if role == "source" else case.target
    git(root, "checkout", "--detach", "HEAD")
    change_manifest(case, lambda m: m[role].update(branch=""))
    with pytest.raises(ValueError, match="branch"):
        freeze(case)
    historical(case)
    with helper.Budget(30) as budget, pytest.raises(ValueError, match="branch"):
        helper.derive_manifest(case.args, budget)
    assert not (case.workspace / "locks").exists()
    assert not (case.target / ".temp/retained").exists()


@pytest.mark.parametrize("branch", [None, [], 1, ""])
def test_invalid_branch_type_refuses_attached_checkout(case, branch):
    change_manifest(case, lambda m: m["destination"].update(branch=branch))
    with pytest.raises(ValueError, match="branch"):
        freeze(case)


def test_terminal_serializer_stays_in_child_budget(case, monkeypatch):
    monkeypatch.setattr(helper, "plan", lambda args, budget: {"synthetic_terminal": True})
    original = helper.encoded
    def delayed(value):
        time.sleep(0.15)
        return original(value)
    monkeypatch.setattr(helper, "encoded", delayed)
    args = SimpleNamespace(**vars(case.args), apply=False, derive_manifest=False)
    args.seconds = 0.05
    monkeypatch.setattr(helper, "parser", lambda: SimpleNamespace(parse_args=lambda: args))
    started = time.monotonic()
    assert helper.main() == 124, "Terminal serialization exceeded budget but returned success"
    assert time.monotonic() - started < 0.5
    assert not (case.workspace / "locks").exists()


def test_terminal_descriptor_mode_is_restored_after_cancellation():
    reader, writer = os.pipe()
    try:
        assert os.get_blocking(writer)
        with pytest.raises(helper.Cancelled):
            with helper.Budget(0.05), helper.nonblocking(writer):
                assert not os.get_blocking(writer)
                time.sleep(1)
        assert os.get_blocking(writer)
    finally:
        os.close(reader)
        os.close(writer)


def test_ignored_canonical_extra_is_detected(case):
    put(case.target / "reviews/structured/example/.ignored", b"unexpected")
    with pytest.raises(ValueError):
        freeze(case)


def test_lock_refusal_cannot_enter_copy(case):
    freeze(case)
    manager = helper.LockManager({"locks_dir": case.workspace / "locks", "my_id": "contender"})
    with manager.lock("edgemech", "fixture-contender", timeout=90):
        before = (case.workspace / "locks/edgemech.lock").read_bytes()
        with pytest.raises(RuntimeError, match="Failed to acquire"):
            run(case)
        assert (case.workspace / "locks/edgemech.lock").read_bytes() == before
    assert not (case.target / ".temp/retained").exists()


def test_owner_change_after_lock_prevents_any_intake(case, monkeypatch):
    freeze(case)
    original = helper.LockManager.lock
    @contextmanager
    def changed(manager, *args, **kwargs):
        with original(manager, *args, **kwargs):
            put(case.owner / "changed.txt", b"owner changed")
            yield
    monkeypatch.setattr(helper.LockManager, "lock", changed)
    with pytest.raises(ValueError, match="Owner/input state changed"):
        run(case)
    assert not (case.target / ".temp/retained").exists()
    assert not (case.workspace / "locks/edgemech.lock").exists()


def test_source_change_after_lock_refuses_before_any_target_mutation(case, monkeypatch):
    planned = freeze(case)
    original = helper.LockManager.lock
    @contextmanager
    def changed(manager, *args, **kwargs):
        with original(manager, *args, **kwargs):
            put(case.source / next(iter(case.originals)), b"changed after lease acquisition")
            yield
    monkeypatch.setattr(helper.LockManager, "lock", changed)
    with pytest.raises(ValueError, match="size changed|hash changed"):
        run(case)
    assert not Path(planned["attempt"]).exists()
    assert not (case.target / ".temp/retained").exists()
    assert not (case.workspace / "locks/edgemech.lock").exists()


def test_owner_same_head_branch_change_under_lease_is_detected(case, monkeypatch):
    freeze(case)
    original = helper.LockManager.lock
    @contextmanager
    def changed(manager, *args, **kwargs):
        with original(manager, *args, **kwargs):
            git(case.owner, "checkout", "-qb", "campaign/different-owner")
            yield
    monkeypatch.setattr(helper.LockManager, "lock", changed)
    with pytest.raises(ValueError, match="Owner/input state changed"):
        run(case)
    assert not (case.target / ".temp/retained").exists()


def test_expiry_reclamation_preserves_new_lease_and_stops_old_writer(case, monkeypatch):
    freeze(case)
    original = helper.exclusive
    with ExitStack() as replacements:
        replacement = None
        def expire_and_replace(path, raw, guard):
            nonlocal replacement
            original(path, raw, guard)
            if path.name == "a.json":
                lock = case.workspace / "locks/edgemech.lock"
                value = yaml.safe_load(lock.read_bytes())
                value["expires_at"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
                lock.write_text(yaml.safe_dump(value))
                contender = helper.LockManager({"locks_dir": lock.parent, "my_id": "new-contender"})
                replacements.enter_context(contender.lock("edgemech", "after-reclaim", timeout=90))
                replacement = lock.read_bytes()
        monkeypatch.setattr(helper, "exclusive", expire_and_replace)
        with pytest.raises(ValueError, match="replaced"):
            run(case)
        assert (case.workspace / "locks/edgemech.lock").read_bytes() == replacement
        assert not (case.target / list(case.originals)[1]).exists()


def test_post_link_receipt_flush_failure_retains_marker_but_is_not_success(case, monkeypatch):
    planned = freeze(case)
    original = helper.flush_directory
    fired = False
    def fail_after_link(path, guard):
        nonlocal fired
        marker = Path(planned["attempt"]) / "data-complete.json"
        if path == marker.parent and marker.exists() and not fired:
            fired = True
            raise OSError("post-link flush failure")
        return original(path, guard)
    monkeypatch.setattr(helper, "flush_directory", fail_after_link)
    with pytest.raises(OSError, match="post-link"):
        run(case)
    assert (Path(planned["attempt"]) / "data-complete.json").exists()
    assert (Path(planned["attempt"]) / "failure.json").exists()
    assert not (case.workspace / "locks/edgemech.lock").exists()


@pytest.mark.parametrize("where", ["copy", "fsync", "receipt"])
def test_partial_failure_closes_handles_and_releases_without_success_marker(case, monkeypatch, where):
    planned = freeze(case)
    original = helper.exclusive
    def fail(path, raw, guard):
        if (where == "copy" and path.name == "b.xml") or (where == "receipt" and "data-complete" in path.name):
            raise OSError("injected failure")
        return original(path, raw, guard)
    monkeypatch.setattr(helper, "exclusive", fail)
    if where == "fsync":
        fsync = helper.os.fsync
        def fail_sync(fd):
            leaf = case.target / list(case.originals)[1]
            if leaf.exists() and leaf.stat().st_ino == os.fstat(fd).st_ino:
                raise OSError("injected fsync")
            return fsync(fd)
        monkeypatch.setattr(helper.os, "fsync", fail_sync)
    with pytest.raises(OSError):
        run(case)
    assert not (case.workspace / "locks/edgemech.lock").exists()
    assert not (Path(planned["attempt"]) / "data-complete.json").exists()
    assert (case.target / next(iter(case.originals))).read_bytes() == next(iter(case.originals.values()))
    with pytest.raises(ValueError, match="exists"):
        run(case)


def test_failed_release_cannot_be_reported_as_success(case, monkeypatch):
    planned = freeze(case)
    monkeypatch.setattr(helper.LockManager, "_release_owned_lock", lambda *a: False)
    with pytest.raises(ValueError, match="release unproved"):
        run(case)
    assert (case.workspace / "locks/edgemech.lock").exists()
    assert (Path(planned["attempt"]) / "data-complete.json").exists()


def test_replacement_token_is_preserved_and_no_later_member_written(case, monkeypatch):
    freeze(case)
    original = helper.exclusive
    replacement = None
    def replace_after_first(path, raw, guard):
        nonlocal replacement
        original(path, raw, guard)
        if path.name == "a.json":
            lock = case.workspace / "locks/edgemech.lock"
            value = yaml.safe_load(lock.read_bytes())
            value["lease_token"] = "separate-replacement"
            replacement = yaml.safe_dump(value).encode()
            lock.write_bytes(replacement)
    monkeypatch.setattr(helper, "exclusive", replace_after_first)
    with pytest.raises(ValueError, match="replaced"):
        run(case)
    assert (case.workspace / "locks/edgemech.lock").read_bytes() == replacement
    assert not (case.target / list(case.originals)[1]).exists()


def test_short_captured_expiry_refuses_before_attempt(case):
    planned = freeze(case)
    case.args.lease_seconds = 5
    with pytest.raises(ValueError, match="reserve"):
        run(case)
    assert not Path(planned["attempt"]).exists()
    assert not (case.workspace / "locks/edgemech.lock").exists()


def test_outer_receipt_reserve_is_part_of_expiry_gate(case):
    freeze(case)
    case.args.receipt_seconds = 60
    with pytest.raises(ValueError, match="outer receipt/recovery"):
        run(case)
    assert not (case.target / ".temp/retained").exists()


def test_clock_divergence_blocks_next_mutation(case, monkeypatch):
    freeze(case)
    original = helper.LeaseGuard.check
    calls = 0
    def drift(guard):
        nonlocal calls
        calls += 1
        if calls == 3:
            guard.wall -= 10
        return original(guard)
    monkeypatch.setattr(helper.LeaseGuard, "check", drift)
    with pytest.raises(ValueError, match="divergence"):
        run(case)
    assert not (case.target / ".temp/retained").exists()


def test_timer_refuses_existing_control_and_preserves_handlers():
    prior = {sig: signal.getsignal(sig) for sig in helper.SIGNALS}
    signal.setitimer(signal.ITIMER_REAL, 30)
    try:
        with pytest.raises(ValueError, match="Existing"):
            with helper.Budget(1):
                pass
        assert signal.getitimer(signal.ITIMER_REAL)[0] > 25
        assert {sig: signal.getsignal(sig) for sig in helper.SIGNALS} == prior
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def test_actual_timer_latches_cancellation_and_restores_control():
    prior = {sig: signal.getsignal(sig) for sig in helper.SIGNALS}
    started = time.monotonic()
    with pytest.raises(helper.Cancelled):
        with helper.Budget(0.05) as budget:
            try:
                time.sleep(1)
            except helper.Cancelled:
                os.kill(os.getpid(), signal.SIGTERM)  # Must not break cleanup again.
                budget.check()  # Cancellation stays terminal even after catch.
    assert time.monotonic() - started < 0.5
    assert budget.cancelled == f"signal:{signal.SIGALRM}"
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    assert {sig: signal.getsignal(sig) for sig in helper.SIGNALS} == prior


def test_early_cancellation_is_latched_even_before_time_budget_expires():
    with pytest.raises(helper.Cancelled):
        with helper.Budget(5) as budget:
            try:
                os.kill(os.getpid(), signal.SIGTERM)
            except helper.Cancelled:
                budget.check()


def test_timer_interrupts_actual_lock_acquisition_without_starting_writer(case):
    locks = case.workspace / "locks"
    manager = helper.LockManager({"locks_dir": locks, "my_id": "blocked-acquisition"})
    with (locks / ".lock-hierarchy.guard").open("a+") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX)
        with pytest.raises(helper.Cancelled):
            with helper.Budget(0.1):
                with manager.lock("edgemech", "never-started", timeout=90):
                    pytest.fail("Lease entered despite blocked hierarchy guard")
    assert not (locks / "edgemech.lock").exists()


def test_deadline_during_release_is_failure_and_keeps_token(case, monkeypatch):
    freeze(case)
    original = helper.publish
    blocker = None
    def block_after_marker(path, value, guard):
        nonlocal blocker
        original(path, value, guard)
        if path.name == "data-complete.json":
            blocker = (case.workspace / "locks/.edgemech.lock.guard").open("a+")
            fcntl.flock(blocker.fileno(), fcntl.LOCK_EX)
            signal.setitimer(signal.ITIMER_REAL, 0.1)
    monkeypatch.setattr(helper, "publish", block_after_marker)
    try:
        with pytest.raises(helper.Cancelled):
            run(case)
        assert (case.workspace / "locks/edgemech.lock").exists()
        assert (case.target / ".temp" / case.args.attempt / "data-complete.json").exists()
    finally:
        if blocker is not None:
            blocker.close()


def probe(case, scenario, *, supervisor=False):
    freeze(case)
    case.args.seconds = 6 if scenario in {"stall", "cancel"} else 15
    config = case.root / "probe.json"
    config.write_bytes(helper.encoded({key: str(value) if isinstance(value, Path) else value
                                      for key, value in vars(case.args).items()}))
    command = [sys.executable, "-B", str(PROBE), "--fixture", str(config),
               "--helper", str(SOURCE), "--scenario", scenario]
    if supervisor:
        command.append("--supervisor")
    return subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, bufsize=1, start_new_session=True)


def until(process, prefix, timeout=20):
    end, lines = time.monotonic() + timeout, []
    while time.monotonic() < end:
        ready, _, _ = select.select([process.stdout], [], [], max(0, end - time.monotonic()))
        if not ready:
            break
        line = b""
        while not line.endswith(b"\n"):
            byte = os.read(process.stdout.fileno(), 1)
            if not byte:
                break
            line += byte
        line = line.decode()
        if not line:
            break
        lines.append(line)
        if line.startswith(prefix):
            return line, "".join(lines)
    raise AssertionError("Missing observation: " + prefix + "\n" + "".join(lines))


def test_real_process_deadline_closes_open_writer_before_context_release(case):
    process = probe(case, "stall")
    try:
        _, before = until(process, "OWNED_WRITE_ACTIVE=")
        out, err = process.communicate(timeout=15)
        assert process.returncode == 124, (before + out, err)
        assert "RELEASE_WITHOUT_WRITER_HANDLES" in out
        assert not (case.workspace / "locks/edgemech.lock").exists()
        assert not (case.target / ".temp" / case.args.attempt / "data-complete.json").exists()
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def test_stdin_eof_does_not_release_active_sole_writer(case):
    scenario = os.environ.get("EDGE_RETAINED_EOF_VARIANT", "eof")
    process = probe(case, scenario)
    try:
        until(process, "OWNED_WRITE_ACTIVE=")
        process.stdin.close()
        process.stdin = None
        time.sleep(0.15)
        assert process.poll() is None
        assert (case.workspace / "locks/edgemech.lock").exists(), "Active writer lost lease on EOF"
        out, err = process.communicate(timeout=20)
        assert process.returncode == 0, (out, err)
        assert "copied_read_back_released" in out
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def test_outer_parent_loss_does_not_close_the_child_writer_lease(case):
    process = probe(case, "eof", supervisor=True)
    child = None
    try:
        line, _ = until(process, "CHILD_PID=")
        child = int(line.partition("=")[2])
        line, _ = until(process, "OWNED_WRITE_ACTIVE=")
        assert int(line.partition("=")[2]) == child
        process.kill()  # Only the owned synthetic observer, not its lease-owning child.
        process.wait(timeout=3)
        current = yaml.safe_load((case.workspace / "locks/edgemech.lock").read_bytes())
        assert current["pid"] == child
        out, err = process.communicate(timeout=20)
        assert "copied_read_back_released" in out, (out, err)
        assert "RELEASE_WITHOUT_WRITER_HANDLES" in out
        assert not (case.workspace / "locks/edgemech.lock").exists()
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        if process.poll() is None:
            process.wait()


def test_repeated_signal_cannot_interrupt_open_handle_cleanup(case):
    process = probe(case, "cancel")
    try:
        until(process, "OWNED_WRITE_ACTIVE=")
        process.send_signal(signal.SIGTERM)
        _, before = until(process, "RELEASE_BEFORE_SECOND_SIGNAL")
        process.send_signal(signal.SIGTERM)
        out, err = process.communicate(timeout=10)
        assert process.returncode == 124, (before + out, err)
        assert "RELEASE_WITHOUT_WRITER_HANDLES" in before
        assert not (case.workspace / "locks/edgemech.lock").exists()
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


@pytest.mark.parametrize("scenario,expected", [
    ("terminal-success", 0), ("terminal-slow", 124),
    ("terminal-blocked-output", 124), ("terminal-blocked-error", 1),
], ids=["timely", "slow", "stdout-backpressure", "stderr-backpressure"])
def test_main_terminal_channels_are_bounded_without_buffered_shutdown(case, scenario, expected):
    process = probe(case, scenario)
    try:
        # Deliberately do not drain pipes before exit: stdout/stderr backpressure
        # must not disable the timer or keep the interpreter flushing on shutdown.
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            pytest.fail("Terminal channel did not exit within bounded test allowance")
        out, err = process.communicate(timeout=2)
        assert process.returncode == expected, (out, err)
        if scenario == "terminal-success":
            assert json.loads(out) == {"synthetic_terminal": True}
        assert not (case.workspace / "locks").exists()
        assert not (case.target / ".temp/retained").exists()
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def test_cli_plan_and_apply_with_exact_frozen_plan(case):
    freeze(case)
    command = [sys.executable, "-B", str(SOURCE), "--manifest", str(case.args.manifest),
               "--manifest-sha256", case.args.manifest_sha256, "--owned-root", str(case.owner),
               "--claw", str(case.args.claw), "--attempt", case.args.attempt, "--seconds", "30"]
    dry = subprocess.run(command, capture_output=True, timeout=40)
    assert dry.returncode == 0, dry.stderr
    assert json.loads(dry.stdout) == json.loads(case.args.plan.read_bytes())
    real = subprocess.run(command + ["--apply", "--plan", str(case.args.plan), "--plan-sha256",
                          case.args.plan_sha256, "--lease-seconds", "90", "--recovery-seconds", "5",
                          "--receipt-seconds", "3", "--clock-tolerance", "0.2", "--recovery-owner",
                          "synthetic-owner", "--outer-deadline-monotonic-ns",
                          str(time.monotonic_ns() + 40_000_000_000)], capture_output=True, timeout=40)
    assert real.returncode == 0, (real.stdout, real.stderr)
    assert json.loads(real.stdout)["captured_token_removed"]
