#!/usr/bin/env python3
"""Copy an exact reviewed science-package intake into an existing isolated clone.

Purpose: TASK45-EXACT-SCIENCE-INTAKE-002, issues #220/#228/#206, 2026-11-29 UTC.
Inputs: hash-bound private intake dossier, existing source/destination clones,
owned durable root, CLAW lock root and fresh private receipt namespace.
Outputs: exclusive plan/completion or failure evidence and exact private copies.
This external transport producer never changes the frozen scientific runtime,
assembles a package, retrieves evidence, launches a worker, saves or scores science.
Original executed producers and receipts remain separate. No live use before
independent source/test/argv/data review. Trusted cooperating owned workspace;
no claim of protection from a malicious owner concurrently renaming directories.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from itertools import chain
from pathlib import Path

from edgemech.census import _read_handle

SCHEMA = "private-prospective-science-reviewer-intake/v1"
RESULT_SCHEMA = "edgemech-exact-science-clone-intake/v1"
ORIGIN = "https://github.com/CultureBotAI/EdgeMech.git"
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 128 * 1024 * 1024
PACKAGE_NAMES = {
    "assembly-receipt.json", "build-plan.json", "freeze-config.json",
    "initial-manifest.json", "initial-plan.json", "instructions.json",
    "phase-readiness-requirements.json", "retained-source-manifest.json",
}
SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
EXECUTION_SUFFIXES = {".py", ".pyi", ".sh", ".bash", ".zsh", ".r", ".jq", ".sql",
                      ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".pl", ".rb", ".ipynb"}
DEADLINE = ContextVar("intake_deadline", default=None)
DESCRIPTIVE_ROLES = {
    "assembly-receipt.json": "package_assembly_receipt",
    "build-plan.json": "package_build_plan",
    "freeze-config.json": "package_freeze_configuration",
    "initial-manifest.json": "initial_scientific_manifest",
    "phase-readiness-requirements.json": "deferred_phase_readiness_requirements",
}


def remaining():
    deadline = DEADLINE.get()
    value = 120 if deadline is None else deadline - time.monotonic()
    require(value > 0, "Intake deadline exceeded")
    return value


@contextmanager
def bounded(seconds):
    require(0 < seconds <= 120, "Invalid intake deadline")
    token = DEADLINE.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        DEADLINE.reset(token)


def require(value, message):
    if not value:
        raise ValueError(message)


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def document(raw):
    value = json.loads(raw, object_pairs_hook=unique_object)
    require(type(value) is dict, "Expected JSON object")
    return value


def relative(value):
    require(type(value) is str and value and "\x00" not in value
            and "\n" not in value and "\t" not in value and "\r" not in value
            and "\\" not in value, "Invalid relative path")
    path = Path(value)
    require(not path.is_absolute() and str(path) == value
            and all(part not in {".", "..", ".git"} for part in path.parts),
            "Unsafe relative path")
    return path


def directory(path):
    path = Path(path)
    require(path.is_absolute() and path == path.absolute()
            and ".." not in path.parts, "Expected absolute directory")
    for part in (path, *path.parents):
        info = part.lstat()
        require(stat.S_ISDIR(info.st_mode), "Directory ancestor is not regular")
    require(path.stat().st_uid == os.getuid(), "Directory is not owned")
    return path


def confined(root, name, *, missing=False):
    rel = relative(name)
    path = root / rel
    for ancestor in reversed(path.parents):
        if not ancestor.is_relative_to(root):
            continue
        if not os.path.lexists(ancestor):
            require(missing, "Missing input ancestor")
            continue
        info = ancestor.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid(),
                "Unowned or non-directory ancestor")
    if os.path.lexists(path):
        require(not path.is_symlink(), "Symlink leaf refused")
    else:
        require(missing, "Missing input")
    return path


def read_regular(path, expected=None, size=None):
    remaining()
    path = Path(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid(),
            "Input must be an owned regular file")
    require(0 <= before.st_size <= MAX_FILE_BYTES, "Input exceeds bounded size")
    with _read_handle(path) as stream:
        descriptor = os.fstat(stream.fileno())
        require((descriptor.st_dev, descriptor.st_ino) == (before.st_dev, before.st_ino),
                "Input identity changed before read")
        raw = stream.read(MAX_FILE_BYTES + 1)
    after = path.lstat()
    remaining()
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns,
             stat.S_IMODE(before.st_mode), before.st_uid)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
                stat.S_IMODE(after.st_mode), after.st_uid), "Input changed during read")
    require(len(raw) <= MAX_FILE_BYTES, "Input exceeds bounded size")
    if expected is not None:
        require(type(expected) is str and SHA.fullmatch(expected)
                and digest(raw) == expected, "Input hash differs")
    if size is not None:
        require(type(size) is int and size == len(raw), "Input size differs")
    return raw


def git(root, *args):
    # No authentication, config writes, fetch or other network operation.
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.check_output(["git", "-C", str(root), *args], env=env,
                                   timeout=min(30, remaining()))


def owner_state(root, expected_head):
    require(type(expected_head) is str and COMMIT.fullmatch(expected_head),
            "Exact owner HEAD required")
    head = git(root, "rev-parse", "HEAD").decode().strip()
    require(head == expected_head, "Owner HEAD changed")
    require(git(root, "remote", "get-url", "origin").decode().strip() == ORIGIN,
            "Owner origin changed")
    return {"head": head, "index_sha256": digest(git(root, "diff", "--cached", "--binary")),
            "status_sha256": digest(git(root, "status", "--porcelain", "--untracked-files=all"))}


def tree_inventory(root):
    rows = {}
    for entry in git(root, "ls-tree", "-rz", "--full-tree", "HEAD").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, blob = meta.decode().split()
        path = name.decode()
        relative(path)
        rows[path] = {"git_mode": mode, "kind": kind, "git_blob": blob}
    return rows


def checkout(root, head, tree):
    require(git(root, "remote", "get-url", "origin").decode().strip() == ORIGIN,
            "Noncanonical origin")
    require(git(root, "rev-parse", "HEAD").decode().strip() == head, "HEAD changed")
    require(git(root, "rev-parse", "HEAD^{tree}").decode().strip() == tree, "Tree changed")
    require(not git(root, "status", "--porcelain", "--untracked-files=all").strip(),
            "Checkout is not clean")
    require(all(row.startswith(b"H ") for row in git(root, "ls-files", "-v").splitlines()),
            "Hidden or unmerged index entry")
    return tree_inventory(root)


def map_rows(rows, label):
    require(type(rows) is list, "Expected list: " + label)
    result = {}
    for row in rows:
        require(type(row) is dict, "Expected object: " + label)
        path = str(relative(row.get("path")))
        require(path not in result, "Duplicate path: " + label)
        require(type(row.get("sha256")) is str and SHA.fullmatch(row["sha256"]),
                "Invalid hash: " + label)
        result[path] = row
    return result


def check_canonical(root, inventory, dossier):
    expected = {}
    for pair in dossier["pairs"]:
        require(type(pair) is dict and type(pair["files"]) is list, "Bad canonical pair")
        require({Path(row["path"]).name for row in pair["files"]}
                == {"review.yaml", "review.md"} and len(pair["files"]) == 2,
                "Incomplete canonical pair")
        for row in pair["files"]:
            path = str(relative(row["path"]))
            require(path not in expected and path.startswith("reviews/structured/"),
                    "Bad canonical member")
            require(str(Path(path).parent) == pair["directory"], "Canonical parent differs")
            expected[path] = row
    actual = {name: pin for name, pin in inventory.items()
              if name.startswith("reviews/structured/")}
    require(set(actual) == set(expected), "Canonical HEAD membership differs")
    disk = {}
    prefix = root / "reviews/structured"
    if os.path.lexists(prefix):
        directory(prefix)
        for path in prefix.rglob("*"):  # Includes ignored and hidden entries.
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode),
                    "Nonregular canonical member")
            if stat.S_ISREG(info.st_mode):
                disk[str(path.relative_to(root))] = path
    require(set(disk) == set(actual), "Canonical disk membership differs")
    for name, pin in expected.items():
        require(actual[name] == {"git_mode": pin["git_mode"], "kind": "blob",
                                 "git_blob": pin["git_blob"]}, "Canonical Git pin differs")
        raw = read_regular(disk[name], pin["sha256"], pin["bytes"])
        require(git(root, "cat-file", "blob", pin["git_blob"]) == raw,
                "Canonical committed bytes differ")
    return sum(row["bytes"] for row in expected.values()), len(expected)


def check_execution(root, inventory, members):
    """Match the maintained scripts/src inventory, including ignored executable files."""
    expected = {name for name, pin in inventory.items()
                if Path(name).parts[0] in {"scripts", "src"}
                and (Path(name).suffix.casefold() in EXECUTION_SUFFIXES
                     or pin["git_mode"] == "100755")}
    actual = set()
    for prefix in (root / "scripts", root / "src"):
        if not os.path.lexists(prefix):
            continue
        directory(prefix)
        for path in prefix.rglob("*"):
            remaining()
            info = path.lstat()
            require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode),
                    "Nonregular execution member")
            if stat.S_ISREG(info.st_mode) and (
                    path.suffix.casefold() in EXECUTION_SUFFIXES or info.st_mode & 0o111):
                name = str(path.relative_to(root))
                actual.add(name)
                require(name in members and name in inventory,
                        "Execution member outside frozen manifest")
                require(bool(info.st_mode & 0o111) == (inventory[name]["git_mode"] == "100755"),
                        "Execution mode differs")
                read_regular(confined(root, name), members[name]["sha256"])
    require(actual == expected and expected.issubset(members), "Execution inventory differs")
    return len(actual)


def check_receipt_namespace(destination, name, members, package):
    rel = relative(name)
    require(len(rel.parts) >= 3 and rel.parts[0] == ".temp",
            "Receipt must have a named private .temp namespace")
    require(not rel.is_relative_to(package) and not package.is_relative_to(rel),
            "Receipt overlaps frozen package")
    for member in members:
        candidate = Path(member)
        require(not candidate.is_relative_to(rel) and not rel.is_relative_to(candidate),
                "Receipt overlaps intake member")
    path = confined(destination, name, missing=True)
    require(not os.path.lexists(path), "Receipt attempt exists; preserve it")
    return path


def check_package(root, package, expected_files, *, empty=False):
    """Inspect only the bounded package, including ignored entries and topology."""
    expected_dirs = {str(package)}
    for name in expected_files:
        parent = Path(name).parent
        while parent.is_relative_to(package):
            expected_dirs.add(str(parent))
            if parent == package:
                break
            parent = parent.parent
    prefix = confined(root, str(package), missing=empty)
    if not os.path.lexists(prefix):
        return  # Empty target is permitted; source/persisted callers require it.
    files, directories = set(), set()
    for path in chain((prefix,), prefix.rglob("*")):
        remaining()
        name, info = str(path.relative_to(root)), path.lstat()
        require(info.st_uid == os.getuid(), "Package entry is not owned")
        if stat.S_ISDIR(info.st_mode):
            require(name in expected_dirs and stat.S_IMODE(info.st_mode) == 0o700,
                    "Unexpected package directory or mode")
            directories.add(name)
        else:
            require(stat.S_ISREG(info.st_mode), "Nonregular package entry")
            require(not empty, "Private package file exists; no retry")
            require(name in expected_files, "Unlisted package file")
            files.add(name)
    if not empty:
        require(files == expected_files and directories == expected_dirs,
                "Package file/directory inventory differs")


def prepare(args, *, persisted=False):
    """Read-only full reconstruction, never an authorization or scientific replay."""
    owned = directory(args.owned_root)
    owner = owner_state(owned, args.owner_head)
    source, target = directory(args.source), directory(args.destination)
    require(source != target and not source.is_relative_to(target)
            and not target.is_relative_to(source), "Source/destination overlap")
    require(source.is_relative_to(owned) and target.is_relative_to(owned)
            and source != owned and target != owned, "Clone outside owned root")
    intake_path = Path(args.intake)
    require(intake_path.is_absolute() and intake_path.is_relative_to(owned),
            "Dossier outside owned root")
    raw = read_regular(confined(owned, str(intake_path.relative_to(owned))),
                       args.intake_sha256)
    data = document(raw)
    require(data.get("schema") == SCHEMA, "Unknown intake schema")
    require(data.get("executed_transfer") is False and data.get("actual_clone_runtime") is None,
            "Dossier is not prospective")
    require(data.get("source_root") == str(source)
            and data.get("destination_root") == str(target)
            and data.get("origin") == ORIGIN, "Dossier root/origin differs")
    require(type(data.get("head")) is str and COMMIT.fullmatch(data["head"])
            and type(data.get("tree")) is str and COMMIT.fullmatch(data["tree"]),
            "Exact source revision required")
    require(data["additional_records_and_closure"]["additional_rows_are_copy_authorization"]
            is False, "Supplemental closure cannot authorize copying")
    source_tree = checkout(source, data["head"], data["tree"])
    target_tree = checkout(target, data["head"], data["tree"])
    require(source_tree == target_tree, "Committed inventories differ")
    manifest_pin, plan_pin = data["manifest"], data["initial_instruction_plan"]
    manifest_path = relative(manifest_pin["path"])
    package = manifest_path.parent
    require(manifest_path.name == "initial-manifest.json"
            and package.parts[0] == ".temp", "Wrong package path")
    require(plan_pin["path"] == str(package / "initial-plan.json"), "Wrong plan path")
    manifest = document(read_regular(confined(source, str(manifest_path)),
                                     manifest_pin["sha256"]))
    instruction = document(read_regular(confined(source, plan_pin["path"]),
                                        plan_pin["sha256"]))
    require(manifest.get("schema") == "edgemech-calibration-round/v2"
            and manifest.get("package_purpose") == "scientific_calibration_candidate"
            and manifest.get("scientific_status") == "unassessed"
            and manifest.get("thresholds_changed") is False,
            "Wrong manifest schema/purpose")
    require(instruction.get("schema") == "edgemech-scientific-instructions/v1"
            and instruction.get("purpose") == "scientific_calibration_candidate"
            and instruction.get("manifest_path") == str(manifest_path)
            and instruction.get("round_id") == manifest.get("round_id"),
            "Wrong instruction schema")
    members = map_rows(manifest["files"], "manifest")
    outputs = map_rows(data["package_output_bindings"], "package outputs")
    case_ids = [case["case_id"] for case in manifest["cases"]]
    require(case_ids and len(set(case_ids)) == len(case_ids)
            and all(type(cid) is str and re.fullmatch(r"[a-z0-9-]+", cid) for cid in case_ids),
            "Invalid case identifiers")
    expected_outputs = {str(package / name) for name in PACKAGE_NAMES}
    expected_outputs.update(str(package / "views" / (cid + ".json")) for cid in case_ids)
    require(set(outputs) == expected_outputs, "Package output inventory differs")
    check_package(source, package, expected_outputs)
    check_package(target, package, expected_outputs, empty=not persisted)
    require(outputs[str(manifest_path)]["sha256"] == manifest_pin["sha256"]
            and outputs[plan_pin["path"]]["sha256"] == plan_pin["sha256"],
            "Package/manifest/plan pins conflict")
    expected = dict(members)
    for name, pin in outputs.items():
        require(name not in expected or expected[name]["sha256"] == pin["sha256"],
                "Conflicting overlapping hash")
        expected[name] = pin
    rows = map_rows(data["rows"], "intake")
    require(set(rows) == set(expected), "Intake union differs")
    require(data["case_bindings"] == manifest["cases"], "Case bindings differ")
    paths = instruction["read_paths"]
    require(type(paths) is list and len(set(paths)) == len(paths)
            and data["reviewer_read_paths"] == paths
            and data["reviewer_path_count"] == len(paths)
            and set(paths).issubset(members), "Navigation differs")
    counts = {"verify_existing_committed_bytes": {"count": 0, "bytes": 0},
              "copy_exact_private_input": {"count": 0, "bytes": 0}}
    modes, total = {}, 0
    actions = []
    for name, row in rows.items():
        require(row["source_root"] == str(source) and row["destination_root"] == str(target),
                "Row roots differ")
        require(row["sha256"] == expected[name]["sha256"], "Row hash differs")
        require(type(row["manifest_member"]) is bool
                and row["manifest_member"] == (name in members)
                and type(row["package_output"]) is bool
                and row["package_output"] == (name in outputs), "Row membership differs")
        require(row["manifest_metadata"] == members.get(name), "Manifest metadata differs")
        require(row["reviewer_read_path"] == (name in paths)
                and type(row["reviewer_read_path"]) is bool, "Row navigation differs")
        if name in members:
            require(row["role"] == members[name]["role"]
                    and row["role_origin"] == "unchanged_manifest_metadata", "Row role differs")
        else:
            require(row["role"] == DESCRIPTIVE_ROLES.get(Path(name).name)
                    and row["role_origin"] == "dossier_description_only_not_a_new_manifest_role",
                    "Descriptive package role differs")
        input_path = confined(source, name)
        content = read_regular(input_path, row["sha256"], row["bytes"])
        info = input_path.stat()
        require(row["source_uid"] == info.st_uid
                and row["source_mode"] == format(stat.S_IMODE(info.st_mode), "04o"),
                "Source ownership/mode differs")
        if name in outputs:
            require(outputs[name]["bytes"] == len(content), "Output size differs")
        total += len(content)
        require(total <= MAX_TOTAL_BYTES, "Total intake exceeds bound")
        committed = source_tree.get(name)
        action = "verify_existing_committed_bytes" if committed else "copy_exact_private_input"
        require(row["action"] == action, "Row action differs from HEAD")
        count = counts[action]
        count["count"] += 1
        count["bytes"] += len(content)
        if committed:
            require(committed["kind"] == "blob" and committed["git_mode"] in {"100644", "100755"},
                    "Nonregular committed member")
            binding = {"revision": data["head"], "git_mode": committed["git_mode"],
                       "git_blob": committed["git_blob"], "sha256": row["sha256"],
                       "bytes": len(content)}
            require(row["committed_binding"] == binding, "Committed binding differs")
            require(git(source, "cat-file", "blob", committed["git_blob"]) == content,
                    "Source committed bytes differ")
            read_regular(confined(target, name), row["sha256"], len(content))
            for root in (source, target):
                require(bool(confined(root, name).stat().st_mode & 0o111)
                        == (committed["git_mode"] == "100755"), "Committed mode differs")
            required_mode = None
        else:
            require(Path(name).parts[0] == ".temp" and row["committed_binding"] is None,
                    "Private copy must be an untracked .temp input")
            required_mode = members.get(name, {}).get("required_mode", "0400")
            require(required_mode in {"0400", "0600"}
                    and row["destination_treatment"]["required_file_mode"] == required_mode,
                    "Private destination mode differs")
            require(row["destination_treatment"]["path_remapping"] is False
                    and row["destination_treatment"]["overwrite_or_retry"] is False,
                    "Unsafe private destination treatment")
            modes[required_mode] = modes.get(required_mode, 0) + 1
            output = confined(target, name, missing=not persisted)
            if persisted:
                read_regular(output, row["sha256"], len(content))
                require(format(stat.S_IMODE(output.stat().st_mode), "04o") == required_mode,
                        "Persisted mode differs")
            else:
                require(not os.path.lexists(output), "Private destination exists; no retry")
        actions.append({"path": name, "sha256": row["sha256"], "bytes": len(content),
                        "action": action, "mode": required_mode})
    expected_counts = {"manifest_members": len(members), "package_output_files": len(outputs),
                       "overlap_paths": len(set(members) & set(outputs)),
                       "deduplicated_paths": len(expected), "total_deduplicated_bytes": total,
                       **counts, "private_destination_modes": modes}
    for key, value in expected_counts.items():
        require(data["counts"][key] == value, "Dossier counts differ: " + key)
    canonical = data["canonical_preservation"]
    require(canonical["head"] == data["head"] and canonical["tree"] == data["tree"],
            "Canonical revision differs")
    source_canonical = check_canonical(source, source_tree, canonical)
    require(check_canonical(target, target_tree, canonical) == source_canonical,
            "Canonical clone differs")
    require(data["counts"]["canonical_membership_separate"]["bytes"] == source_canonical[0]
            and data["counts"]["canonical_membership_separate"]["files"] == source_canonical[1],
            "Canonical counts differ")
    if not persisted:
        check_receipt_namespace(target, args.receipt, expected, package)
    executions = check_execution(source, source_tree, members)
    require(check_execution(target, target_tree, members) == executions,
            "Clone execution inventory differs")
    producer = Path(__file__).absolute()
    return {"schema": RESULT_SCHEMA, "mode": "verified_readback" if persisted else "plan",
            "intake_sha256": digest(raw), "head": data["head"], "tree": data["tree"],
            "source": str(source), "destination": str(target), "receipt": args.receipt,
            "counts": expected_counts, "actions": actions, "canonical": source_canonical,
            "owner": owner, "execution_members": executions,
            "producer": {"path": str(producer), "sha256": digest(read_regular(producer))},
            "scientific_authorization": False, "production_coverage": 0}


def flush_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def ensure_parents(root, relative_parent):
    current = root
    for part in relative_parent.parts:
        current = current / part
        if not os.path.lexists(current):
            current.mkdir(mode=0o700)
            flush_directory(current.parent)
        info = current.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o700, "Private parent must be owned0700")
    return current


def exclusive_bytes(path, raw, mode):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())
    flush_directory(path.parent)
    require(read_regular(path, digest(raw), len(raw)) == raw, "Persisted bytes differ")


def publish(path, value):
    """Flushed/hash-checked pending bytes precede atomic no-replace publication."""
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    pending = path.with_name("." + path.name + ".pending")
    exclusive_bytes(pending, raw, 0o400)
    flush_directory(path.parent)
    os.link(pending, path, follow_symlinks=False)
    flush_directory(path.parent)
    require(read_regular(path, digest(raw), len(raw)) == raw, "Published record differs")
    pending.unlink()
    flush_directory(path.parent)


@contextmanager
def metadata_lease(claw):
    from plugins.lock_manager import LockManager
    from plugins.repository_settings import merged_repository_environment

    claw = directory(claw)
    configured = merged_repository_environment(claw / ".env")
    workspace = configured.get("OPENCLAW_WORKSPACE")
    require(type(workspace) is str and Path(workspace).is_absolute(),
            "Configured absolute lock workspace required")
    directory(workspace)
    updates = {"OPENCLAW_ORCHESTRATION_ROOT": str(claw), "OPENCLAW_WORKSPACE": workspace}
    prior = {key: os.environ.get(key) for key in updates}
    os.environ.update(updates)
    try:
        with LockManager().lock("edgemech", "stage-exact-science-clone-intake", timeout=120):
            yield
    finally:
        for key, value in prior.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def apply(args, *, seconds=120):
    started = utc()
    plan = prepare(args)
    completed, attempting, attempt = [], None, None
    with metadata_lease(args.claw), bounded(seconds):
        require(prepare(args) == plan, "Owner/input state changed before mutation")
        target, source = Path(plan["destination"]), Path(plan["source"])
        receipt_rel = relative(args.receipt)
        parent = ensure_parents(target, receipt_rel.parent)
        attempt = parent / receipt_rel.name
        attempt.mkdir(mode=0o700)  # Exclusive single-writer reservation; never reused.
        try:
            flush_directory(parent)
            publish(attempt / "plan.json", {"started_at_utc": started, **plan})
            for action in plan["actions"]:
                remaining()
                if action["action"] != "copy_exact_private_input":
                    continue
                attempting = action["path"]
                raw = read_regular(confined(source, attempting), action["sha256"], action["bytes"])
                rel = relative(attempting)
                parent = ensure_parents(target, rel.parent)
                exclusive_bytes(parent / rel.name, raw, int(action["mode"], 8))
                completed.append(action)
            verified = prepare(args, persisted=True)
            require({**verified, "mode": "plan"} == plan,
                    "Post-copy bindings changed")
            result = {"schema": RESULT_SCHEMA, "status": "copied_and_read_back",
                      "started_at_utc": started, "finished_at_utc": utc(),
                      "intake_sha256": args.intake_sha256, "plan": plan,
                      "copied": completed, "scientific_authorization": False,
                      "production_coverage": 0}
            publish(attempt / "completion.json", result)
            return result
        except BaseException as error:
            failure = {"schema": RESULT_SCHEMA, "status": "failed_partial_preserved",
                       "started_at_utc": started, "finished_at_utc": utc(),
                       "error_type": type(error).__name__, "attempting": attempting,
                       "completed_copies": completed, "intake_sha256": args.intake_sha256,
                       "completion_marker_may_exist": os.path.lexists(attempt / "completion.json"),
                       "retry_or_cleanup_authorized": False}
            try:
                publish(attempt / "failure.json", failure)
            except BaseException:
                pass  # Preserve pending files and outer stderr; never overwrite/retry.
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("owned-root", "source", "destination", "intake", "claw"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--intake-sha256", required=True)
    parser.add_argument("--owner-head", required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    result = apply(args) if args.apply else prepare(args)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
