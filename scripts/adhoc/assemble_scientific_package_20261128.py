#!/usr/bin/env python3
"""Assemble a fresh initial science-purpose candidate from verified local inputs.

Purpose: #220 initial-package implementation, UTC2026-11-28; #228 provenance.
Issue #253: reject incomplete case navigation during planning, before writes.
Inputs: exact JSON build specification, retained manifest and current committed
runtime, explicit future reviewer roots and distinct relative namespaces.
Outputs: exclusive private initial manifest, neutral templates, plans, deferred
phase/readiness requirements and receipt. No agent, provider, SAVE or scoring.
Historical engineering packages, initial pairs and sealed drafts are never edited.
This first increment does not fabricate the later adjudication manifest or any
readiness/invocation completion: those require actual independently reviewed runs.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import calibration_round_20261116 as rounds
import prepare_m5_future_views_20261117 as views
import run_m5_review_worker_20261116 as worker
import science_source_binding_20261128 as source_binding
import scientific_invocation_20261117 as invocation

from edgemech.census import _read_handle

ROOT = Path(__file__).resolve().parents[2]
SOURCE_HELPERS = (rounds, rounds.presentations, rounds.presentations.projection,
                  views, views.original, views.prior, worker, invocation)
SOURCE_BINDING = source_binding.SourceBinding(globals(), SOURCE_HELPERS)
SCHEMA = "edgemech-science-package-build/v1"
PRESENTATION_SCHEMA = "edgemech-science-package-build/v2"
HELPER = "scripts/adhoc/assemble_scientific_package_20261128.py"
MAX_BYTES = 64 * 1024 * 1024
REVIEWERS = ("reviewer-a", "reviewer-b")
FIXED = {rounds.PROTOCOL, rounds.COHORT, "docs/record-review-profile.md",
         "scripts/adhoc/calibration_round_20261116.py"}
OMIT = {"instructions", "scientific_instructions"}
NEUTRAL = (
    "Use the original scientific package {{round_id}} at {{manifest_path}}. "
    "Your registered identity is {{reviewer_id}}. Work only in {{workdir}}, with "
    "new session {{session_root}} and output {{output_root}}. Independently assess "
    "the six axes of each original occurrence under the unchanged protocol. "
    "Preserve endpoint roles, source versions, units, conditions, uncertainties, "
    "counterevidence and declared exposure. Source fidelity does not establish "
    "biological truth. Literal evidence requires admitted proof replay and "
    "source-wide quotation budgets. Do not infer an expected label from this "
    "package, another reviewer, transport success or a historical judgment. "
    "Keep every original case and every failed or unattempted slot. Preserve "
    "the twenty initial canonical pairs and separately sealed final drafts. "
    "Package assembly does not authorize launch, canonical save or scoring. "
    "Actual same-clone readiness and independent evidence sufficiency review "
    "must pass before separately authorized scientific execution."
)


def utc():
    return datetime.now(timezone.utc).isoformat()


def relative(value):
    rounds.require(isinstance(value, str) and value and "\\" not in value,
                   "Expected canonical relative path")
    path = Path(value)
    rounds.require(not path.is_absolute() and ".." not in path.parts
                   and str(path) == value and value != ".", "Unsafe relative path")
    return path


def raw(root, path):
    target = rounds.safe(root, str(relative(path)))
    with _read_handle(target) as handle:
        value = handle.read(MAX_BYTES + 1)
    rounds.require(len(value) <= MAX_BYTES, "Input exceeds bounded package member size")
    return value


def document(root, path):
    return json.loads(raw(root, path), object_pairs_hook=rounds.unique_object)


def binding(root, path):
    return {"path": path, "sha256": rounds.digest(raw(root, path))}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   text=True, timeout=60).strip()


def runtime(root):
    root = SOURCE_BINDING.check(invocation.absolute(str(root)))
    rounds.require(git(root, "remote", "get-url", "origin").removesuffix(".git")
                   == "https://github.com/CultureBotAI/EdgeMech", "Wrong repository origin")
    rounds.require(not git(root, "status", "--porcelain", "--untracked-files=all"),
                   "Commit the complete runtime before live assembly")
    hidden = [line for line in git(root, "ls-files", "-v").splitlines()
              if not line.startswith("H ")]
    rounds.require(not hidden, "Hidden index entries prevent runtime verification")
    execution = worker.execution_inventory(root)
    SOURCE_BINDING.check(root, execution)
    return {"git_head": git(root, "rev-parse", "HEAD"), "execution_files": execution}


def sessions(root, values, package_id):
    rounds.require(isinstance(values, list) and len(values) == 2,
                   "Exactly reviewer-a and reviewer-b are required")
    result, clones, namespaces = [], [], []
    for expected, value in zip(REVIEWERS, values, strict=True):
        rounds.require(isinstance(value, dict) and set(value) == {
            "reviewer_id", "workdir", "namespace"} and value["reviewer_id"] == expected,
            "Reviewer IDs/order differ")
        clone = invocation.absolute(value["workdir"])
        namespace = relative(value["namespace"])
        rounds.require(namespace == Path(".temp") / package_id / expected,
                       "Distinct package-specific reviewer namespaces required")
        rounds.require(clone != root and not clone.is_relative_to(root)
                       and not root.is_relative_to(clone), "Reviewer clone overlaps assembly root")
        rounds.require(all(not clone.is_relative_to(other)
                           and not other.is_relative_to(clone) for other in clones),
                       "Reviewer clones must be distinct and nonoverlapping")
        fresh = invocation.absolute(str(clone / namespace))
        rounds.require(not fresh.exists() and not fresh.is_symlink(),
                       "Reviewer session must be absent, including ignored entries")
        clones.append(clone)
        namespaces.append(str(namespace))
        result.append({"reviewer_id": expected, "workdir": str(clone),
                       "session_root": str(fresh), "output_root": str(fresh / "worker")})
    rounds.require(len(set(namespaces)) == 2, "Relative namespaces collide")
    return result


def presentation_plan(root, source, spec):
    """Reconstruct the exact v2 extension before any output reservation."""
    if spec["schema"] == SCHEMA:
        return None
    adapter = rounds.presentations
    adapter.exact(spec["presentations"], {"receipt", "directory"}, "invalid build presentation pins")
    bindings = {"source_manifest": spec["source_manifest"], **spec["presentations"]}
    receipt = document(root, bindings["receipt"]["path"])
    adapter.pinned(root, bindings["receipt"])
    adapter.require(isinstance(receipt, dict) and isinstance(receipt.get("entries"), list),
                    "invalid build receipt")
    files = {pin["path"]: {**pin, "visibility": "reviewer"
             if pin["path"] in spec["reviewer_evidence_paths"] else "coordinator_only"}
             for pin in source["files"]}
    added = []
    def add(pin, role, visibility):
        adapter.pin(pin)
        item = {**pin, "role": role, "visibility": visibility}
        adapter.require(pin["path"] not in files or files[pin["path"]] == item,
                        "presentation collides with an original member")
        files[pin["path"]] = item
        added.append(item)
    add(bindings["source_manifest"], "source_manifest_provenance", "coordinator_only")
    add(bindings["receipt"], "evidence_presentation_receipt", "coordinator_only")
    add(bindings["directory"], "evidence_presentation_directory", "reviewer")
    for entry in receipt["entries"]:
        adapter.require(isinstance(entry, dict), "invalid build receipt entry")
        add(entry.get("view"), "evidence_view", "reviewer")
    for pin in adapter.implementations(root):
        add(pin, "proof_adapter", "coordinator_only")
    preview = {"schema": adapter.MANIFEST_SCHEMA, "presentations": bindings,
               "cases": source["cases"], "files": list(files.values())}
    replay = adapter.validate(root, json.dumps(preview, allow_nan=False).encode())
    return {"bindings": bindings, "files": added, "replay": replay}


def plan(root, spec_path, expected_sha):
    root = SOURCE_BINDING.check(invocation.absolute(str(root)))
    initial_spec = binding(root, spec_path)
    rounds.require(initial_spec["sha256"] == expected_sha, "Build specification changed")
    spec = document(root, spec_path)
    rounds.require(isinstance(spec, dict) and spec.get("schema") in {SCHEMA, PRESENTATION_SCHEMA},
                   "Invalid build specification")
    rounds.require(set(spec) == {
        "schema", "package_id", "source_manifest", "output", "reviewers",
        "reviewer_evidence_paths"} | ({"presentations"} if spec["schema"] == PRESENTATION_SCHEMA else set()),
        "Invalid build specification")
    package_id = spec["package_id"]
    rounds.require(isinstance(package_id, str)
                   and re.fullmatch(r"[a-z0-9][a-z0-9-]{7,95}", package_id), "Invalid fresh package ID")
    output = relative(spec["output"])
    rounds.require(output == Path(".temp") / package_id / "package",
                   "Output must be the fresh private package namespace")
    target = rounds.safe(root, str(output), exists=False)
    rounds.require(not target.exists(), "Output exists; preserve the previous attempt")
    ignored = subprocess.run(["git", "-C", str(root), "check-ignore", "--quiet", "--no-index",
                              str(output)], check=False)
    rounds.require(ignored.returncode == 0, "Output must be gitignored")
    recorded_runtime = runtime(root)
    source_pin = spec["source_manifest"]
    rounds.require(isinstance(source_pin, dict) and set(source_pin) == {"path", "sha256"},
                   "Exact source manifest binding required")
    rounds.require(binding(root, source_pin["path"]) == source_pin, "Source manifest changed")
    manifest = document(root, source_pin["path"])
    rounds.require(package_id != manifest.get("round_id"), "New package ID must differ from source")
    rounds.verify(root, source_pin["path"])
    rounds.require(not any(pin["role"] in invocation.INITIAL_ROLES for pin in manifest["files"]),
                   "Initial candidate cannot import completed phase results")
    files = {pin["path"]: pin for pin in manifest["files"]}
    visible = spec["reviewer_evidence_paths"]
    rounds.require(isinstance(visible, list) and (visible or spec["schema"] == PRESENTATION_SCHEMA)
                   and all(isinstance(p, str) for p in visible)
                   and len(visible) == len(set(visible)), "Explicit unique reviewer evidence required")
    for path in visible:
        relative(path)
        rounds.require(path in files and files[path]["role"] in {"authority", "evidence"},
                       "Reviewer navigation must name pinned authority or evidence")
    presentation = presentation_plan(root, manifest, spec)
    coverage = presentation["replay"]["coverage"] if presentation is not None else {}
    # Match the downstream invocation contract before reserving any output.
    # A valid-role subset can still omit evidence required by an original case.
    for case in manifest["cases"]:
        for evidence_id in case["evidence_ids"]:
            matches = [pin for pin in manifest["files"]
                       if evidence_id in pin.get("evidence_ids", [])]
            rounds.require(len(matches) == 1, "Evidence binding is missing or ambiguous")
            path = matches[0]["path"]
            rounds.require(path in visible or path == case["packet_path"]
                           or evidence_id in coverage.get(case["case_id"], {}),
                           "Case evidence is outside declared navigation")
    for pin in manifest["files"]:
        rounds.require(binding(root, pin["path"])["sha256"] == pin["sha256"],
                       "Source bytes changed")
    planned_sessions = sessions(root, spec["reviewers"], package_id)
    required = {HELPER, invocation.HELPER, views.HELPER,
                "scripts/adhoc/prepare_m5_round02_views_20261116.py",
                "scripts/adhoc/prepare_m5_reviewer_views_20261116.py"}
    inventory = {pin["path"] for pin in recorded_runtime["execution_files"]}
    rounds.require(required <= inventory, "Complete builder/invocation/view runtime required")
    return {"spec": spec, "spec_pin": initial_spec, "source": manifest,
            "runtime": recorded_runtime, "sessions": planned_sessions,
            "presentation": presentation,
            "output": str(output), "planned_at_utc": utc(),
            "scientific_authorization": False, "live_saves": 0, "scoring_runs": 0}


def verify_before_finish(root, planned):
    rounds.require(binding(root, planned["spec_pin"]["path"]) == planned["spec_pin"],
                   "Build specification drifted")
    rounds.require(runtime(root) == planned["runtime"], "Runtime changed during assembly")
    source_pin = planned["spec"]["source_manifest"]
    rounds.require(binding(root, source_pin["path"]) == source_pin, "Source manifest drifted")
    rounds.verify(root, source_pin["path"])
    rounds.require(presentation_plan(root, planned["source"], planned["spec"])
                   == planned["presentation"], "Presentation inputs drifted")
    rounds.require(sessions(root, planned["spec"]["reviewers"], planned["spec"]["package_id"])
                   == planned["sessions"], "Session bindings changed")


def reserve(root, output):
    target = rounds.safe(root, output, exists=False)
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    rounds.safe(root, output, exists=False)
    target.mkdir(mode=0o700)  # Single writer, no replace/retry/cleanup of partial work.
    directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def persist(root, output, name, value=None, *, payload=None):
    path = str(Path(output) / relative(name))
    data = payload if payload is not None else (
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    target = rounds.safe(root, path, exists=False)
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    target = rounds.safe(root, path, exists=False)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    rounds.require(raw(root, path) == data, "Persisted bytes differ")
    return binding(root, path)


def assemble(root, spec_path, expected_sha, *, write=False):
    root = SOURCE_BINDING.check(invocation.absolute(str(root)))
    planned = plan(root, spec_path, expected_sha)
    if not write:
        return planned
    verify_before_finish(root, planned)
    prefix, spec, source = planned["output"], planned["spec"], planned["source"]
    reserve(root, prefix)
    persist(root, prefix, "build-plan.json", planned)
    source_copy = persist(root, prefix, "retained-source-manifest.json",
                          payload=raw(root, spec["source_manifest"]["path"]))
    files = {}
    for pin in source["files"]:
        if pin["path"] in FIXED or pin["role"] in OMIT:
            continue
        item = {k: v for k, v in pin.items() if k not in {"sha256", "visibility"}}
        item["visibility"] = "reviewer" if pin["path"] in spec["reviewer_evidence_paths"] \
            else "coordinator_only"
        files[pin["path"]] = item
    for pin in planned["runtime"]["execution_files"]:
        if pin["path"] not in FIXED:
            files.setdefault(pin["path"], {"path": pin["path"], "role": "proof_adapter",
                                           "visibility": "coordinator_only"})
    for path in ("uv.lock", "pyproject.toml"):
        files.setdefault(path, {"path": path, "role": "proof_adapter"})
    if planned["presentation"] is not None:
        for pin in planned["presentation"]["files"]:
            item = {k: v for k, v in pin.items() if k != "sha256"}
            rounds.require(pin["path"] not in files or files[pin["path"]] == item,
                           "Presentation assembly collides with an existing member")
            files[pin["path"]] = item
    files[source_copy["path"]] = {"path": source_copy["path"], "role": "source_manifest_provenance",
                                  "visibility": "coordinator_only"}
    instructions = persist(root, prefix, "instructions.json",
                           {"schema": invocation.TEMPLATE_SCHEMA, "text": NEUTRAL})
    files[instructions["path"]] = {"path": instructions["path"], "role": "instructions",
                                   "visibility": "reviewer"}
    cases = copy.deepcopy(source["cases"])
    for case in cases:
        view = persist(root, prefix, "views/" + case["case_id"] + ".json",
                       views.projection(document(root, case["packet_path"])))
        case["reviewer_view_path"] = view["path"]
        files[view["path"]] = {"path": view["path"], "role": "reviewer_view",
                               "visibility": "reviewer"}
    manifest_path = prefix + "/initial-manifest.json"
    instruction_plan = {
        "schema": invocation.PLAN_SCHEMA, "purpose": invocation.PURPOSE,
        "round_id": spec["package_id"], "manifest_path": manifest_path,
        "phase": "blinded_initial_review", "instruction_paths": [instructions["path"]],
        "read_paths": sorted({rounds.PROTOCOL} | {p for p, v in files.items()
                                                   if v.get("visibility") == "reviewer"}),
        "sessions": planned["sessions"]}
    instruction_pin = persist(root, prefix, "initial-plan.json", instruction_plan)
    files[instruction_pin["path"]] = {"path": instruction_pin["path"],
                                      "role": "scientific_instructions"}
    freeze_config = {
        "round_id": spec["package_id"], "package_purpose": invocation.PURPOSE,
        "files": list(files.values()), "cases": cases}
    if planned["presentation"] is not None:
        freeze_config.update({"manifest_schema": rounds.presentations.MANIFEST_SCHEMA,
                              "presentations": planned["presentation"]["bindings"]})
    config = persist(root, prefix, "freeze-config.json", freeze_config)
    rounds.freeze(root, config["path"], manifest_path)
    _, _, checked = invocation.checked_plan(root, manifest_path, instruction_pin["path"])
    verify_before_finish(root, planned)
    deferred = {
        "schema": "edgemech-science-phase-requirements/v1",
        "status": "NOT_A_LAUNCH_PLAN_OR_COMPLETED_READINESS_RECEIPT",
        "scientific_manifest": checked["manifest"],
        "later_phase_manifest": {"path": prefix + "/adjudication/manifest.json", "sha256": None,
                                 "status": "not_created_requires_actual_initial_artifacts"},
        "runtime_git_head": planned["runtime"]["git_head"],
        "required_original_runtime_keys": list(worker.RUNTIME_KEYS),
        "required_phase_roles": sorted(invocation.INITIAL_ROLES),
        "original_relative_layout_must_be_preserved": True,
        "reviewers": [{"reviewer_id": s["reviewer_id"], "workdir": s["workdir"],
                       "namespace": str(Path(s["session_root"]).relative_to(s["workdir"])),
                       "readiness": "pending_actual_same_clone_save_check_and_readback",
                       "invocation": "pending_complete_bound_runtime_and_readiness",
                       "observed_identity": None, "initial_seal": None}
                      for s in planned["sessions"]],
        "initial_canonical_pairs_required": 20, "separate_final_drafts_required": 10,
        "final_drafts_are_additional_canonical_saves": False,
        "thresholds_changed": False, "evidence_sufficiency": "independent_review_pending",
        "exposure_review": "independent_review_pending", "scientific_authorization": False,
        "adjudication_rule": "Retain the pinned original scientific manifest for authoring, "
        "proofs and scoring; a later separate typed phase manifest binds actual original "
        "invocations, readiness lineage, post-exit identities, logs, seals and comparison. "
        "Replay the maintained v2 contract before separately authorized adjudication. "
        "Historical engineering receipts cannot replace new actual-clone readiness."}
    deferred_pin = persist(root, prefix, "phase-readiness-requirements.json", deferred)
    verify_before_finish(root, planned)
    result = {"schema": SCHEMA, "status": "INITIAL_CANDIDATE_ASSEMBLED_NOT_SCIENCE_READY",
              "finished_at_utc": utc(), "package_id": spec["package_id"],
              "source_manifest": spec["source_manifest"], "source_copy": source_copy,
              **checked, "deferred_requirements": deferred_pin,
              "runtime": planned["runtime"], "build_specification": planned["spec_pin"],
              "historical_package_promoted": False, "scientific_authorization": False,
              "production_coverage": 0, "live_saves": 0, "scoring_runs": 0}
    persist(root, prefix, "assembly-receipt.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--specification", required=True)
    parser.add_argument("--specification-sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(assemble(args.root, args.specification, args.specification_sha256,
                              write=args.write), indent=2))


if __name__ == "__main__":
    main()
