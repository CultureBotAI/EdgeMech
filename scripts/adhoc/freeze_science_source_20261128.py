#!/usr/bin/env python3
"""Enforce compiled expected pins around native source freeze, UTC 2026-11-28.

Purpose: issues220/228; native freeze recomputes, rather than enforces, declared
hashes. Inputs: independently reviewed compiler receipt SHA and its exact local
lineage, committed executing runtime and original cohort. Outputs: read-only plan
or one exclusive private native manifest/replay/receipt attempt. No retrieval,
reviewer launch, canonical SAVE, scoring or scientific authorization. Preserves
partial failures; this is a cooperating-workspace guard, not hostile OS isolation.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
from datetime import datetime
from pathlib import Path

import compile_science_source_inputs_20261128 as compiler

base = compiler.base
ROOT = Path(__file__).resolve().parents[2]
HELPER = "scripts/adhoc/freeze_science_source_20261128.py"
SCHEMA = "edgemech-science-source-freeze/v1"
SOURCE_HELPERS = (compiler, *compiler.SOURCE_HELPERS)
SOURCE_BINDING = base.source_binding.SourceBinding(globals(), SOURCE_HELPERS)
FIXED_ROLES = ((base.rounds.PROTOCOL, "protocol"), (base.rounds.COHORT, "cohort"),
               ("docs/record-review-profile.md", "profile"),
               ("scripts/adhoc/calibration_round_20261116.py", "round_helper"))


def require(value, message):
    base.rounds.require(value, message)


def bound_document(root, pin):
    return json.loads(compiler.exact_pin(root, pin), object_pairs_hook=base.rounds.unique_object)


def compiled_state(root, receipt_path, expected_sha):
    """Read only; bind the reviewed compiler output, not a newly invented config."""
    root = SOURCE_BINDING.check(base.invocation.absolute(str(root)))
    receipt_pin = {"path": receipt_path, "sha256": expected_sha}
    receipt = bound_document(root, receipt_pin)
    require(receipt.get("schema") == compiler.SCHEMA and receipt.get("status")
            == "CONFIGURATION_COMPILED_NOT_FROZEN_OR_SCIENCE_READY", "Incomplete compiler receipt")
    require(receipt.get("scientific_authorization") is False
            and receipt.get("source_freeze_executed") is False
            and all(receipt.get(k) == 0 for k in ("live_saves", "scoring_runs", "production_coverage")),
            "Compiler scope changed")
    compiled = bound_document(root, receipt["plan"])
    spec = bound_document(root, receipt["specification"])
    require(compiled["schema"] == compiler.SCHEMA and compiled["spec"] == spec
            and compiled["specification"] == receipt["specification"], "Compiler specification lineage differs")
    source_id = spec["source_id"]
    prefix = str(base.relative(spec["output"]))
    require(prefix == f".temp/{source_id}/source-inputs", "Compiler namespace differs")
    require(receipt_path == prefix + "/compilation-receipt.json"
            and receipt["plan"]["path"] == prefix + "/compilation-plan.json"
            and receipt["configuration"]["path"] == prefix + "/freeze-config.json",
            "Compiler output locator differs")
    require(receipt["historical_manifest"] == spec["historical_manifest"], "Historical lineage differs")
    runtime = base.runtime(root)
    SOURCE_BINDING.check(root, runtime["execution_files"])
    require(runtime == receipt["runtime"] == compiled["runtime"]
            and runtime["git_head"] == spec["expected_runtime_head"], "Compiled runtime changed")
    runtime_pins = {p["path"]: p["sha256"] for p in runtime["execution_files"]}
    for path in base.rounds.RUNTIME_PATHS | base.FIXED | {"pyproject.toml", "uv.lock"}:
        runtime_pins[path] = base.binding(root, path)["sha256"]
    require(runtime_pins == compiled["runtime_pins"], "Compiled runtime pins differ")
    inputs = [receipt_pin, receipt["plan"], receipt["configuration"], receipt["specification"]]
    files = copy.deepcopy(compiled["files"])
    for key in ("historical_manifest", "routing", "staging_index"):
        original = compiler.exact_pin(root, spec[key])
        copy_path = prefix + "/" + key + (".txt" if key == "staging_index" else ".json")
        copy_pin = {"path": copy_path, "sha256": spec[key]["sha256"]}
        require(compiler.exact_pin(root, copy_pin) == original, "Compiler provenance copy differs")
        inputs.extend((spec[key], copy_pin))
        files.append({**copy_pin, "role": "source_input_provenance", "visibility": "coordinator_only"})
    indexed = compiler.staging_index(base.raw(root, spec["staging_index"]["path"]))
    require(indexed == compiled["staging_members"], "Compiler staging mapping differs")
    for pins in (runtime_pins, indexed):
        inputs.extend({"path": path, "sha256": sha} for path, sha in pins.items())
    instruction = base.binding(root, prefix + "/instructions.json")
    require(bound_document(root, instruction) == {"text": compiler.NEUTRAL}, "Compiler instructions changed")
    files.append({**instruction, "role": "instructions", "visibility": "coordinator_only"})
    config = bound_document(root, receipt["configuration"])
    require(config == {"round_id": source_id, "package_purpose": base.invocation.PURPOSE,
                       "files": files, "cases": compiled["cases"]}, "Compiled configuration differs")
    require(all("reviewer_view_path" not in case for case in config["cases"]),
            "Historical reviewer views are not current source inputs")
    fixed = [{"path": path, "sha256": runtime_pins[path], "role": role}
             for path, role in FIXED_ROLES]
    expected_files = fixed + files
    require(len({row["path"] for row in expected_files}) == len(expected_files), "Duplicate expected member")
    inputs.extend({"path": row["path"], "sha256": row["sha256"]} for row in expected_files)
    pins = {}
    for pin in inputs:
        require(pin["path"] not in pins or pins[pin["path"]] == pin["sha256"], "Conflicting expected pins")
        compiler.exact_pin(root, pin)
        pins[pin["path"]] = pin["sha256"]
    # Immutable preregistration is checked by native code, not replaced by receipt claims.
    protocol, _ = base.rounds.baseline(root)
    expected_manifest = {
        "schema": base.rounds.SCHEMA, "round_id": source_id, "cohort_id": protocol["cohort_id"],
        "files": expected_files, "cases": config["cases"], "scientific_status": "unassessed",
        "thresholds_changed": False, "scope": "input_freeze_not_evidence_entailment_or_calibration_pass",
        "package_purpose": base.invocation.PURPOSE}
    return {"schema": SCHEMA, "compiler_receipt": receipt_pin, "configuration": receipt["configuration"],
            "compilation_plan": receipt["plan"], "specification": receipt["specification"],
            "runtime": runtime, "expected_inputs": pins, "expected_manifest": expected_manifest,
            "output": f".temp/{source_id}/source-freeze", "scientific_authorization": False,
            "production_coverage": 0, "live_saves": 0, "scoring_runs": 0}


def recheck(root, planned):
    pin = planned["compiler_receipt"]
    require(compiled_state(root, pin["path"], pin["sha256"]) == planned, "Source freeze plan changed")


def plan(root, receipt_path, expected_sha):
    planned = compiled_state(root, receipt_path, expected_sha)
    target = base.rounds.safe(root, planned["output"], exists=False)
    require(not target.exists(), "Attempt exists; preserve and inspect, never retry")
    ignored = base.subprocess.run(["git", "-C", str(root), "check-ignore", "--quiet", "--no-index",
                                   planned["output"]], check=False)
    require(ignored.returncode == 0, "Source freeze output must be gitignored")
    return planned


def inspect_manifest(root, path, planned, result):
    pin = base.binding(root, path)
    require(result == {"path": path, "manifest_sha256": pin["sha256"]}, "Native freeze result differs")
    manifest = bound_document(root, pin)
    created = manifest.pop("created_at", None)
    require(isinstance(created, str) and datetime.fromisoformat(created).utcoffset() is not None,
            "Native creation time is missing or naive")
    require(manifest == planned["expected_manifest"], "Native manifest differs from compiled expectations")
    return pin


def flush_manifest(root, path):
    # Readback uses the maintained nonblocking regular-file handle. Native code
    # already fsyncs the file; explicitly flush its containing directory as well.
    target = base.rounds.safe(root, path)
    with base._read_handle(target) as handle:
        os.fsync(handle.fileno())
    directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def freeze_source(root, receipt_path, expected_sha, *, write=False):
    root = SOURCE_BINDING.check(base.invocation.absolute(str(root)))
    planned = plan(root, receipt_path, expected_sha)
    if not write:
        return planned
    recheck(root, planned)
    output = planned["output"]
    base.reserve(root, output)  # One writer for this compiler receipt/source ID.
    try:
        plan_pin = base.persist(root, output, "freeze-plan.json", planned)
        recheck(root, planned)  # Includes runtime/ownership immediately before native mutation.
        path = output + "/source-manifest.json"
        started = base.utc()
        native = base.rounds.freeze(root, planned["configuration"]["path"], path)
        finished = base.utc()
        flush_manifest(root, path)
        manifest_pin = inspect_manifest(root, path, planned, native)
        recheck(root, planned)
        native_pin = base.persist(root, output, "native-freeze.json", {
            "started_at_utc": started, "finished_at_utc": finished, "returned": native})
        replay = base.rounds.verify(root, path)
        require(replay["manifest_sha256"] == manifest_pin["sha256"]
                and replay["input_hashes_verified"] == len(planned["expected_manifest"]["files"])
                and [row["case_id"] for row in replay["packet_replay"]]
                == [row["case_id"] for row in planned["expected_manifest"]["cases"]],
                "Native replay result differs")
        replay_pin = base.persist(root, output, "native-verification.json", replay)
        recheck(root, planned)
        require(inspect_manifest(root, path, planned, native) == manifest_pin, "Manifest readback changed")
        for pin in (plan_pin, native_pin, replay_pin):
            compiler.exact_pin(root, pin)
        result = {"schema": SCHEMA, "status": "SOURCE_FROZEN_AND_REPLAYED_NOT_SCIENCE_READY",
                  "finished_at_utc": base.utc(), "compiler_receipt": planned["compiler_receipt"],
                  "configuration": planned["configuration"], "plan": plan_pin, "manifest": manifest_pin,
                  "native_freeze": native_pin, "native_verification": replay_pin, "runtime": planned["runtime"],
                  "scientific_authorization": False, "source_freeze_executed": True,
                  "production_coverage": 0, "live_saves": 0, "scoring_runs": 0,
                  "scope": "exact_input_freeze_and_packet_replay_only_not_navigation_or_scientific_approval"}
        base.persist(root, output, "completion.json", result)
        return result
    except BaseException as error:
        # A complete-looking manifest/marker after late failure is preserved for
        # inspection. No overwrite, cleanup, retry or invented success follows.
        base.persist(root, output, "failure.json", {"failed_at_utc": base.utc(),
                     "error_type": type(error).__name__, "partial_attempt_preserved": True})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--compiler-receipt", required=True)
    parser.add_argument("--compiler-receipt-sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(freeze_source(args.root, args.compiler_receipt, args.compiler_receipt_sha256,
                                  write=args.write), indent=2))


if __name__ == "__main__":
    main()
