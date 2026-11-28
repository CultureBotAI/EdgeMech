#!/usr/bin/env python3
"""Compile a separate, reviewable source-freeze configuration, UTC 2026-11-28.

Purpose: issues220/228; keep historical engineering pins separate from the
current science runtime. Inputs: exact specification, original manifest, retained
staging index, routing note and committed local runtime. Outputs: an exclusive
private configuration, full disposition mapping and receipt. This compiler never
freezes a manifest, creates reviewers, retrieves evidence, SAVE-s or scores.
All current input navigation remains coordinator-only pending content review.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
from pathlib import Path

import assemble_scientific_package_20261128 as base

ROOT = Path(__file__).resolve().parents[2]
HELPER = "scripts/adhoc/compile_science_source_inputs_20261128.py"
SCHEMA = "edgemech-science-source-inputs/v1"
SOURCE_HELPERS = (base, *base.SOURCE_HELPERS)
SOURCE_BINDING = base.source_binding.SourceBinding(globals(), SOURCE_HELPERS)
ACTIONS = {"retain_input", "historical_only", "bind_current_runtime"}
FORBIDDEN_RETAIN = {
    "instructions", "scientific_instructions", "reviewer_view", "view_receipt",
    "proof_adapter", "protocol", "cohort", "profile", "round_helper",
    *base.invocation.INITIAL_ROLES,
}
NEUTRAL = (
    "Coordinator-only source-input preparation. Preserve the original occurrences, "
    "endpoint roles, source versions, uncertainty, contrary evidence and exposure. "
    "This configuration does not supply expected labels, reviewer instructions, "
    "evidence sufficiency, generation-lineage proof or calibration approval. "
    "Retained producer claims and bounded method results remain attributed to their "
    "sources. Independent content/navigation review and a separately reviewed native "
    "source freeze are required. Do not launch reviewers, save reviews or score."
)


def require(value, message):
    base.rounds.require(value, message)


def exact_pin(root, pin):
    require(isinstance(pin, dict) and set(pin) == {"path", "sha256"}, "Exact pin required")
    require(isinstance(pin["sha256"], str)
            and re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]), "Invalid SHA256")
    require(base.binding(root, pin["path"]) == pin, "Bound input changed")
    return base.raw(root, pin["path"])


def staging_index(payload):
    """Read the retained sha256sum index, without re-enumerating/copying its tree."""
    result = {}
    for line in payload.decode("utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, "Invalid retained staging index row")
        sha, path = match.groups()
        base.relative(path)
        require(path not in result, "Duplicate staging path")
        result[path] = sha
    require(result, "Empty retained staging index")
    return result


def historical_files(manifest):
    require(isinstance(manifest, dict) and manifest.get("schema") == base.rounds.SCHEMA,
            "Invalid original manifest")
    require(isinstance(manifest.get("files"), list), "Missing original files")
    files, ids = {}, set()
    for item in manifest["files"]:
        require(isinstance(item, dict), "Invalid original file row")
        path = str(base.relative(item["path"]))
        require(path not in files, "Repeated original file")
        require(isinstance(item.get("sha256"), str)
                and re.fullmatch(r"[0-9a-f]{64}", item["sha256"]), "Invalid original pin")
        base.rounds.text(item.get("role"), "original role")
        if item["role"] == "authority":
            base.rounds.text(item.get("version"), "original authority version")
        evidence = item.get("evidence_ids", [])
        require(isinstance(evidence, list), "Invalid original evidence IDs")
        for eid in evidence:
            base.rounds.text(eid, "original evidence ID")
            require(eid not in ids, "Repeated original evidence ID")
            ids.add(eid)
        files[path] = item
    return files, ids


def cases_and_required(root, manifest, files, evidence):
    # Deliberately do not verify the old runtime or reuse its historical views.
    _, cohort = base.rounds.baseline(root)
    originals = {case["case_id"]: case for case in cohort["cases"]}
    require(isinstance(manifest.get("cases"), list), "Missing original cases")
    cases, mapping, seen, required = [], [], set(), set()
    for case in manifest["cases"]:
        cid = case["case_id"]
        require(cid in originals and cid not in seen, "Unknown/repeated original case")
        seen.add(cid)
        for key in ("occurrence_id", "original_assertion", "endpoints"):
            require(case[key] == originals[cid][key], "Original case identity changed")
        ids = case["evidence_ids"]
        require(isinstance(ids, list) and all(isinstance(eid, str) for eid in ids)
                and len(ids) == len(set(ids)) and set(ids) <= evidence,
                "Invalid original case evidence")
        packet_path = case["packet_path"]
        require(packet_path in files, "Original packet is not pinned")
        exact_pin(root, {"path": packet_path, "sha256": files[packet_path]["sha256"]})
        packet = base.document(root, packet_path)
        require(packet["occurrence_id"] == case["occurrence_id"], "Wrong original packet")
        base.rounds.packet_scope(packet, originals[cid])
        required.add(packet_path)
        for pin in packet["inputs"].values():
            require(pin["path"] in files and files[pin["path"]]["sha256"] == pin["sha256"],
                    "Packet input differs from original manifest")
            exact_pin(root, pin)
            required.add(pin["path"])
        base.rounds.validate_packet(packet, root=root)
        new_case = copy.deepcopy(case)
        old_view = new_case.pop("reviewer_view_path", None)
        require(old_view is None or old_view in files, "Unpinned historical view")
        cases.append(new_case)
        mapping.append({"case_id": cid, "historical_reviewer_view_path": old_view,
                        "new_reviewer_view_path": None,
                        "disposition": "omit_historical_view_generate_new_v4_in_initial_builder"})
    require(seen == originals.keys(), "Every original case is required")
    required |= {path for path, pin in files.items() if pin.get("evidence_ids")
                 or pin["role"] in {"authority", "evidence", "source_witness"}}
    return cases, mapping, required


def plan(root, spec_path, expected_sha):
    root = SOURCE_BINDING.check(base.invocation.absolute(str(root)))
    spec_pin = {"path": spec_path, "sha256": expected_sha}
    exact_pin(root, spec_pin)
    spec = base.document(root, spec_path)
    require(isinstance(spec, dict) and set(spec) == {
        "schema", "source_id", "output", "historical_manifest", "routing",
        "staging_index", "expected_runtime_head", "decisions"} and spec["schema"] == SCHEMA,
        "Invalid source-input specification")
    source_id = spec["source_id"]
    require(isinstance(source_id, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{7,95}", source_id),
            "Invalid fresh source ID")
    output = str(base.relative(spec["output"]))
    require(output == f".temp/{source_id}/source-inputs", "Output must be private source namespace")
    target = base.rounds.safe(root, output, exists=False)
    require(not target.exists(), "Output exists; preserve the previous attempt")
    ignored = base.subprocess.run(["git", "-C", str(root), "check-ignore", "--quiet",
                                   "--no-index", output], check=False)
    require(ignored.returncode == 0, "Output must be gitignored")
    runtime = base.runtime(root)
    SOURCE_BINDING.check(root, runtime["execution_files"])
    require(runtime["git_head"] == spec["expected_runtime_head"], "Expected runtime HEAD differs")
    for key in ("historical_manifest", "routing", "staging_index"):
        exact_pin(root, spec[key])
    old = base.document(root, spec["historical_manifest"]["path"])
    require(source_id != old.get("round_id"), "New source ID must differ from historical round")
    files, ids = historical_files(old)
    indexed = staging_index(base.raw(root, spec["staging_index"]["path"]))
    for path, sha in indexed.items():
        exact_pin(root, {"path": path, "sha256": sha})
        if path in files:
            require(files[path]["sha256"] == sha, "Staging index contradicts historical pin")
    cases, view_mapping, required = cases_and_required(root, old, files, ids)
    runtime_files = {pin["path"]: pin["sha256"] for pin in runtime["execution_files"]}
    # Issue251: this insertion order later becomes the authoritative files list.
    # Preserve historical rows; make added runtime members stable across processes.
    for path in sorted(base.rounds.RUNTIME_PATHS | base.FIXED | {"pyproject.toml", "uv.lock"}):
        runtime_files[path] = base.binding(root, path)["sha256"]
    require(isinstance(spec["decisions"], list), "Explicit historical dispositions required")
    decisions, retained = {}, {}
    for decision in spec["decisions"]:
        require(isinstance(decision, dict) and set(decision) == {
            "path", "sha256", "action", "rationale"}, "Invalid historical disposition")
        path = decision["path"]
        require(path in files and path not in decisions, "Unknown/repeated historical disposition")
        require(decision["sha256"] == files[path]["sha256"], "Historical disposition pin changed")
        base.rounds.text(decision["rationale"], "disposition rationale")
        action = decision["action"]
        require(action in ACTIONS, "Unknown historical disposition action")
        if path in runtime_files:
            require(action == "bind_current_runtime", "Historical runtime cannot become current input")
        if action == "bind_current_runtime":
            require(path in runtime_files and not files[path].get("evidence_ids"),
                    "Runtime replacement requires a current runtime member without evidence IDs")
        elif action == "retain_input":
            require(files[path]["role"] not in FORBIDDEN_RETAIN,
                    "Historical instructions/views/runtime cannot be retained as current inputs")
            require(indexed.get(path) == files[path]["sha256"], "Retained input absent from staging index")
            retained[path] = {**files[path], "visibility": "coordinator_only"}
        require(path not in required or action == "retain_input", "Required original evidence/input lost")
        decisions[path] = {**copy.deepcopy(decision), "original": copy.deepcopy(files[path]),
                           "current_runtime_sha256": runtime_files.get(path)}
    require(decisions.keys() == files.keys(), "Every historical member needs an explicit disposition")
    require(required <= retained.keys(), "Required original evidence/input lost")
    # Preserve all aliases/IDs: same SHA is never a reason to collapse rows.
    selected_ids = [eid for pin in retained.values() for eid in pin.get("evidence_ids", [])]
    require(set(selected_ids) == ids and len(selected_ids) == len(ids), "Original evidence IDs lost")
    for path, sha in runtime_files.items():
        if path not in base.FIXED:
            retained[path] = {"path": path, "sha256": sha, "role": "proof_adapter",
                              "visibility": "coordinator_only"}
    return {"schema": SCHEMA, "specification": spec_pin, "spec": spec,
            "planned_at_utc": base.utc(), "runtime": runtime,
            "runtime_pins": runtime_files, "historical_round_id": old["round_id"],
            "files": list(retained.values()), "cases": cases, "view_mapping": view_mapping,
            "historical_dispositions": list(decisions.values()), "staging_members": indexed,
            "original_evidence_ids": sorted(ids), "scientific_authorization": False,
            "source_freeze_executed": False, "live_saves": 0, "scoring_runs": 0}


def verify_unchanged(root, planned):
    # A complete second plan rechecks committed runtime, all retained bytes,
    # packet replay and decision mapping; do not compare observational timestamps.
    current = plan(root, planned["specification"]["path"], planned["specification"]["sha256"])
    require({k: v for k, v in current.items() if k != "planned_at_utc"}
            == {k: v for k, v in planned.items() if k != "planned_at_utc"}, "Source plan changed")


def compile_inputs(root, spec_path, expected_sha, *, write=False):
    root = SOURCE_BINDING.check(base.invocation.absolute(str(root)))
    planned = plan(root, spec_path, expected_sha)
    if not write:
        return planned
    verify_unchanged(root, planned)
    output = planned["spec"]["output"]
    base.reserve(root, output)
    plan_pin = base.persist(root, output, "compilation-plan.json", planned)
    files = copy.deepcopy(planned["files"])
    for key in ("historical_manifest", "routing", "staging_index"):
        suffix = ".txt" if key == "staging_index" else ".json"
        pin = base.persist(root, output, key + suffix,
                           payload=base.raw(root, planned["spec"][key]["path"]))
        files.append({**pin, "role": "source_input_provenance", "visibility": "coordinator_only"})
    instructions = base.persist(root, output, "instructions.json", {"text": NEUTRAL})
    files.append({**instructions, "role": "instructions", "visibility": "coordinator_only"})
    config = base.persist(root, output, "freeze-config.json", {
        "round_id": planned["spec"]["source_id"],
        "package_purpose": base.invocation.PURPOSE, "files": files, "cases": planned["cases"]})
    # The reserved output prevents another plan. Verify each previously accepted
    # pin and runtime without pretending a second writer may reuse this attempt.
    for pin in [plan_pin, config, planned["specification"], *[planned["spec"][key]
                for key in ("historical_manifest", "routing", "staging_index")],
                *[{"path": p, "sha256": s} for p, s in planned["staging_members"].items()],
                *[{"path": p, "sha256": s} for p, s in planned["runtime_pins"].items()],
                *[{"path": item["path"], "sha256": item["sha256"]} for item in files]]:
        exact_pin(root, pin)
    require(base.runtime(root) == planned["runtime"], "Runtime changed during compilation")
    SOURCE_BINDING.check(root, planned["runtime"]["execution_files"])
    result = {"schema": SCHEMA, "status": "CONFIGURATION_COMPILED_NOT_FROZEN_OR_SCIENCE_READY",
              "finished_at_utc": base.utc(), "configuration": config,
              "plan": plan_pin,
              "specification": planned["specification"], "runtime": planned["runtime"],
              "historical_manifest": planned["spec"]["historical_manifest"],
              "scientific_authorization": False, "source_freeze_executed": False,
              "production_coverage": 0, "live_saves": 0, "scoring_runs": 0,
              "next_gate": "Independent exact input/content review and separately reviewed native freeze"}
    base.persist(root, output, "compilation-receipt.json", result)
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
    print(json.dumps(compile_inputs(args.root, args.specification, args.specification_sha256,
                                    write=args.write), indent=2))


if __name__ == "__main__":
    main()
