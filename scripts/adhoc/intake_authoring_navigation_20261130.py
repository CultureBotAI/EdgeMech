#!/usr/bin/env python3
"""Admit one completed neutral-navigation bundle through maintained intake.

Purpose/date: #220/#267 successor navigation; #228 provenance, 2026-11-30.
Inputs: exact compiler/request/plan and intake source pins, owner/target commits.
Outputs: read-only intake plan or exclusive private copies and durable receipt.
Native freeze, verify-frozen, invocation and scientific admission remain separate.
Trusted cooperating workspace; partial writes are preserved, never retried.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import stat
from pathlib import Path


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path, expected, name):
    path = Path(path)
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise ValueError("Module must be regular with nonsymlink ancestry")
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError("Module pin differs")
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader=None))
    module.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def canonical(m, root):
    prefix = root / "reviews/structured"
    rows = {}
    m.directory(prefix)
    for path in sorted(prefix.rglob("*")):  # Includes ignored and hidden canonical files.
        mode = path.lstat().st_mode
        m.require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), "Nonregular canonical entry")
        if stat.S_ISREG(mode):
            raw = m.read_regular(path)
            rows[str(path.relative_to(root))] = {
                "sha256": digest(raw), "bytes": len(raw),
                "mode": stat.S_IMODE(mode)}
    m.require(rows, "Canonical protection cannot be empty")
    return rows


def protected(m, root, names):
    m.require(names and len(set(names)) == len(names), "Named historical protections required")
    rows = {}
    for name in names:
        m.require(str(m.relative(name)).startswith(".temp/"), "Private protection required")
        base = m.confined(root, name)
        for path in [base, *sorted(base.rglob("*"))] if base.is_dir() else [base]:
            mode = path.lstat().st_mode
            m.require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), "Nonregular protected entry")
            row = {"mode": stat.S_IMODE(mode), "directory": stat.S_ISDIR(mode)}
            if stat.S_ISREG(mode):
                raw = m.read_regular(path)
                row.update(sha256=digest(raw), bytes=len(raw))
            rows[str(path.relative_to(root))] = row
    return rows


def inspect(m, compiler, args, *, present=False):
    owner, target = m.directory(args.owner), m.directory(args.target)
    m.require(target != owner and target.is_relative_to(owner / ".temp/restart-20261120"),
              "Target outside owned campaign")
    request_raw = m.read_regular(args.request, args.request_sha256)
    request = m.document(request_raw)
    m.require(str(target) in {p["workdir"] for p in request["reviewers"]},
              "Target not in reviewed successor request")
    source = m.directory(request["asset_root"])
    m.require(source != target and source.is_relative_to(owner / ".temp/restart-20261120"),
              "Source outside owned campaign")
    m.require(m.read_regular(args.compiler, args.compiler_sha256) == compiler.LOADED_SOURCE,
              "Executing compiler differs")
    m.read_regular(args.intake_module, args.intake_module_sha256)
    planned, payloads, inputs = compiler.compile_bundle(
        args.request, args.request_sha256, existing_output=True)
    m.require(digest(compiler.encode(planned)) == args.bundle_plan_sha256,
              "Reviewed bundle plan differs")
    bundle = m.directory(planned["output_root"])
    completion_raw = m.read_regular(bundle / "completion.json", args.completion_sha256)
    completion = m.document(completion_raw)
    m.require(completion.get("status") == "INTAKE_BUNDLE_ONLY_NOT_FROZEN_OR_READY"
              and completion.get("plan_sha256") == args.bundle_plan_sha256
              and completion.get("producer_sha256") == args.compiler_sha256,
              "Completed reviewed bundle required")
    m.require(m.read_regular(bundle / "plan.json") == compiler.encode(planned),
              "Bundle plan bytes differ")
    states = {"owner": m.owner_state(owner, args.owner_head),
              "source": m.owner_state(source, args.source_head),
              "target": m.owner_state(target, args.target_head)}
    m.require(not m.git(target, "diff", "HEAD", "--").strip(),
              "Target tracked tree must remain clean")
    m.require(not m.git(target, "diff", "--cached", "HEAD", "--").strip(),
              "Target index must remain unchanged")
    m.require(all(row.startswith(b"H ") for row in m.git(target, "ls-files", "-v").splitlines()),
              "Hidden target index entry")
    canonical_before = canonical(m, target)
    untracked = {p.decode() for p in m.git(
        target, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0") if p}
    m.require(all(p in canonical_before and Path(p).name in {"review.yaml", "review.md"}
                  and all(str(Path(p).parent / name) in canonical_before
                          for name in ("review.yaml", "review.md"))
                  for p in untracked), "Unexpected untracked target file")
    prefix = str(Path(planned["future_manifest"]).parent)
    m.require(prefix == ".temp/" + planned["package_id"] + "/package",
              "Unexpected successor destination")
    m.require(len(payloads) == len(planned["files"]) == 10, "Exactly ten payloads required")
    destination_root = m.confined(target, ".temp/" + planned["package_id"], missing=True)
    attempt = m.confined(target, str(m.relative(args.attempt)), missing=True)
    m.require(str(m.relative(args.attempt)).startswith(".temp/authoring-intake-")
              and not attempt.is_relative_to(destination_root), "Invalid attempt namespace")
    m.require(all(not destination_root.is_relative_to(target / m.relative(name))
                  and not (target / m.relative(name)).is_relative_to(destination_root)
                  for name in args.protected_path), "Output overlaps historical protection")
    if not present:
        m.require(not os.path.lexists(destination_root) and not os.path.lexists(attempt),
                  "Existing output or attempt: preserve and inspect")
    for member in planned["original_members"]:
        m.read_regular(m.confined(target, member["path"]), member["sha256"])
    for path, raw in payloads.items():
        m.require(str(m.relative(path)).startswith(prefix + "/"), "Non-private payload")
        actual = m.read_regular(m.confined(bundle, "files/" + path), digest(raw), len(raw))
        m.require(actual == raw, "Bundle payload differs")
        dest = m.confined(target, path, missing=not present)
        if present:
            m.read_regular(dest, digest(raw), len(raw))
            m.require(stat.S_IMODE(dest.stat().st_mode) == 0o400, "Payload mode differs")
        else:
            m.require(not os.path.lexists(dest), "Destination already exists")
    if present:
        observed = {str(p.relative_to(target)) for p in destination_root.rglob("*")
                    if not p.is_dir()}
        m.require(observed == set(payloads), "Persisted payload membership differs")
    m.require(all(digest(m.read_regular(Path(p))) == sha for p, sha in inputs.items()),
              "Original input changed during inspection")
    return {"schema": "edgemech-authoring-bundle-intake/v1", "states": states,
            "source_root": str(source), "target_root": str(target),
            "request_sha256": args.request_sha256, "bundle_plan_sha256": args.bundle_plan_sha256,
            "compiler_sha256": args.compiler_sha256, "intake_sha256": args.intake_module_sha256,
            "adapter_sha256": digest(m.read_regular(Path(__file__))),
            "completion_sha256": digest(completion_raw),
            "files": planned["files"], "original_members": planned["original_members"],
            "canonical": canonical_before,
            "historical_protections": protected(m, target, args.protected_path),
            "attempt": str(attempt),
            "native_freeze_and_verify_frozen_required": True,
            "scientific_authorization": False}, payloads


def execute(m, compiler, args):
    with m.bounded(90):
        before, payloads = inspect(m, compiler, args)
        pin = digest(encoded(before))
        if not args.apply:
            return {"plan": before, "plan_sha256": pin, "mutation": False}
        m.require(args.expected_plan_sha256 == pin, "Exact reviewed intake plan required")
        with m.metadata_lease(args.claw):
            current, payloads = inspect(m, compiler, args)
            m.require(current == before, "State changed before mutation")
            attempt = Path(before["attempt"])
            attempt.mkdir(mode=0o700)
            m.flush_directory(attempt.parent)
            m.publish(attempt / "INTENT.json", {"plan": before, "plan_sha256": pin,
                                               "started_at_utc": m.utc()})
            target = Path(before["target_root"])
            for name, raw in payloads.items():
                m.ensure_parents(target, m.relative(name).parent)
                m.exclusive_bytes(m.confined(target, name, missing=True), raw, 0o400)
            after, _ = inspect(m, compiler, args, present=True)
            m.require(after == before, "Post-copy protections changed")
            result = {"status": "EXCLUSIVE_BUNDLE_COPY_READBACK_PASS", "plan_sha256": pin,
                      "files_copied": len(payloads), "canonical_files_preserved": len(before["canonical"]),
                      "finished_copy_at_utc": m.utc(), "scientific_authorization": False}
            m.publish(attempt / "COPIED.json", result)
        return {**result, "metadata_context_released": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler", "intake-module", "request", "owner", "target", "claw"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("compiler-sha256", "intake-module-sha256", "request-sha256",
                 "bundle-plan-sha256", "completion-sha256", "owner-head", "source-head",
                 "target-head", "attempt"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--protected-path", action="append", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-plan-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    intake = load(args.intake_module, args.intake_module_sha256, "pinned_authoring_intake")
    compiler = load(args.compiler, args.compiler_sha256, "pinned_navigation_compiler")
    print(encoded(execute(intake, compiler, args)).decode(), end="")


if __name__ == "__main__":
    main()
