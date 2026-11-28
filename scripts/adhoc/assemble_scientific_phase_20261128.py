#!/usr/bin/env python3
"""Assemble a separate typed adjudication package from complete retained originals.

Purpose: #220 phase integration, UTC 2026-11-28; #228 producer provenance.
Inputs: hash-bound specification, original scientific manifest/plan, explicitly
typed original result files and full invocation/readiness lineage, fresh session.
Outputs: exclusive private v2 phase package and replay receipt. Never modifies an
original, supplies a judgment, launches an agent, saves a review or runs scoring.
Actual-clone readiness and independent evidence/tooling review remain separate.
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
import replay_m5_round02_pairs_20261116 as pairs
import run_m5_review_worker_20261116 as worker
import science_source_binding_20261128 as source_binding
import scientific_invocation_20261117 as invocation
import seal_m5_round03_initial_20261116 as seals

from edgemech.census import _read_handle

ROOT = Path(__file__).resolve().parents[2]
# Load the real lazy validation closure before taking import-observed pins.
SOURCE_HELPERS = (rounds, rounds.presentations, rounds.presentations.projection,
                  views, views.original, views.prior, worker, invocation, seals, pairs)
SOURCE_BINDING = source_binding.SourceBinding(globals(), SOURCE_HELPERS)
SCHEMA = "edgemech-scientific-phase-build/v1"
HELPER = "scripts/adhoc/assemble_scientific_phase_20261128.py"
LIMIT = 64 * 1024 * 1024
TEXT = (
    "Audit agreements and disagreements in {{round_id}} under {{output_root}}. "
    "The typed original scientific manifest governs authoring, proof replay and "
    "final scoring. The distinct phase manifest {{manifest_path}} binds launch "
    "inputs only. Preserve both initial seals, every failed or unsupported slot, "
    "and all original identities and evidence versions. Do not infer biological "
    "truth from shared labels, transport success or a source mapping. Preserve "
    "twenty initial canonical pairs and ten separately validated final drafts. "
    "Do not create additional final canonical reviews or replace initial seals. "
    "Independent evidence and tooling review, unchanged calibration thresholds "
    "and actual same-clone readiness remain required. This assembly does not "
    "authorize launch, canonical save or scoring."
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
    with _read_handle(rounds.safe(root, str(relative(path)))) as stream:
        data = stream.read(LIMIT + 1)
    rounds.require(len(data) <= LIMIT, "Input exceeds phase member bound")
    return data


def pin(root, path):
    return {"path": path, "sha256": rounds.digest(raw(root, path))}


def document(root, path):
    return json.loads(raw(root, path), object_pairs_hook=rounds.unique_object)


def bound(root, value):
    rounds.require(isinstance(value, dict) and set(value) == {"path", "sha256"}
                   and pin(root, value["path"]) == value, "Changed or invalid input binding")
    return document(root, value["path"])


def runtime(root):
    root = SOURCE_BINDING.check(invocation.absolute(str(root)))
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args],
                                       text=True, timeout=60).strip()
    rounds.require(git("remote", "get-url", "origin").removesuffix(".git")
                   == "https://github.com/CultureBotAI/EdgeMech", "Wrong origin")
    rounds.require(not git("status", "--porcelain", "--untracked-files=all"),
                   "Commit the complete runtime before live assembly")
    rounds.require(all(line.startswith("H ") for line in git("ls-files", "-v").splitlines()),
                   "Hidden index entries prevent runtime verification")
    execution = worker.execution_inventory(root)
    SOURCE_BINDING.check(root, execution)
    return {"git_head": git("rev-parse", "HEAD"), "execution_files": execution}


def session(root, value, round_id, attempt, typed):
    rounds.require(isinstance(value, dict) and set(value) == {"reviewer_id", "workdir"}
                   and value["reviewer_id"] == "adjudicator", "Explicit adjudicator binding required")
    clone = invocation.absolute(value["workdir"])
    rounds.require(clone != root and not clone.is_relative_to(root)
                   and not root.is_relative_to(clone), "Adjudicator overlaps assembly root")
    for entry in typed["reviewers"]:
        original = bound(root, entry["invocation"])
        previous = invocation.absolute(original["session"]["workdir"])
        rounds.require(not clone.is_relative_to(previous) and not previous.is_relative_to(clone),
                       "Adjudicator overlaps an initial clone")
    fresh = invocation.absolute(str(clone / ".temp" / round_id / attempt / "adjudicator"))
    rounds.require(not fresh.exists() and not fresh.is_symlink(),
                   "Adjudicator session already exists, including ignored entries")
    return {"reviewer_id": "adjudicator", "workdir": str(clone),
            "session_root": str(fresh), "output_root": str(fresh / "worker")}


def plan(root, specification, expected):
    root = SOURCE_BINDING.check(invocation.absolute(str(root)))
    source = pin(root, specification)
    rounds.require(source["sha256"] == expected, "Specification changed")
    spec = document(root, specification)
    rounds.require(isinstance(spec, dict) and set(spec) == {
        "schema", "initial_manifest", "initial_plan", "typed_results", "result_files",
        "attempt_id", "output", "session"} and spec["schema"] == SCHEMA,
        "Invalid phase build specification")
    original = bound(root, spec["initial_manifest"])
    bound(root, spec["initial_plan"])
    initial_plan, _, initial_bindings = invocation.checked_plan(
        root, spec["initial_manifest"]["path"], spec["initial_plan"]["path"])
    rounds.require(initial_plan["phase"] == "blinded_initial_review"
                   and initial_bindings["manifest"] == spec["initial_manifest"],
                   "Original initial scientific package required")
    typed = spec["typed_results"]
    rounds.require(isinstance(typed, dict) and typed.get("initial_manifest")
                   == spec["initial_manifest"] and isinstance(typed.get("reviewers"), list),
                   "Typed results must bind the unchanged original manifest")
    actual = runtime(root)
    rounds.require(actual["git_head"] == typed.get("runtime_git_head"),
                   "Phase runtime must be the exact original commit")
    attempt = spec["attempt_id"]
    rounds.require(isinstance(attempt, str) and re.fullmatch(r"phase-[a-z0-9-]{1,64}", attempt),
                   "Explicit safe phase attempt ID required")
    prefix = str(Path(".temp") / original["round_id"] / attempt)
    rounds.require(str(relative(spec["output"])) == prefix, "Incorrect private phase namespace")
    output = rounds.safe(root, prefix, exists=False)
    rounds.require(not output.exists(), "Output exists; preserve the previous attempt")
    ignored = subprocess.run(["git", "-C", str(root), "check-ignore", "--quiet", "--no-index",
                              prefix], check=False)
    rounds.require(ignored.returncode == 0, "Output must be gitignored")
    files = {item["path"]: copy.deepcopy(item) for item in original["files"]}
    for item in files.values():
        if item["role"] in {"instructions", "scientific_instructions"}:
            item["visibility"] = "coordinator_only"
    originals = set(files)
    rounds.require(isinstance(spec["result_files"], list) and spec["result_files"],
                   "Explicit typed original result files required")
    for item in spec["result_files"]:
        rounds.require(isinstance(item, dict) and set(item) == {"path", "sha256", "role", "visibility"}
                       and item["role"] in invocation.INITIAL_ROLES
                       and item["visibility"] in {"reviewer", "coordinator_only"},
                       "Invalid typed result file")
        path = item["path"]
        rounds.require(path not in files, "Repeated result or original-file override")
        rounds.require(pin(root, path)["sha256"] == item["sha256"], "Result bytes changed")
        files[path] = copy.deepcopy(item)
    planned_session = session(root, spec["session"], original["round_id"], attempt, typed)
    template_path = prefix + "/instructions.json"
    navigation = set(initial_plan["read_paths"]) - set(initial_plan["instruction_paths"])
    navigation.update(path for path, item in files.items()
                      if path not in originals and item["visibility"] == "reviewer")
    phase_plan = {"schema": invocation.ADJUDICATION_PLAN_SCHEMA, "purpose": invocation.PURPOSE,
                  "round_id": original["round_id"], "manifest_path": prefix + "/manifest.json",
                  "phase": "evidence_adjudication", "sessions": [planned_session],
                  "instruction_paths": [template_path],
                  "read_paths": sorted(navigation | {template_path}), "adjudication": typed}
    preview = {"round_id": original["round_id"], "cases": original["cases"],
               "cohort_id": original["cohort_id"], "created_at": utc()}
    if "presentations" in original:
        preview["schema"] = original["schema"]
        preview["presentations"] = original["presentations"]
    # Replay complete seals, identities, original runtimes, readiness lineage and
    # deterministic comparison before reserving any output. This writes nothing.
    invocation.adjudication_inputs(root, phase_plan, preview, files)
    rounds.require(pin(root, specification) == source, "Specification drifted during preflight")
    return {"specification": source, "spec": spec, "original": original,
            "runtime": actual, "files": list(files.values()), "phase_plan": phase_plan,
            "output": prefix, "planned_at_utc": utc(), "scientific_authorization": False}


def flush(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def persist(root, path, value):
    target = rounds.safe(root, str(relative(path)), exists=False)
    data = (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    flush(target.parent)
    rounds.require(raw(root, path) == data, "Persisted readback differs")
    return pin(root, path)


def unchanged(root, planned):
    rounds.require(pin(root, planned["specification"]["path"]) == planned["specification"],
                   "Specification drifted")
    rounds.require(runtime(root) == planned["runtime"], "Runtime drifted")
    for item in planned["files"]:
        rounds.require(pin(root, item["path"])["sha256"] == item["sha256"], "Retained input drifted")
    spec = planned["spec"]
    rounds.verify(root, spec["initial_manifest"]["path"])
    rounds.require(session(root, spec["session"], planned["original"]["round_id"],
                           spec["attempt_id"], spec["typed_results"])
                   == planned["phase_plan"]["sessions"][0], "Session binding drifted")


def assemble(root, specification, expected, *, write=False):
    root = SOURCE_BINDING.check(invocation.absolute(str(root)))
    planned = plan(root, specification, expected)
    unchanged(root, planned)
    if not write:
        return planned
    prefix = planned["output"]
    target = rounds.safe(root, prefix, exists=False)
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    target = rounds.safe(root, prefix, exists=False)
    target.mkdir(mode=0o700)  # Exclusive per-attempt writer; partial failures remain.
    flush(target.parent)
    persist(root, prefix + "/build-plan.json", planned)
    template = persist(root, prefix + "/instructions.json",
                       {"schema": invocation.TEMPLATE_SCHEMA, "text": TEXT})
    plan_pin = persist(root, prefix + "/plan.json", planned["phase_plan"])
    files = [{k: v for k, v in item.items() if k != "sha256"} for item in planned["files"]
             if item["path"] not in {rounds.PROTOCOL, rounds.COHORT, "docs/record-review-profile.md",
                                     "scripts/adhoc/calibration_round_20261116.py"}]
    files += [{"path": template["path"], "role": "instructions", "visibility": "reviewer"},
              {"path": plan_pin["path"], "role": "scientific_instructions"}]
    freeze_config = {
        "round_id": planned["original"]["round_id"], "package_purpose": invocation.PURPOSE,
        "cases": planned["original"]["cases"], "files": files}
    if "presentations" in planned["original"]:
        freeze_config.update({"manifest_schema": planned["original"]["schema"],
                              "presentations": planned["original"]["presentations"]})
    config = persist(root, prefix + "/freeze-config.json", freeze_config)
    unchanged(root, planned)
    rounds.freeze(root, config["path"], planned["phase_plan"]["manifest_path"])
    flush(target)
    _, _, checked = invocation.checked_plan(root, planned["phase_plan"]["manifest_path"],
                                            plan_pin["path"])
    unchanged(root, planned)
    result = {"schema": SCHEMA, "status": "TYPED_PHASE_ASSEMBLED_NOT_LAUNCH_CLEARED",
              "finished_at_utc": utc(), "original_scientific_manifest": planned["spec"]["initial_manifest"],
              "phase_launch_manifest": checked["manifest"], "instructions": checked["instructions"],
              "build_specification": planned["specification"], "runtime": planned["runtime"],
              "actual_adjudicator_readiness": "pending_new_same_clone_production_canary",
              "final_authoring_citation_finalizer_configuration": "separate_required_integration",
              "initial_canonical_pairs_required": 20, "separate_final_drafts_required": 10,
              "scientific_authorization": False, "production_coverage": 0,
              "live_saves": 0, "scoring_runs": 0, "agents_launched": 0}
    persist(root, prefix + "/assembly-receipt.json", result)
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
