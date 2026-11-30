#!/usr/bin/env python3
"""Admit one completed neutral-navigation bundle through maintained intake.

Purpose/date: #220/#267 successor navigation; #228 provenance, 2026-11-30.
Inputs: exact completed compiler/request/plan and intake pins, owner/target commits;
optional separately pinned finalized manifest from the other registered clone.
Outputs: read-only intake plan or exclusive private copies and durable receipt.
An existing finalized manifest is copied unchanged, never re-frozen/restamped.
Native replay, invocation and scientific admission remain separate.
Trusted cooperating workspace; partial writes are preserved, never retried.
"""
from __future__ import annotations

import argparse
import copy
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


def completed_bundle(m, compiler, args, request):
    """Replay recorded bytes, not the producer's prospective session preconditions.

    #267 AUTHORING-COMPLETED-BUNDLE-REPLAY-001: a completed A session must not
    invalidate the immutable bundle used for B. The original producer is pinned
    separately; this reader does not claim to execute it or restamp its receipts.
    """
    source, legacy = m.directory(request["asset_root"]), m.directory(request["legacy_root"])
    bundle = m.directory(request["output_root"])
    m.require(bundle != source / ".temp" and bundle.is_relative_to(source / ".temp"),
              "Bundle outside private source namespace")
    plan_raw = m.read_regular(bundle / "plan.json", args.bundle_plan_sha256)
    planned = m.document(plan_raw)
    completion_raw = m.read_regular(bundle / "completion.json", args.completion_sha256)
    completion = m.document(completion_raw)
    extra = {"status", "plan_sha256", "producer_sha256", "finished_at_utc"}
    m.require(set(completion) == set(planned) | extra
              and {k: v for k, v in completion.items() if k not in extra} == planned
              and completion["status"] == "INTAKE_BUNDLE_ONLY_NOT_FROZEN_OR_READY"
              and completion["plan_sha256"] == args.bundle_plan_sha256
              and completion["producer_sha256"] == args.compiler_sha256,
              "Completed reviewed bundle required")
    m.require(planned["schema"] == compiler.SCHEMA == request["schema"]
              and planned["request_sha256"] == args.request_sha256
              and all(planned[k] == request[k] for k in (
                  "package_id", "output_root", "original_manifest", "original_instruction_plan")),
              "Saved plan/request binding differs")
    inputs = {str(args.request): args.request_sha256, str(args.compiler): args.compiler_sha256}
    def pinned(root, pin):
        m.require(set(pin) == {"path", "sha256"}, "Exact input pin required")
        path = m.confined(root, pin["path"])
        raw = m.read_regular(path, pin["sha256"])
        m.require(str(path) not in inputs or inputs[str(path)] == pin["sha256"],
                  "Conflicting recorded input")
        inputs[str(path)] = pin["sha256"]
        return raw
    original = m.document(pinned(legacy, request["original_manifest"]))
    pinned(legacy, request["original_instruction_plan"])
    m.require(planned["original_members"] == original["files"]
              and len({m["path"] for m in original["files"]}) == len(original["files"]),
              "Recorded original member tuples differ")
    for member in original["files"]:
        pinned(legacy, {k: member[k] for k in ("path", "sha256")})
    m.require(set(request["assets"]) == set(compiler.ASSETS), "Neutral asset set differs")
    prefix = ".temp/" + request["package_id"] + "/package"
    expected_paths = {prefix + "/authoring/" + item[2] for item in compiler.ASSETS.values()}
    expected_paths |= {prefix + "/" + name for name in (
        "retained-prior-manifest.json", "initial-plan.json", "freeze-config.json")}
    for name, (origin, path, _, _) in compiler.ASSETS.items():
        pinned(legacy if origin == "legacy" else source,
               {"path": path, "sha256": request["assets"][name]})
    m.require(planned["inputs"] == [{"path": p, "sha256": sha}
                                     for p, sha in sorted(inputs.items())],
              "Complete recorded input set differs")
    m.require(planned["future_manifest"] == prefix + "/initial-manifest.json"
              and planned["future_plan"] == prefix + "/initial-plan.json"
              and len(planned["files"]) == 10
              and {row["path"] for row in planned["files"]} == expected_paths,
              "Exact ten recorded payloads required")
    payloads = {row["path"]: m.read_regular(
        m.confined(bundle, "files/" + row["path"]), row["sha256"], row["bytes"])
        for row in planned["files"]}
    m.require(m.document(payloads[prefix + "/retained-prior-manifest.json"]) == original,
              "Retained original manifest differs")
    return planned, payloads, inputs


def compare_frozen(m, compiler, planned, payloads, root, manifest_sha256):
    """Compare the separately pinned native manifest to the exact completed plan."""
    path = m.confined(root, planned["future_manifest"])
    raw = m.read_regular(path, manifest_sha256)
    successor = m.document(raw)
    prefix = str(Path(planned["future_manifest"]).parent)
    original = m.document(payloads[prefix + "/retained-prior-manifest.json"])
    config = m.document(payloads[prefix + "/freeze-config.json"])
    expected = {v["path"]: copy.deepcopy(v) for v in original["files"]
                if v["path"] in compiler.FIXED}
    m.require(len({v["path"] for v in config["files"]}) == len(config["files"]),
              "Duplicate configured member")
    for value in config["files"]:
        member = copy.deepcopy(value)
        if member["path"] in payloads:
            member["sha256"] = digest(payloads[member["path"]])
        expected[member["path"]] = member
    actual = {v["path"]: v for v in successor["files"]}
    m.require(len(actual) == len(successor["files"]) and actual == expected,
              "Original or successor member tuple changed")
    for value in planned["original_members"]:
        member = copy.deepcopy(value)
        if member["path"] not in compiler.FIXED and member["role"] in {
                "instructions", "scientific_instructions"}:
            member["visibility"] = "coordinator_only"
        m.require(actual.get(member["path"]) == member, "Original scientific tuple changed")
    m.require(successor.get("round_id") == planned["package_id"]
              and successor.get("schema") == original["schema"]
              and successor.get("package_purpose") == original["package_purpose"]
              and successor.get("cases") == original["cases"]
              and successor.get("presentations") == original.get("presentations")
              and successor.get("thresholds_changed") is False,
              "Original cohort, presentation or purpose changed")
    for name, value in payloads.items():
        m.require(m.read_regular(m.confined(root, name)) == value, "Intake bundle bytes changed")
    for member in actual.values():
        m.read_regular(m.confined(root, member["path"]), member["sha256"])
    m.require(m.read_regular(path, manifest_sha256) == raw, "Finalized manifest drift")
    return raw, {"manifest_sha256": digest(raw), "original_members_verified": len(original["files"]),
                 "successor_members_verified": len(actual), "native_replay_still_required": True}


def inspect(m, compiler, args, *, present=False):
    companion_binding = (args.finalized_root, args.finalized_head, args.finalized_manifest_sha256)
    m.require(all(v is None for v in companion_binding) or all(companion_binding),
              "Complete finalized manifest binding required")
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
    planned, payloads, inputs = completed_bundle(m, compiler, args, request)
    bundle = m.directory(planned["output_root"])
    completion_raw = m.read_regular(bundle / "completion.json", args.completion_sha256)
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
    original_payloads = dict(payloads)
    companion = None
    if args.finalized_root is not None:
        donor = m.directory(args.finalized_root)
        m.require(donor != target and donor.is_relative_to(owner / ".temp/restart-20261120")
                  and str(donor) in {v["workdir"] for v in request["reviewers"]},
                  "Finalized donor must be the other registered clone")
        raw, comparison = compare_frozen(m, compiler, planned, payloads, donor,
                                         args.finalized_manifest_sha256)
        companion = {"root": str(donor), "state": m.owner_state(donor, args.finalized_head),
                     "path": planned["future_manifest"], "sha256": digest(raw), "bytes": len(raw),
                     "mode": stat.S_IMODE((donor / planned["future_manifest"]).stat().st_mode),
                     "comparison": comparison}
        payloads[planned["future_manifest"]] = raw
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
    target_reviewer = next(v["reviewer_id"] for v in request["reviewers"]
                           if v["workdir"] == str(target))
    m.require(not os.path.lexists(m.confined(
        target, ".temp/" + planned["package_id"] + "/" + target_reviewer, missing=True)),
        "Occupied target reviewer session")
    for member in planned["original_members"]:
        m.read_regular(m.confined(target, member["path"]), member["sha256"])
    for path, raw in payloads.items():
        m.require(str(m.relative(path)).startswith(prefix + "/"), "Non-private payload")
        if path in original_payloads:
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
        if companion:
            compare_frozen(m, compiler, planned, original_payloads, target,
                           args.finalized_manifest_sha256)
    m.require(all(digest(m.read_regular(Path(p))) == sha for p, sha in inputs.items()),
              "Original input changed during inspection")
    return {"schema": "edgemech-authoring-bundle-intake/v2", "states": states,
            "source_root": str(source), "target_root": str(target),
            "request_sha256": args.request_sha256, "bundle_plan_sha256": args.bundle_plan_sha256,
            "compiler_sha256": args.compiler_sha256, "intake_sha256": args.intake_module_sha256,
            "adapter_sha256": digest(m.read_regular(Path(__file__))),
            "completion_sha256": digest(completion_raw),
            "files": planned["files"], "finalized_manifest_companion": companion,
            "original_members": planned["original_members"],
            "canonical": canonical_before,
            "historical_protections": protected(m, target, args.protected_path),
            "attempt": str(attempt),
            "native_freeze_required": companion is None,
            "native_replay_required": True,
            "scientific_authorization": False}, payloads


def execute(m, compiler, args):
    with m.bounded(90):
        if args.verify_frozen:
            m.require(not args.apply and args.finalized_root is not None,
                      "Frozen comparison requires companion binding, without apply")
            plan, _ = inspect(m, compiler, args, present=True)
            return {"status": "EXACT_COMPLETED_BUNDLE_AND_FROZEN_READBACK_PASS",
                    "plan": plan, "mutation": False, "scientific_authorization": False}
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
    parser.add_argument("--finalized-root", type=Path)
    parser.add_argument("--finalized-head")
    parser.add_argument("--finalized-manifest-sha256")
    parser.add_argument("--verify-frozen", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    intake = load(args.intake_module, args.intake_module_sha256, "pinned_authoring_intake")
    compiler = load(args.compiler, args.compiler_sha256, "pinned_navigation_compiler")
    print(encoded(execute(intake, compiler, args)).decode(), end="")


if __name__ == "__main__":
    main()
