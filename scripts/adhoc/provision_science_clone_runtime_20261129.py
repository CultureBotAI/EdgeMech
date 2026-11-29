#!/usr/bin/env python3
"""Provision a pinned scientific clone without changing its frozen source package.

Purpose: TASK45-PROVISION-EXECUTION-CONTROLS-001, #220/#228/#206, UTC2026-11-29.
Inputs: explicit owned/CLAW roots and a hash-bound closed private request.
Outputs: an exclusive clone/attempt, complete per-step streams and durable receipts.
Plan first; actual use requires independent exact source/test/request review.
This external successor preserves the old provisioner and scientific runtime.
It performs no evidence intake, provider call, agent launch, SAVE, CHECK or scoring.
Setup measurements never grant scientific readiness. Trusted cooperating workspace;
not a guarantee against a malicious owner concurrently swapping directory trees.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import select
import signal
import socket
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage_science_clone_intake_20261129 as files  # noqa: E402

SCHEMA = "edgemech-science-clone-provisioning-input/v1"
RESULT = "edgemech-science-clone-provisioning/v1"
ORIGIN = files.ORIGIN
HELPER = Path(__file__).resolve()
TRANSPORT = Path(files.__file__).resolve()
PROBE = "scripts/adhoc/provision_reviewer_clone_20261117.py"
LAUNCHER = "scripts/adhoc/run_m5_review_worker_20261116.py"
# Native executables can exceed128MiB; the separate source/stream limits stay fixed.
MAX_TOOL_BYTES = 512 * 1024 * 1024
MAX_TREE_BYTES = 128 * 1024 * 1024
MAX_STREAM_BYTES = 128 * 1024 * 1024
STREAM_READBACK_SECONDS = 30
require = files.require


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def exact_keys(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), "Invalid fields: " + label)


def absolute(value):
    require(type(value) is str and value and "\x00" not in value
            and "\n" not in value and "\r" not in value, "Invalid absolute path")
    path = Path(value)
    require(path.is_absolute() and str(path) == value and ".." not in path.parts,
            "Expected normalized absolute path")
    return path


def executable(binding):
    """Tool symlinks are explicit: both their resolved target and bytes are pinned."""
    exact_keys(binding, {"path", "resolved", "sha256"}, "tool")
    path, resolved = absolute(binding["path"]), absolute(binding["resolved"])
    require(path.resolve(strict=True) == resolved and not resolved.is_symlink(),
            "Tool resolved identity changed")
    before = resolved.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid in {0, os.getuid()}
            and os.access(path, os.X_OK), "Tool is not a trusted regular executable")
    require(0 < before.st_size <= MAX_TOOL_BYTES, "Tool exceeds bounded size")
    digest = hashlib.sha256()
    total = 0
    with files._read_handle(resolved) as stream:
        observed = os.fstat(stream.fileno())
        require((before.st_dev, before.st_ino) == (observed.st_dev, observed.st_ino),
                "Tool identity changed before read")
        for raw in iter(lambda: stream.read(1024 * 1024), b""):
            total += len(raw)
            require(total <= MAX_TOOL_BYTES, "Tool exceeds bounded size")
            digest.update(raw)
    after = resolved.lstat()
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns,
             before.st_mode, before.st_uid)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
                after.st_mode, after.st_uid)
            and path.resolve(strict=True) == resolved, "Tool changed during read")
    require(type(binding["sha256"]) is str and files.SHA.fullmatch(binding["sha256"])
            and digest.hexdigest() == binding["sha256"], "Tool hash differs")
    return dict(binding)


def read_environment(git_path):
    return {"PATH": str(Path(git_path).parent) + os.pathsep + os.defpath,
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0",
            "GIT_PYTHON_GIT_EXECUTABLE": git_path, "LC_ALL": "C"}


def git(git_path, root, *args):
    return subprocess.check_output([git_path, "-C", str(root), *args],
                                   env=read_environment(git_path), stderr=subprocess.PIPE,
                                   timeout=min(20, files.remaining()))


def owner_state(root, git_path):
    require(git(git_path, root, "remote", "get-url", "origin").decode().strip() == ORIGIN,
            "Owner origin differs")
    return {"head": git(git_path, root, "rev-parse", "HEAD").decode().strip(),
            "index_sha256": files.digest(git(git_path, root, "diff", "--cached", "--binary")),
            "status_sha256": files.digest(git(
                git_path, root, "status", "--porcelain", "--untracked-files=all"))}


def scan_scope(root, names, label):
    start = root / label
    if not os.path.lexists(start):
        require(not names, "Missing protected source directory")
        return
    files.directory(start)
    observed = set()
    for parent, directories, leaves in os.walk(start, followlinks=False):
        files.remaining()
        for name in directories:
            files.directory(Path(parent) / name)
        for name in leaves:
            path = Path(parent) / name
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid(),
                    "Nonregular or unowned protected source entry")
            if (label == "reviews/structured" or path.suffix.lower() in files.EXECUTION_SUFFIXES
                    or info.st_mode & 0o111):
                observed.add(str(path.relative_to(root)))
    require(observed == names, "Protected source membership differs: " + label)


def inspect_checkout(root, git_path, revision, tree):
    files.directory(root)
    require(git(git_path, root, "remote", "get-url", "origin").decode().strip() == ORIGIN,
            "Checkout origin differs")
    require(git(git_path, root, "rev-parse", "HEAD").decode().strip() == revision,
            "Checkout HEAD differs")
    require(git(git_path, root, "rev-parse", "HEAD^{tree}").decode().strip() == tree,
            "Checkout tree differs")
    require(not git(git_path, root, "status", "--porcelain", "--untracked-files=all").strip(),
            "Checkout has changed tracked or untracked files")
    require(all(row.startswith(b"H ") for row in git(
                git_path, root, "ls-files", "-v").splitlines()), "Hidden index flag")
    inventory, total = {}, 0
    for entry in git(git_path, root, "ls-tree", "-rz", "--full-tree", "HEAD").split(b"\0"):
        if not entry:
            continue
        meta, raw_name = entry.split(b"\t", 1)
        mode, kind, blob = meta.decode().split()
        name = str(files.relative(raw_name.decode()))
        require(kind == "blob" and mode in {"100644", "100755"},
                "Unsupported tracked source object")
        path = files.confined(root, name)
        raw = files.read_regular(path)
        total += len(raw)
        require(total <= MAX_TREE_BYTES, "Source tree exceeds bounded size")
        require(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == blob,
                "Tracked bytes differ from Git object")
        require(bool(path.stat().st_mode & 0o111) == (mode == "100755"),
                "Tracked executable mode differs")
        inventory[name] = {"sha256": files.digest(raw), "bytes": len(raw),
                           "git_blob": blob, "git_mode": mode}
    for label in ("scripts", "src", "reviews/structured"):
        names = {name for name in inventory if name.startswith(label + "/")
                 and (label == "reviews/structured"
                      or Path(name).suffix.lower() in files.EXECUTION_SUFFIXES
                      or inventory[name]["git_mode"] == "100755")}
        scan_scope(root, names, label)
    return inventory


def configured(claw):
    from plugins.repository_settings import RepositorySettings, merged_repository_environment

    files.directory(claw)
    environment = merged_repository_environment(claw / ".env")
    workspace = files.directory(absolute(environment.get("OPENCLAW_WORKSPACE")))
    target = RepositorySettings.from_environment(environ=environment).get_target("edgemech")
    canonical = target.open()
    return {"claw": str(claw), "workspace": str(workspace),
            "canonical_head": canonical.head.commit.hexsha}


@contextmanager
def metadata_lease(plan):
    from plugins.lock_manager import LockManager

    binding = plan["configuration"]
    updates = {"OPENCLAW_ORCHESTRATION_ROOT": binding["claw"],
               "OPENCLAW_WORKSPACE": binding["workspace"]}
    previous = {key: os.environ.get(key) for key in updates}
    os.environ.update(updates)
    try:
        with LockManager().lock("edgemech", "provision-frozen-science-clone-metadata",
                                timeout=plan["timeouts"]["metadata"]):
            with files.bounded(plan["timeouts"]["metadata"]):
                yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def child_environment(plan):
    root, attempt = Path(plan["destination"]), Path(plan["attempt"])
    parents = [str(root / ".venv/bin")]
    # Persisted plans sort mapping keys; PATH must survive that serialization.
    parents.extend(str(Path(plan["tools"][key]["path"]).parent)
                   for key in sorted(plan["tools"]))
    parents.extend(os.defpath.split(os.pathsep))
    return {"PATH": os.pathsep.join(dict.fromkeys(parents)), "HOME": str(attempt / "home"),
            "LC_ALL": "C", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1", "PYTHONPATH": str(root / "src"),
            "VIRTUAL_ENV": str(root / ".venv"), "TMPDIR": str(attempt / "tmp"),
            "TMP": str(attempt / "tmp"), "TEMP": str(attempt / "tmp"),
            "XDG_CACHE_HOME": str(attempt / "cache"),
            "UV_CACHE_DIR": str(attempt / "cache/uv"), "UV_PYTHON_DOWNLOADS": "never",
            "UV_PROJECT_ENVIRONMENT": str(root / ".venv"),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0",
            "GIT_PYTHON_GIT_EXECUTABLE": plan["tools"]["git"]["path"]}


def commands(plan, plan_hash="<published-plan-sha256>"):
    root, attempt = Path(plan["destination"]), Path(plan["attempt"])
    tools, limits = plan["tools"], plan["timeouts"]
    g, uv, python = (tools[key]["path"] for key in ("git", "uv", "python"))
    runtime = str(root / ".venv/bin/python")
    rows = [
        ("clone", [g, "clone", "--no-checkout", "--no-hardlinks", "--no-tags",
                   "--origin", "origin", ORIGIN, str(root)], root.parent, "network"),
        ("fetch", [g, "-C", str(root), "fetch", "--no-tags", "origin", plan["revision"]],
         root, "network"),
        ("checkout", [g, "-C", str(root), "checkout", "--detach", plan["revision"]],
         root, "metadata"),
        ("sync", [uv, "--no-config", "--cache-dir", str(attempt / "cache/uv"), "sync",
                  "--locked", "--extra", "dev", "--python", python], root, "install"),
        ("pip-check", [uv, "--no-config", "--cache-dir", str(attempt / "cache/uv"),
                       "pip", "check", "--python", runtime], root, "probe"),
        ("probe", [runtime, "-B", str(HELPER), "--inspect-plan",
                   str(attempt / "plan.json"), "--inspect-plan-sha256", plan_hash], root, "probe"),
    ]
    return [{"name": name, "argv": argv, "cwd": str(cwd), "timeout_seconds": limits[limit]}
            for name, argv, cwd, limit in rows]


def runtime_keys(raw):
    module = ast.parse(raw)
    values = [ast.literal_eval(node.value) for node in module.body
              if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == "RUNTIME_KEYS"
                      for target in node.targets)]
    require(len(values) == 1 and type(values[0]) is tuple
            and all(type(key) is str for key in values[0])
            and len(set(values[0])) == len(values[0]), "Invalid maintained runtime contract")
    return list(values[0])


def prepare(args, *, occupied=False):
    owner = files.directory(args.owned_root)
    request = absolute(str(args.request))
    require(request.is_relative_to(owner), "Request outside owned root")
    raw = files.read_regular(files.confined(owner, str(request.relative_to(owner))),
                             args.request_sha256)
    data = files.document(raw)
    exact_keys(data, {"schema", "owner", "source", "revision", "tree", "destination", "attempt",
                     "tools", "timeouts", "producer_sha256", "transport_sha256",
                     "probe_sha256", "launcher_sha256"}, "request")
    require(data["schema"] == SCHEMA, "Unknown request schema")
    for key in ("revision", "tree"):
        require(type(data[key]) is str and files.COMMIT.fullmatch(data[key]),
                "Exact source commit/tree required")
    for key, path in (("producer_sha256", HELPER), ("transport_sha256", TRANSPORT)):
        files.read_regular(path, data[key])
    exact_keys(data["tools"], {"git", "uv", "python", "codex"}, "tools")
    tools = {key: executable(value) for key, value in data["tools"].items()}
    exact_keys(data["owner"], {"head", "index_sha256", "status_sha256"}, "owner")
    require(type(data["owner"]["head"]) is str and files.COMMIT.fullmatch(data["owner"]["head"])
            and all(type(data["owner"][key]) is str and files.SHA.fullmatch(data["owner"][key])
                    for key in ("index_sha256", "status_sha256")), "Invalid owner pins")
    require(owner_state(owner, tools["git"]["path"]) == data["owner"], "Owner state changed")
    caps = {"metadata": 60, "network": 300, "install": 900, "probe": 120,
            "total": 1800, "output_bytes": 64 * 1024 * 1024}
    exact_keys(data["timeouts"], caps, "timeouts")
    require(all(type(data["timeouts"][key]) is int and 0 < data["timeouts"][key] <= cap
                for key, cap in caps.items()), "Invalid bounded time/output limits")
    paths = {}
    for key in ("source", "destination", "attempt"):
        rel = files.relative(data[key])
        require(rel.parts[0] == ".temp" and len(rel.parts) > 1,
                "Source and output paths must use the owned durable .temp tree")
        paths[key] = files.confined(owner, str(rel), missing=key != "source")
        files.directory(paths[key].parent)
    source, destination, attempt = (paths[key] for key in ("source", "destination", "attempt"))
    files.directory(source)
    for index, left in enumerate(paths.values()):
        for right in list(paths.values())[index + 1:]:
            require(not left.is_relative_to(right) and not right.is_relative_to(left),
                    "Source/output namespaces overlap")
    for path in (destination, attempt):
        require(not request.is_relative_to(path) and not HELPER.is_relative_to(path)
                and not TRANSPORT.is_relative_to(path), "Input/producer overlaps output")
        require(all(not absolute(tool["resolved"]).is_relative_to(path)
                    for tool in tools.values()), "Tool overlaps output")
        if occupied:
            files.directory(path)
        else:
            require(not os.path.lexists(path), "Occupied attempt/destination; preserve, never retry")
    inventory = inspect_checkout(source, tools["git"]["path"], data["revision"], data["tree"])
    for name, key in ((PROBE, "probe_sha256"), (LAUNCHER, "launcher_sha256")):
        require(name in inventory and inventory[name]["sha256"] == data[key],
                "Maintained probe/launcher source changed")
    require("uv.lock" in inventory and "src/edgemech/contract-pins.json" in inventory,
            "Missing locked native contract inputs")
    contract = files.document(files.read_regular(source / "src/edgemech/contract-pins.json"))
    require(type(contract.get("commit")) is str and files.COMMIT.fullmatch(contract["commit"])
            and type(contract.get("packages")) is dict and contract["packages"],
            "Invalid pinned contract description")
    contract_files = sum(len(value) for value in contract["packages"].values())
    result = {"schema": RESULT, "request": str(request), "request_sha256": args.request_sha256,
              "owner_root": str(owner), "owner": data["owner"], **{k: str(v) for k, v in paths.items()},
              "revision": data["revision"], "tree": data["tree"], "tools": tools,
              "timeouts": data["timeouts"], "producer_sha256": data["producer_sha256"],
              "transport_sha256": data["transport_sha256"], "probe_sha256": data["probe_sha256"],
              "launcher_sha256": data["launcher_sha256"], "files": inventory,
              "runtime_keys": runtime_keys(files.read_regular(source / LAUNCHER)),
              "contract_commit": contract["commit"], "contract_files": contract_files,
              "configuration": configured(args.claw), "scientific_authorization": False,
              "production_coverage": 0, "authorizes_reviewer_launch": False}
    result["commands"] = commands(result)
    result["environment"] = child_environment(result)
    return result


def stream_pin(path):
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid(),
            "Stream is not an owned regular file")
    require(before.st_size <= MAX_STREAM_BYTES, "Stream exceeds bounded size")
    deadline = time.monotonic() + STREAM_READBACK_SECONDS
    digest, size = hashlib.sha256(), 0
    with files._read_handle(path) as stream:
        require((os.fstat(stream.fileno()).st_dev, os.fstat(stream.fileno()).st_ino)
                == (before.st_dev, before.st_ino), "Stream identity changed")
        # Read only the initial extent: an unconfirmed writer cannot extend this loop.
        while size < before.st_size:
            require(time.monotonic() < deadline, "Stream readback deadline exceeded")
            files.remaining()
            raw = stream.read(min(1024 * 1024, before.st_size - size))
            require(raw, "Stream changed during readback")
            size += len(raw)
            digest.update(raw)
    require(time.monotonic() < deadline, "Stream readback deadline exceeded")
    after = path.lstat()
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            and size == before.st_size, "Stream changed during readback")
    return {"path": str(path), "bytes": size, "sha256": digest.hexdigest()}


def private_paths(plan):
    attempt = files.directory(Path(plan["attempt"]))
    for name in ("home", "tmp", "cache", "cache/uv", "steps"):
        path = files.directory(files.confined(attempt, name))
        require(stat.S_IMODE(path.stat().st_mode) == 0o700, "Private directory is not0700")
    return attempt


def group_alive(process):
    try:
        os.killpg(process.pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return None  # An unobservable group is not an absent group.


def stop_process(process):
    def reaped_before(deadline):
        while time.monotonic() < deadline:
            try:
                if process.poll() is not None:
                    return True
                select.select([], [], [], min(0.01, max(0, deadline - time.monotonic())))
            except (KeyboardInterrupt, SystemExit):
                continue  # Bounded cleanup must survive a second interruption.
        return process.poll() is not None

    for requested_signal in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, requested_signal)
        except ProcessLookupError:
            pass
        except (KeyboardInterrupt, SystemExit):
            pass
        if reaped_before(time.monotonic() + 2):
            break
    require(process.poll() is not None, "Child termination remains unconfirmed after cleanup")
    observed = group_alive(process)
    require(observed is not None, "Process-group visibility remains unconfirmed")
    if observed:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError as error:
            raise RuntimeError("Process-group cleanup remains unconfirmed") from error


def run_step(plan, step, *, deadline=None):
    """One process group; emitted bytes, actual exit and partial errors stay private."""
    require(re.fullmatch(r"[a-z][a-z0-9-]+", step["name"]), "Invalid step name")
    attempt = private_paths(plan)
    folder = files.confined(attempt, "steps/" + step["name"], missing=True)
    files.directory(folder.parent)
    folder.mkdir(mode=0o700)
    files.flush_directory(folder.parent)
    record = {"name": step["name"], "argv": step["argv"], "cwd": step["cwd"],
              "started_at_utc": files.utc(), "exit_code": None, "termination": "not_started",
              "environment": child_environment(plan)}
    files.publish(folder / "invocation.json", record)
    process, error, cleanup_attempted = None, None, False
    begin = time.monotonic()
    end = min(begin + step["timeout_seconds"],
              deadline if deadline is not None else begin + plan["timeouts"]["total"])
    descriptors = []
    try:
        for name in ("stdout", "stderr"):
            descriptor = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                 | os.O_NOFOLLOW, 0o600)
            descriptors.append(os.fdopen(descriptor, "wb"))
        require(end > time.monotonic(), "Overall provisioning deadline exceeded")
        process = subprocess.Popen(step["argv"], cwd=step["cwd"], env=record["environment"],
                                   stdin=subprocess.DEVNULL, stdout=descriptors[0],
                                   stderr=descriptors[1], start_new_session=True)
        record["pid"] = process.pid
        record["termination"] = "exited"
        while process.poll() is None:
            if time.monotonic() >= end:
                record["termination"] = "timeout"
                cleanup_attempted = True
                stop_process(process)
                break
            if sum(os.fstat(stream.fileno()).st_size for stream in descriptors
                   ) > plan["timeouts"]["output_bytes"]:
                record["termination"] = "output_limit"
                cleanup_attempted = True
                stop_process(process)
                break
            time.sleep(0.01)
        record["exit_code"] = process.wait(timeout=2)
        if sum(os.fstat(stream.fileno()).st_size for stream in descriptors
               ) > plan["timeouts"]["output_bytes"]:
            record["termination"] = "output_limit"
        if record["termination"] == "exited":
            observed = group_alive(process)
            if observed is None:
                record["termination"] = "process_group_unobservable"
                record["group_observation"] = "permission_denied"
                record["cleanup_confirmed"] = False
            elif observed:
                record["termination"] = "descendants_outlived_parent"
                cleanup_attempted = True
                stop_process(process)
    except BaseException as failure:
        error = failure
        if record["termination"] in {"exited", "not_started"}:
            record["termination"] = "cancelled" if isinstance(
                failure, (KeyboardInterrupt, SystemExit)) else "execution_error"
        record["error_type"] = type(failure).__name__
        if process is not None:
            if cleanup_attempted:
                record["cleanup_confirmed"] = False
                record["cleanup_error_type"] = type(failure).__name__
            else:
                try:
                    stop_process(process)
                except BaseException as cleanup_error:
                    record["cleanup_error_type"] = type(cleanup_error).__name__
                    record["cleanup_confirmed"] = False
            record["exit_code"] = process.returncode
    finally:
        for stream in descriptors:
            stream.flush()
            os.fchmod(stream.fileno(), 0o400)
            os.fsync(stream.fileno())
            stream.close()
        record["finished_at_utc"] = files.utc()
        record["elapsed_seconds"] = time.monotonic() - begin
        for name in ("stdout", "stderr"):
            try:
                record[name] = stream_pin(folder / name)
            except Exception as failure:
                # Raw files remain private and untouched; do not invent a complete hash.
                record[name] = {"path": str(folder / name), "observation": "unverified",
                                "error_type": type(failure).__name__}
                record.setdefault("readback_error_types", {})[name] = type(failure).__name__
                if record["termination"] == "exited":
                    record["termination"] = "stream_readback_failed"
                if error is None:
                    error = failure
        files.publish(folder / "receipt.json", record)
    if error is not None:
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise error
        raise RuntimeError("Provisioning step execution/cleanup failed: " + step["name"]) from error
    if record["exit_code"] != 0 or record["termination"] != "exited":
        raise RuntimeError("Provisioning step did not complete successfully: " + step["name"])
    return record


def same_checkout(plan):
    observed = inspect_checkout(Path(plan["destination"]), plan["tools"]["git"]["path"],
                                plan["revision"], plan["tree"])
    require(observed == plan["files"], "Clone bytes differ from frozen source inventory")


def validate_probe_result(plan, probe):
    exact_keys(probe, {"schema", "scope", "environment", "runtime", "scientific_authorization",
                       "authorizes_reviewer_launch", "production_coverage"}, "probe result")
    require(probe["schema"] == RESULT
            and probe["scope"] == "setup_measurement_only_not_scientific_readiness"
            and probe["scientific_authorization"] is False
            and probe["authorizes_reviewer_launch"] is False
            and type(probe["production_coverage"]) is int and probe["production_coverage"] == 0,
            "Invalid setup-only probe classification")
    runtime, environment = probe["runtime"], probe["environment"]
    exact_keys(runtime, plan["runtime_keys"], "runtime binding")
    require(all(type(value) is str and value.strip() for value in runtime.values())
            and all(files.SHA.fullmatch(value) for key, value in runtime.items()
                    if key.endswith("_sha256")), "Invalid measured runtime binding")
    root = Path(plan["destination"])
    safe_environment = {key: child_environment(plan)[key]
                        for key in ("PATH", "PYTHONPATH", "VIRTUAL_ENV")}
    safe_environment["PYTHONPATH"] = "<WORKDIR>/src"
    expected = {"git_head": plan["revision"], "helper_sha256": plan["launcher_sha256"],
                "codex_path": plan["tools"]["codex"]["path"],
                "codex_sha256": plan["tools"]["codex"]["sha256"],
                "host": socket.gethostname(), "python_executable": str(root / ".venv/bin/python"),
                "python_prefix": str(root / ".venv"),
                "python_sha256": plan["tools"]["python"]["sha256"],
                "lock_sha256": plan["files"]["uv.lock"]["sha256"],
                "environment_sha256": files.digest(json.dumps(safe_environment,
                                                               sort_keys=True).encode()),
                "repository_identity": "CultureBotAI/EdgeMech", "repository_origin": ORIGIN}
    require(all(runtime[key] == value for key, value in expected.items()),
            "Probe runtime differs from planned clone/tool/environment")
    require(type(environment) is dict and environment.get("host") == runtime["host"]
            and environment.get("python_executable") == runtime["python_executable"]
            and environment.get("python_prefix") == runtime["python_prefix"]
            and environment.get("lock_sha256") == runtime["lock_sha256"]
            and environment.get("python_version") == runtime["python_version"].split()[0]
            and Path(environment.get("python_base_executable", "")).resolve()
            == Path(plan["tools"]["python"]["resolved"]), "Probe environment identity differs")
    contracts = environment.get("contracts", {})
    require(type(contracts) is dict and contracts.get("verified") is True
            and contracts.get("claw_commit") == plan["contract_commit"]
            and contracts.get("files") == plan["contract_files"], "Probe contracts differ")
    return probe


def inspect_plan(path, expected_hash):
    plan = files.document(files.read_regular(path, expected_hash))
    require(plan.get("schema") == RESULT, "Invalid probe plan")
    files.read_regular(HELPER, plan["producer_sha256"])
    files.read_regular(TRANSPORT, plan["transport_sha256"])
    root = files.directory(Path(plan["destination"]))
    require(Path(sys.prefix).resolve() == root / ".venv"
            and sys.prefix != sys.base_prefix, "Probe interpreter is outside clone venv")
    same_checkout(plan)
    for tool in plan["tools"].values():
        executable(tool)
    require(Path(sys._base_executable).resolve() == Path(plan["tools"]["python"]["resolved"]),
            "Probe base interpreter differs")
    import edgemech

    require(Path(edgemech.__file__).resolve().parent == root / "src/edgemech",
            "Probe EdgeMech import is outside clone")
    sys.path.insert(0, str(root / "scripts/adhoc"))

    def maintained(name, expected):
        target = root / name
        files.read_regular(target, expected)
        spec = importlib.util.spec_from_file_location(Path(name).stem, target)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        require(Path(module.__file__).resolve() == target, "Probe imported wrong source")
        return module

    probe = maintained(PROBE, plan["probe_sha256"])
    environment = probe.inspect_environment(root)
    worker = maintained(LAUNCHER, plan["launcher_sha256"])
    require(list(worker.RUNTIME_KEYS) == plan["runtime_keys"], "Runtime contract changed")
    runtime = {"git_head": plan["revision"], "helper_sha256": plan["launcher_sha256"],
               "codex_path": plan["tools"]["codex"]["path"],
               "codex_sha256": plan["tools"]["codex"]["sha256"],
               **worker.runtime_bindings(root, os.environ), **worker.repository_bindings(root)}
    require(set(runtime) == set(plan["runtime_keys"])
            and all(type(value) is str and value.strip() for value in runtime.values()),
            "Incomplete measured runtime binding")
    require(runtime["python_sha256"] == plan["tools"]["python"]["sha256"]
            and runtime["lock_sha256"] == plan["files"]["uv.lock"]["sha256"],
            "Probe Python/lock bytes differ")
    require(all(files.SHA.fullmatch(value) for key, value in runtime.items()
                if key.endswith("_sha256")), "Invalid measured runtime hash")
    same_checkout(plan)
    return validate_probe_result(plan, {
        "schema": RESULT, "scope": "setup_measurement_only_not_scientific_readiness",
        "environment": environment, "runtime": runtime, "scientific_authorization": False,
        "authorizes_reviewer_launch": False, "production_coverage": 0})


def apply(args):
    plan = prepare(args)
    attempt, identity, completed = None, None, []
    started = files.utc()
    deadline = time.monotonic() + plan["timeouts"]["total"]
    try:
        with metadata_lease(plan):
            require(prepare(args) == plan, "Owner/request state changed before reservation")
            attempt = Path(plan["attempt"])
            attempt.mkdir(mode=0o700)
            identity = (attempt.stat().st_dev, attempt.stat().st_ino)
            files.flush_directory(attempt.parent)
            files.publish(attempt / "plan.json", plan)
            root = Path(plan["destination"])
            root.mkdir(mode=0o700)
            files.flush_directory(root.parent)
            for name in ("home", "tmp", "cache/uv", "steps"):
                files.ensure_parents(attempt, Path(name))
        plan_hash = files.digest(files.read_regular(attempt / "plan.json"))
        for step in commands(plan, plan_hash):
            require(time.monotonic() < deadline, "Overall provisioning deadline exceeded")
            require(prepare(args, occupied=True) == plan, "Owner/request state changed before step")
            if step["name"] == "sync":
                same_checkout(plan)
                require(not os.path.lexists(root / ".venv"), "Clone venv already exists")
            if step["name"] in {"pip-check", "probe"}:
                files.directory(root / ".venv/bin")
                python = root / ".venv/bin/python"
                executable({"path": str(python), "resolved": str(python.resolve(strict=True)),
                            "sha256": plan["tools"]["python"]["sha256"]})
            if step["name"] == "checkout":
                with metadata_lease(plan):
                    require(prepare(args, occupied=True) == plan,
                            "Owner/request state changed before checkout")
                    result = run_step(plan, step, deadline=deadline)
            else:
                result = run_step(plan, step, deadline=deadline)
            completed.append({"name": step["name"], "exit_code": result["exit_code"],
                              "receipt": stream_pin(attempt / "steps" / step["name"]
                                                    / "receipt.json")})
        same_checkout(plan)
        require(prepare(args, occupied=True) == plan, "Final owner/request state changed")
        for completed_step in completed:
            reference = completed_step["receipt"]
            retained = files.document(files.read_regular(
                Path(reference["path"]), reference["sha256"], reference["bytes"]))
            for name in ("stdout", "stderr"):
                require(stream_pin(Path(retained[name]["path"])) == retained[name],
                        "Persisted step stream changed")
        probe = files.document(files.read_regular(attempt / "steps/probe/stdout",
                                                  result["stdout"]["sha256"],
                                                  result["stdout"]["bytes"]))
        validate_probe_result(plan, probe)
        result = {"schema": RESULT, "status": "setup_measured_not_scientific_ready",
                  "started_at_utc": started, "finished_at_utc": files.utc(),
                  "plan_sha256": plan_hash, "steps": completed, "probe": probe,
                  "scientific_authorization": False, "authorizes_reviewer_launch": False,
                  "production_coverage": 0, "retry_or_cleanup_authorized": False}
        files.publish(attempt / "completion.json", result)
        return result
    except BaseException as error:
        if identity is not None:
            try:
                files.directory(attempt)
                require((attempt.stat().st_dev, attempt.stat().st_ino) == identity,
                        "Attempt identity changed")
                files.publish(attempt / "failure.json", {
                    "schema": RESULT, "status": "failed_partial_preserved",
                    "started_at_utc": started, "finished_at_utc": files.utc(),
                    "error_type": type(error).__name__, "completed_steps": completed,
                    "completion_marker_may_exist": os.path.lexists(attempt / "completion.json"),
                    "retry_or_cleanup_authorized": False, "scientific_authorization": False})
            except BaseException:
                pass  # Pending/completion evidence and outer error remain; never retry/overwrite.
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owned-root", type=Path)
    parser.add_argument("--claw", type=Path)
    parser.add_argument("--request", type=Path)
    parser.add_argument("--request-sha256")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--inspect-plan", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--inspect-plan-sha256", help=argparse.SUPPRESS)
    args = parser.parse_args()
    os.umask(0o077)
    if args.inspect_plan:
        require(args.inspect_plan_sha256 and not args.apply and args.owned_root is None
                and args.claw is None and args.request is None and args.request_sha256 is None,
                "Probe and coordinator modes cannot be mixed")
        result = inspect_plan(args.inspect_plan, args.inspect_plan_sha256)
    else:
        require(args.owned_root and args.claw and args.request and args.request_sha256
                and args.inspect_plan_sha256 is None, "Explicit owned roots/request pins required")
        result = apply(args) if args.apply else prepare(args)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
