#!/usr/bin/env python3
"""Stage exact retained science inputs with one synchronous lease-owning writer.

Purpose: METHOD-LIFETIME-079-001/M80-C1..C6, issues220/228. Method lineage
2026-11-29; current prospective implementation2026-11-30 UTC.
Inputs: hash-bound private semantic manifest, frozen dry-run plan, explicit owned
roots, configured CLAW lock workspace, and reviewed timing/recovery parameters.
Outputs: exclusive private copies/attempt evidence and a separate terminal result.
No shell/utility writer, stdin control, detached work, provider, compiler, SAVE,
scoring or scientific approval. Original487 argv and old executed sources remain
historical evidence. No live use before exact source/test/data/argv review.

Path/read/exclusive-write contracts derive from clone-intake47377999 and census.
This is a cooperating local-filesystem contract, not hostile-swap protection or
hard real-time scheduling. Suspension, uninterruptible storage and host failure
can defeat timing; an unproved outcome requires owned recovery before expiry.
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import os
import re
import select
import signal
import stat
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import yaml
from kg_microbe_fleet import UniqueKeySafeLoader, load_fleet_manifest
from plugins.lock_manager import LockManager, check_lock_setup
from plugins.repository_settings import RepositorySettings, merged_repository_environment

from edgemech.census import _json, _read_handle

SCHEMA = "edgemech-retained-science-input-intake/v1"
PLAN_SCHEMA = "edgemech-retained-science-input-plan/v1"
ORIGIN = "https://github.com/CultureBotAI/EdgeMech.git"
MAX_FILE = 64 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
CHUNK = 64 * 1024
SIGNALS = (signal.SIGALRM, signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


def require(value, reason):
    if not value:
        raise ValueError(reason)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


class Cancelled(BaseException):
    """Terminal cancellation cannot be swallowed by an ordinary retry handler."""


class Budget:
    def __init__(self, seconds):
        require(type(seconds) in (int, float) and math.isfinite(seconds)
                and 0 < seconds <= 300, "Invalid child budget")
        self.seconds = seconds
        self.cancelled = None

    def cancel(self, signum, frame):
        if self.cancelled is None:
            self.cancelled = f"signal:{signum}"
            raise Cancelled(self.cancelled)
        # Repeated ordinary signals must not interrupt descriptor/context unwind.

    def check(self):
        if self.cancelled is not None:
            raise Cancelled(self.cancelled)
        if time.monotonic() >= self.deadline:
            self.cancelled = "deadline"
            raise Cancelled(self.cancelled)
        return self.deadline - time.monotonic()

    def __enter__(self):
        require(os.name == "posix" and threading.current_thread() is threading.main_thread(),
                "Main-thread POSIX timer required")
        require(signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0),
                "Existing real timer refused")
        self.previous = {sig: signal.getsignal(sig) for sig in SIGNALS}
        self.started = time.monotonic()
        self.deadline = self.started + self.seconds
        try:
            for sig in SIGNALS:
                signal.signal(sig, self.cancel)
            signal.setitimer(signal.ITIMER_REAL, self.seconds)
        except BaseException:
            signal.setitimer(signal.ITIMER_REAL, 0)
            for sig, handler in self.previous.items():
                signal.signal(sig, handler)
            raise
        return self

    def __exit__(self, kind, error, traceback):
        signal.setitimer(signal.ITIMER_REAL, 0)
        for sig, handler in self.previous.items():
            signal.signal(sig, handler)
        if kind is None:
            self.check()


@contextmanager
def descriptor(path, flags, mode=0o600):
    """Mask cancellation only across descriptor acquisition/close, never I/O."""
    fd = None
    try:
        prior = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            fd = os.open(path, flags | os.O_NOFOLLOW | os.O_CLOEXEC, mode)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, prior)
        yield fd
    finally:
        if fd is not None:
            prior = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
            try:
                os.close(fd)
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, prior)


def relative(value):
    require(type(value) is str and value and not any(c in value for c in "\x00\n\r\t\\"),
            "Invalid relative path")
    path = Path(value)
    require(not path.is_absolute() and str(path) == value
            and all(p not in {".", "..", ".git"} for p in path.parts), "Unsafe path")
    return path


def directory(value):
    path = Path(value)
    require(path.is_absolute() and ".." not in path.parts, "Absolute directory required")
    for part in (path, *path.parents):
        require(stat.S_ISDIR(part.lstat().st_mode), "Non-directory ancestor")
    require(path.stat().st_uid == os.getuid(), "Unowned directory")
    return path


def confined(root, name, *, missing=False):
    path = root / relative(name)
    for part in reversed((path, *path.parents)):
        if not part.is_relative_to(root):
            continue
        try:
            info = part.lstat()
        except FileNotFoundError:
            require(missing, "Missing path")
            continue
        require(info.st_uid == os.getuid(), "Unowned path")
        require(stat.S_ISREG(info.st_mode) if part == path else stat.S_ISDIR(info.st_mode),
                "Nonregular leaf or ancestor")
    return path


def identity(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            stat.S_IMODE(info.st_mode), info.st_uid]


def read(path, guard, *, sha=None, size=None, owned=True, mode=None):
    guard()
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 <= before.st_size <= MAX_FILE,
            "Expected bounded regular input")
    require(not owned or before.st_uid == os.getuid(), "Unowned input")
    require(mode is None or stat.S_IMODE(before.st_mode) == mode, "Input mode changed")
    chunks = []
    total = 0
    with _read_handle(path) as stream:
        require(identity(os.fstat(stream.fileno())) == identity(before),
                "Input identity changed before open")
        while True:
            guard()
            chunk = stream.read(min(CHUNK, MAX_FILE + 1 - total))
            guard()
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            require(total <= MAX_FILE, "Input exceeds size bound")
    require(identity(path.lstat()) == identity(before), "Input identity changed during read")
    raw = b"".join(chunks)
    require(size is None or size == len(raw), "Input size changed")
    require(sha is None or digest(raw) == sha, "Input hash changed")
    return raw


def flush_directory(path, guard):
    guard()
    with descriptor(path, os.O_RDONLY | os.O_DIRECTORY) as fd:
        os.fsync(fd)
    guard()


def exclusive(path, raw, guard):
    guard()
    with descriptor(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL) as fd:
        cursor = 0
        while cursor < len(raw):
            guard()
            count = os.write(fd, raw[cursor:cursor + CHUNK])
            require(count > 0, "Short write made no progress")
            cursor += count
            guard()
        os.fchmod(fd, 0o400)
        guard()
        os.fsync(fd)
        guard()
    flush_directory(path.parent, guard)
    read(path, guard, sha=digest(raw), size=len(raw), mode=0o400)


def publish(path, value, guard):
    raw = encoded(value)
    pending = path.with_name("." + path.name + ".pending")
    exclusive(pending, raw, guard)
    guard()
    os.link(pending, path, follow_symlinks=False)
    flush_directory(path.parent, guard)
    read(path, guard, sha=digest(raw), size=len(raw), mode=0o400)
    # Retain the pending hardlink too; never clean a partial or successful attempt.


def git(root, budget, *args):
    budget.check()
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    result = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
                             "-C", str(root), *args], env=env, check=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=min(20, budget.check()))
    budget.check()
    return result.stdout


def checkout(pin, budget, *, owner=False):
    require(set(pin) == ({"root", "head", "staged_diff_sha256"} if owner
                        else {"root", "head", "tree", "branch"}), "Invalid checkout pin")
    root = directory(pin["root"])
    require(type(pin["head"]) is str and COMMIT.fullmatch(pin["head"]), "Exact HEAD required")
    require(git(root, budget, "remote", "get-url", "origin").decode().strip() == ORIGIN,
            "Origin differs")
    require(git(root, budget, "rev-parse", "HEAD").decode().strip() == pin["head"], "HEAD changed")
    require(all(row.startswith(b"H ") for row in git(root, budget, "ls-files", "-v").splitlines()),
            "Hidden/unmerged index entry")
    if owner:
        require(digest(git(root, budget, "diff", "--cached", "--binary"))
                == pin["staged_diff_sha256"], "Owner staged state changed")
    else:
        require(type(pin["branch"]) is str and bool(pin["branch"])
                and pin["branch"] not in {"main", "master"}
                and git(root, budget, "branch", "--show-current").decode().strip() == pin["branch"],
                "Feature branch changed")
        require(git(root, budget, "symbolic-ref", "--quiet", "HEAD").decode().strip()
                == "refs/heads/" + pin["branch"], "Attached feature branch required")
        require(git(root, budget, "rev-parse", "HEAD^{tree}").decode().strip() == pin["tree"],
                "Tree changed")
        require(not git(root, budget, "status", "--porcelain", "--untracked-files=all").strip(),
                "Checkout is not clean")
    return root


def canonical(root, budget):
    rows = {}
    for entry in git(root, budget, "ls-tree", "-rz", "HEAD", "--", "reviews/structured").split(b"\0"):
        if not entry:
            continue
        meta, raw_name = entry.split(b"\t", 1)
        mode, kind, blob = meta.decode().split()
        name = str(relative(raw_name.decode()))
        require(mode == "100644" and kind == "blob", "Unexpected canonical entry")
        raw = read(confined(root, name), budget.check)
        require(git(root, budget, "cat-file", "blob", blob) == raw, "Canonical bytes changed")
        rows[name] = digest(raw)
    actual = set()
    prefix = root / "reviews/structured"
    if prefix.exists():
        directory(prefix)
        for path in prefix.rglob("*"):  # Deliberately includes ignored and hidden files.
            budget.check()
            mode = path.lstat().st_mode
            require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), "Nonregular canonical member")
            if stat.S_ISREG(mode):
                actual.add(str(path.relative_to(root)))
    require(actual == set(rows), "Canonical disk membership differs from actual HEAD")
    return rows


def runtime(budget):
    paths = {"producer": Path(__file__).resolve(), "python": Path(sys.executable).resolve(),
             "census": Path(inspect.getsourcefile(_read_handle)).resolve(),
             "lock_manager": Path(inspect.getsourcefile(LockManager)).resolve(),
             "repository_settings": Path(inspect.getsourcefile(RepositorySettings)).resolve(),
             "fleet": Path(inspect.getsourcefile(load_fleet_manifest)).resolve()}
    return {"python_version": sys.version,
            "files": {key: {"path": str(path), "sha256": digest(read(path, budget.check, owned=False))}
                      for key, path in paths.items()}}


def configuration(claw, destination):
    claw = directory(claw)
    env = merged_repository_environment(claw / ".env")
    workspace = directory(env.get("OPENCLAW_WORKSPACE", ""))
    fleet = load_fleet_manifest()
    env[fleet.mechs["edgemech"].environment_variable] = str(destination)
    target = RepositorySettings.from_environment(environ=env, manifest=fleet).get_target("edgemech")
    require(target.path == destination, "Configured operative target differs")
    target.open()  # Maintained repository identity validation, repeated while held.
    locks = workspace / "locks"
    check_lock_setup({"locks_dir": locks}, "edgemech")
    return locks


def manifest(args, budget):
    raw = read(args.manifest, budget.check, sha=args.manifest_sha256)
    value = _json(raw)
    return validate_manifest(value, args, budget)


def validate_manifest(value, args, budget):
    require(type(value) is dict and set(value) == {
        "schema", "owner", "source", "destination", "directories", "members",
        "historical_proposal_sha256", "historical_commands_sha256"} and value["schema"] == SCHEMA,
        "Invalid semantic manifest")
    for key in ("historical_proposal_sha256", "historical_commands_sha256"):
        require(type(value[key]) is str and SHA.fullmatch(value[key]), "Historical pin required")
    owner = checkout(value["owner"], budget, owner=True)
    require(owner == directory(args.owned_root), "Explicit owner differs")
    source = checkout(value["source"], budget)
    target = checkout(value["destination"], budget)
    require(source != target and all(p.is_relative_to(owner / ".temp/restart-20261120")
                                    for p in (source, target)), "Copy roots outside owner scope")
    directories = value["directories"]
    require(type(directories) is list and 1 <= len(directories) <= 64, "Invalid directory count")
    require(all(type(p) is str for p in directories) and len(set(directories)) == len(directories),
            "Duplicate or invalid directory")
    dirs = {relative(p) for p in directories}
    require(all(len(p.parts) >= 2 and p.parts[0] == ".temp" for p in dirs), "Private roots required")
    require(all(p.parent == Path(".temp") or p.parent in dirs for p in dirs),
            "Missing admitted parent")
    members = value["members"]
    require(type(members) is list and 1 <= len(members) <= 512, "Invalid member count")
    seen, total = set(), 0
    for row in members:
        require(type(row) is dict and set(row) == {"path", "sha256", "bytes"}, "Invalid member")
        name = relative(row["path"])
        require(name.parent in dirs and name not in dirs and str(name) not in seen,
                "Duplicate or unconfined member")
        seen.add(str(name))
        require(type(row["sha256"]) is str and SHA.fullmatch(row["sha256"]), "Invalid member hash")
        require(type(row["bytes"]) is int and 0 <= row["bytes"] <= MAX_FILE, "Invalid member size")
        total += row["bytes"]
    require(total <= MAX_TOTAL, "Total size exceeds bound")
    required_dirs = {p for row in members for p in relative(row["path"]).parents
                     if p != Path(".") and p != Path(".temp")}
    require(required_dirs == dirs, "Unused or missing admitted directory")
    require(re.fullmatch(r"retained-input-intake-[a-z0-9-]{1,64}", args.attempt),
            "Unique attempt basename required")
    require(Path(".temp") / args.attempt not in dirs, "Attempt overlaps data")
    for root in (source, target):
        require(stat.S_IMODE(directory(root / ".temp").stat().st_mode) == 0o700,
                "Private .temp parent must be0700")
    return value, source, target


def derive_manifest(args, budget):
    """Read-only translation of the exact old proposal/argv sets; execute none."""
    require(all(type(value) is str and SHA.fullmatch(value) for value in (
        args.source_proposal_sha256, args.utility_manifest_sha256)), "Exact historical hashes required")
    proposal = _json(read(args.source_proposal, budget.check, sha=args.source_proposal_sha256))
    utilities = _json(read(args.utility_manifest, budget.check, sha=args.utility_manifest_sha256))
    require(type(proposal) is dict and type(utilities) is dict
            and utilities.get("schema") == "coordinator-private-native-utility-input-intake/v1",
            "Invalid historical proposal inputs")
    old = proposal.get("bounded_input_intake")
    require(type(old) is dict and type(old.get("pins")) is dict and old["pins"],
            "Exact retained input pins required")
    pins = old["pins"]
    require(type(old.get("count")) is int and old["count"] == len(pins)
            and 1 <= len(pins) <= 512, "Historical count differs")
    for name, sha in pins.items():
        relative(name)
        require(type(sha) is str and SHA.fullmatch(sha), "Invalid retained pin")
    owner = checkout(utilities["owner"], budget, owner=True)
    require(owner == directory(args.owned_root), "Explicit owner differs")
    roots = {}
    for role in ("source", "destination"):
        root = directory(utilities[role]["root"])
        require(str(root) == old[role + "_root"], "Historical root bindings differ")
        require(root.is_relative_to(owner / ".temp/restart-20261120"), "Historical root outside owner")
        roots[role] = {"root": str(root), "head": utilities[role]["head"],
                       "tree": git(root, budget, "rev-parse", "HEAD^{tree}").decode().strip(),
                       "branch": git(root, budget, "branch", "--show-current").decode().strip()}
        checkout(roots[role], budget)
    source, target = (Path(roots[role]["root"]) for role in ("source", "destination"))
    commands = utilities["exact_utility_commands"]
    require(type(commands) is list and 1 <= len(commands) <= 1100
            and all(type(row) is dict for row in commands), "Invalid command list")
    directories, members, copied = [], [], set()
    cursor = 0
    while cursor < len(commands) and commands[cursor].get("operation") == "mkdir":
        row = commands[cursor]
        require(set(row) == {"operation", "argv"} and type(row["argv"]) is list
                and len(row["argv"]) == 4 and all(type(a) is str for a in row["argv"])
                and row["argv"][:3] == ["/bin/mkdir", "-m", "700"],
                "Historical mkdir differs")
        name = str(Path(row["argv"][3]).relative_to(target))
        relative(name)
        require(row["argv"][3] == str(target / name), "Noncanonical historical directory")
        directories.append(name)
        cursor += 1
    total = 0
    while cursor < len(commands) and commands[cursor].get("operation") == "copy_no_clobber":
        copy_row = commands[cursor]
        require(set(copy_row) == {"operation", "argv", "expected_sha256"},
                "Expected reviewed copy operation")
        argv = copy_row["argv"]
        require(type(argv) is list and len(argv) == 4 and all(type(a) is str for a in argv)
                and argv[:2] == ["/bin/cp", "-n"],
                "Historical copy argv differs")
        name = str(Path(argv[2]).relative_to(source))
        relative(name)
        require(argv[2:] == [str(source / name), str(target / name)]
                and name in pins and name not in copied, "Historical copy binding differs")
        require(copy_row["expected_sha256"] == pins[name], "Historical copy hash differs")
        raw = read(confined(source, name), budget.check, sha=pins[name], mode=0o400)
        total += len(raw)
        require(total <= MAX_TOTAL, "Total size exceeds bound")
        members.append({"path": name, "sha256": pins[name], "bytes": len(raw)})
        copied.add(name)
        cursor += 1
    for member in members:
        require(cursor < len(commands) and commands[cursor] == {
            "operation": "chmod_exact_private_leaf",
            "argv": ["/bin/chmod", "400", str(target / member["path"])],
            "expected_sha256": member["sha256"]}, "Historical mode argv differs")
        cursor += 1
    require(commands[cursor:] == [{"operation": "flush", "argv": ["/bin/sync"]}],
            "Unexpected trailing historical operation")
    require(copied == set(pins), "Historical path sets differ")
    counts = utilities["expected_new_members"]
    require(type(counts) is dict and type(counts.get("files")) is int
            and type(counts.get("directories")) is int and counts["files"] == len(members)
            and counts["directories"] == len(directories),
            "Historical member counts differ")
    value = {"schema": SCHEMA, "owner": utilities["owner"], **roots,
             "directories": directories, "members": members,
             "historical_proposal_sha256": args.source_proposal_sha256,
             "historical_commands_sha256": args.utility_manifest_sha256}
    validate_manifest(value, args, budget)
    configuration(args.claw, target)
    for name in [*directories, *(row["path"] for row in members)]:
        require(not os.path.lexists(target / name), "Historical target already exists")
    # This is a fresh metadata draft, not current exhaustive-baseline or live-copy evidence.
    return value


def plan(args, budget, *, persisted=False):
    value, source, target = manifest(args, budget)
    locks = configuration(args.claw, target)
    observations = []
    for row in value["members"]:
        src = confined(source, row["path"])
        read(src, budget.check, sha=row["sha256"], size=row["bytes"], mode=0o400)
        observations.append({**row, "source_identity": identity(src.stat())})
        dst = confined(target, row["path"], missing=not persisted)
        if persisted:
            read(dst, budget.check, sha=row["sha256"], size=row["bytes"], mode=0o400)
        else:
            require(not os.path.lexists(dst), "Destination exists; preserve and inspect")
    dirs = sorted(value["directories"], key=lambda p: (len(Path(p).parts), p))
    for name in dirs:
        path = target / name
        if persisted:
            require(stat.S_IMODE(directory(path).stat().st_mode) == 0o700, "Directory mode differs")
        else:
            require(not os.path.lexists(path), "Destination directory exists")
    if not persisted:
        require(not os.path.lexists(target / ".temp" / args.attempt), "Attempt already exists")
    else:
        expected = set(dirs) | {row["path"] for row in value["members"]}
        observed = set()
        for name in dirs:
            if Path(name).parent != Path(".temp"):
                continue
            base = target / name
            observed.add(name)
            for path in base.rglob("*"):  # Includes ignored/private/hidden entries.
                budget.check()
                rel = str(path.relative_to(target))
                require(rel in expected, "Unexpected persisted member")
                observed.add(rel)
        require(observed == expected, "Persisted membership differs")
    return {"schema": PLAN_SCHEMA, "manifest_sha256": args.manifest_sha256,
            "manifest": value, "observations": observations, "ordered_directories": dirs,
            "owner_observation": {
                "branch": git(Path(value["owner"]["root"]), budget,
                              "branch", "--show-current").decode().strip(),
                "status_sha256": digest(git(Path(value["owner"]["root"]), budget,
                                             "status", "--porcelain", "--untracked-files=all")),
                "unstaged_diff_sha256": digest(git(Path(value["owner"]["root"]), budget,
                                                    "diff", "--binary"))},
            "locks_dir": str(locks), "attempt": str(target / ".temp" / args.attempt),
            "canonical_source": canonical(source, budget),
            "canonical_destination": canonical(target, budget), "runtime": runtime(budget),
            "scientific_authorization": False, "production_coverage": 0}


def lease_data(path, budget):
    raw = read(path, budget.check)
    require(len(raw) <= 65536, "Lease too large")
    value = yaml.load(raw, Loader=UniqueKeySafeLoader)
    require(type(value) is dict, "Malformed lease")
    return value


class LeaseGuard:
    def __init__(self, manager, budget, args):
        self.budget, self.args = budget, args
        self.path = manager.locks_dir / "edgemech.lock"
        self.captured = lease_data(self.path, budget)
        with manager._leases_guard:  # Exact pinned maintained implementation contract.
            token = manager._leases.get("edgemech")
        require(token and self.captured.get("lease_token") == token
                and self.captured.get("pid") == os.getpid()
                and self.captured.get("locked_by") == manager.my_id, "Captured lease differs")
        before = time.monotonic()
        self.wall = time.time()
        self.mono = time.monotonic()
        require(self.mono - before <= args.clock_tolerance, "Clock sample uncertainty too large")
        locked = datetime.fromisoformat(self.captured["locked_at"])
        expires = datetime.fromisoformat(self.captured["expires_at"])
        require(locked.tzinfo is not None and expires.tzinfo is not None, "Aware lease times required")
        require(abs((expires - locked).total_seconds() - args.lease_seconds) < 0.01,
                "Lease duration differs from explicit request")
        self.expiry = before + expires.timestamp() - self.wall - args.clock_tolerance
        require(self.expiry > self.mono + budget.seconds + args.recovery_seconds,
                "Captured lease lacks full child/recovery reserve")
        require(args.outer_deadline_monotonic_ns / 1e9 >= budget.deadline + 3,
                "Outer deadline lacks child/cleanup allowance")
        require(self.expiry > args.outer_deadline_monotonic_ns / 1e9
                + args.receipt_seconds + args.recovery_seconds, "Insufficient outer receipt/recovery reserve")
        self.check()

    def check(self):
        self.budget.check()
        mono, wall = time.monotonic(), time.time()
        require(abs((wall - self.wall) - (mono - self.mono)) <= self.args.clock_tolerance,
                "Wall/monotonic divergence")
        require(mono + self.args.recovery_seconds < self.expiry, "Lease recovery margin exhausted")
        require(lease_data(self.path, self.budget) == self.captured, "Lease removed or replaced")

    def released(self):
        self.budget.check()
        require(not os.path.lexists(self.path),
                "Lease release unproved; retained or replacement token preserved")


def timings(args):
    for key, low, high in (("lease_seconds", 1, 900), ("recovery_seconds", 1, 300),
                           ("receipt_seconds", 1, 60), ("clock_tolerance", 0.001, 2)):
        value = getattr(args, key)
        require(type(value) in (int, float) and math.isfinite(value) and low <= value <= high,
                "Invalid timing argument: " + key)
    require(type(args.outer_deadline_monotonic_ns) is int
            and 0 < args.outer_deadline_monotonic_ns < 2**63, "Absolute outer deadline required")
    require(type(args.recovery_owner) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",
                                                            args.recovery_owner),
            "Explicit recovery owner pseudonym required")


def apply(args, budget):
    timings(args)
    expected = _json(read(args.plan, budget.check, sha=args.plan_sha256))
    before = plan(args, budget)
    require(before == expected, "Frozen plan changed")
    manager = LockManager({"locks_dir": Path(before["locks_dir"]),
                           "my_id": "retained-input-" + uuid.uuid4().hex})
    guard, attempt, completed, attempting = None, None, [], None
    started = utc()
    with manager.lock("edgemech", "stage-retained-science-inputs", timeout=args.lease_seconds):
        guard = LeaseGuard(manager, budget, args)
        require(plan(args, budget) == before, "Owner/input state changed while acquiring lease")
        target, source = (Path(before["manifest"][key]["root"]) for key in ("destination", "source"))
        attempt = Path(before["attempt"])
        guard.check()
        attempt.mkdir(mode=0o700)
        try:
            flush_directory(attempt.parent, guard.check)
            publish(attempt / "invocation.json", {
                "started_at_utc": started, "pid": os.getpid(), "pgid": os.getpgrp(),
                "manifest_sha256": args.manifest_sha256, "plan_sha256": args.plan_sha256,
                "captured_lease": guard.captured, "child_deadline_monotonic": budget.deadline,
                "outer_deadline_monotonic_ns": args.outer_deadline_monotonic_ns,
                "conservative_expiry_monotonic": guard.expiry,
                "recovery_owner": args.recovery_owner, "recovery_seconds": args.recovery_seconds,
                "outer_receipt_seconds": args.receipt_seconds, "clock_tolerance": args.clock_tolerance,
                "writer_topology": "one_process_synchronous_no_writer_descendants",
                "hard_real_time": False}, guard.check)
            for name in before["ordered_directories"]:
                attempting = {"mkdir": name}
                guard.check()
                (target / name).mkdir(mode=0o700)
                flush_directory((target / name).parent, guard.check)
            for row in before["manifest"]["members"]:
                attempting = {"copy": row["path"]}
                raw = read(confined(source, row["path"]), guard.check,
                           sha=row["sha256"], size=row["bytes"], mode=0o400)
                exclusive(confined(target, row["path"], missing=True), raw, guard.check)
                completed.append(row["path"])
            require(plan(args, budget, persisted=True) == before, "Final owner/input/readback changed")
            guard.check()
            publish(attempt / "data-complete.json", {
                "status": "copied_read_back_release_not_yet_proven", "completed": completed,
                "manifest_sha256": args.manifest_sha256, "plan_sha256": args.plan_sha256,
                "finished_copy_at_utc": utc(), "scientific_authorization": False}, guard.check)
        except BaseException as error:
            if budget.cancelled is None:
                try:
                    publish(attempt / "failure.json", {
                        "status": "failed_partial_preserved", "error_type": type(error).__name__,
                        "attempting": attempting, "completed": completed,
                        "retry_authorized": False, "finished_at_utc": utc()}, guard.check)
                except (Exception, Cancelled):
                    pass  # Outer actual failure remains nonzero; pending evidence is preserved.
            raise
    # No destination or private receipt writes occur beyond this point.
    guard.released()
    budget.check()
    return {"status": "copied_read_back_released", "attempt": str(attempt),
            "completed_members": len(completed), "actual_pid": os.getpid(),
            "finished_at_utc": utc(), "captured_token_removed": True,
            "scientific_authorization": False, "production_coverage": 0}


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    for name in ("owned-root", "claw"):
        result.add_argument("--" + name, type=Path, required=True)
    result.add_argument("--manifest", type=Path)
    result.add_argument("--manifest-sha256")
    result.add_argument("--attempt", required=True)
    result.add_argument("--apply", action="store_true")
    result.add_argument("--derive-manifest", action="store_true")
    result.add_argument("--source-proposal", type=Path)
    result.add_argument("--source-proposal-sha256")
    result.add_argument("--utility-manifest", type=Path)
    result.add_argument("--utility-manifest-sha256")
    result.add_argument("--plan", type=Path)
    result.add_argument("--plan-sha256")
    result.add_argument("--seconds", type=float, default=300)
    result.add_argument("--lease-seconds", type=float, default=900)
    result.add_argument("--recovery-seconds", type=float, default=120)
    result.add_argument("--receipt-seconds", type=float, default=30)
    result.add_argument("--clock-tolerance", type=float, default=2)
    result.add_argument("--outer-deadline-monotonic-ns", type=int)
    result.add_argument("--recovery-owner")
    return result


@contextmanager
def nonblocking(fd):
    """Borrow a terminal descriptor without leaving its blocking mode changed."""
    was_blocking = os.get_blocking(fd)
    try:
        os.set_blocking(fd, False)
        yield
    finally:
        os.set_blocking(fd, was_blocking)


def terminal_output(raw, budget):
    """No buffered stdout remains for interpreter shutdown outside the timer."""
    fd = sys.stdout.fileno()
    with nonblocking(fd):
        cursor = 0
        while cursor < len(raw):
            budget.check()
            try:
                count = os.write(fd, raw[cursor:cursor + CHUNK])
            except BlockingIOError:
                select.select([], [fd], [], min(0.05, budget.check()))
                continue
            require(count > 0, "Terminal write made no progress")
            cursor += count
            budget.check()


def diagnostic(error):
    """One small nonblocking best-effort error write; never wait on a full pipe.

    It may be missing/partial. Uninterruptible descriptor/kernel operations are
    within the declared host/storage limitation, not a new timing guarantee.
    """
    raw = (json.dumps({"status": "failed_partial_preserved", "error_type": type(error).__name__,
                       "scientific_authorization": False, "retry_authorized": False}) + "\n").encode()
    try:
        with nonblocking(sys.stderr.fileno()):
            os.write(sys.stderr.fileno(), raw)
    except (OSError, ValueError):
        pass  # Nonzero exit and retained partial artifacts remain authoritative.


def main():
    args = parser().parse_args()
    os.umask(0o077)
    try:
        require(not (args.apply and args.derive_manifest), "Derivation cannot apply")
        if args.derive_manifest:
            require(all(getattr(args, name) is not None for name in (
                "source_proposal", "source_proposal_sha256", "utility_manifest",
                "utility_manifest_sha256")), "Derivation requires exact historical pins")
        else:
            require(args.manifest is not None and args.manifest_sha256 is not None,
                    "Exact semantic manifest required")
        require(not args.apply or (args.plan is not None and args.plan_sha256 is not None),
                "Apply requires an exact frozen plan")
        with Budget(args.seconds) as budget:
            if args.derive_manifest:
                result = derive_manifest(args, budget)
            else:
                result = apply(args, budget) if args.apply else plan(args, budget)
            terminal_output(encoded(result), budget)
            budget.check()
        return 0
    except (Exception, Cancelled) as error:
        # Exact paths/diagnostics belong to private invocation evidence; no env values.
        diagnostic(error)
        return 124 if isinstance(error, Cancelled) else 1


if __name__ == "__main__":
    raise SystemExit(main())
