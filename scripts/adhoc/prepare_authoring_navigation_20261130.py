#!/usr/bin/env python3
"""Compile a neutral authoring-navigation successor without changing a runtime.

Purpose/date: #220/#267 authoring interface; #228 provenance, 2026-11-30.
Inputs: hash-pinned original manifest/plan and seven named neutral assets.
Outputs: exclusive private intake bundle and freeze/config/plan candidates.
The unchanged native freezer and invocation consumer must validate after intake.
No source retrieval, reviewer launch, evidence judgment, SAVE, seal or scoring.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from edgemech.census import _read_handle

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "edgemech-authoring-navigation-successor/v1"
MAX_BYTES = 64 * 1024 * 1024
LOADED_SOURCE = Path(__file__).read_bytes()
PROTOCOL = "artifacts/edge-calibration-20261115/protocol.json"
FIXED = {PROTOCOL, "artifacts/edge-calibration-20261115/cohort.json",
         "docs/record-review-profile.md", "scripts/adhoc/calibration_round_20261116.py"}
ASSETS = {
    "schema": ("legacy", "schema/record_review.yaml", "canonical-schema.yaml", "authoring_schema"),
    "profile": ("legacy", "docs/record-review-profile.md", "occurrence-profile.md", "authoring_profile"),
    "guide": ("legacy", "scripts/adhoc/m5_review_20261116/round03-authoring.md",
              "authoring.md", "authoring_guide"),
    "rubric": ("legacy", "scripts/adhoc/m5_review_20261116/round03-neutral-rubric.md",
               "categorical-rubric.md", "authoring_rubric"),
    "blank_spec": ("asset", "scripts/adhoc/m5_review_20261130/blank-spec.json",
                  "blank-spec.json", "authoring_template"),
    "blank_proofs": ("asset", "scripts/adhoc/m5_review_20261130/blank-proof-templates.json",
                    "blank-proof-templates.json", "authoring_template"),
    "instructions": ("asset", "scripts/adhoc/m5_review_20261130/first-case-instructions.json",
                     "instructions.json", "instructions"),
}


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: require(False, "Nonfinite JSON"))


def relative(value):
    require(isinstance(value, str) and value and "\\" not in value, "Invalid relative path")
    path = Path(value)
    require(not path.is_absolute() and ".." not in path.parts and str(path) == value
            and value != ".", "Unsafe relative path")
    return path


def absolute(value, *, directory=False):
    require(isinstance(value, str), "Absolute path required")
    path = Path(value)
    require(path.is_absolute() and str(path) == str(path.resolve())
            and not any(p.is_symlink() for p in (path, *path.parents)),
            "Noncanonical or symlink path")
    if directory:
        require(path.is_dir(), "Missing root directory")
    return path


def read(path):
    require(not any(p.is_symlink() for p in (path, *path.parents)), "Symlink input")
    with _read_handle(path) as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(0 < len(raw) <= MAX_BYTES, "Empty or oversized input")
    return raw


def pin_read(root, pin, inputs):
    require(isinstance(pin, dict) and set(pin) == {"path", "sha256"}, "Exact pin required")
    path = root / relative(pin["path"])
    require(isinstance(pin["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]),
            "Invalid digest")
    raw = read(path)
    require(sha(raw) == pin["sha256"], "Pinned input changed")
    require(str(path) not in inputs or inputs[str(path)] == sha(raw),
            "Conflicting pins for one input")
    inputs[str(path)] = sha(raw)
    return raw


def compile_bundle(request_path, request_sha256, *, existing_output=False):
    request_path = absolute(str(request_path))
    request_raw = read(request_path)
    require(sha(request_raw) == request_sha256, "Request changed")
    request = parse(request_raw)
    require(isinstance(request, dict) and set(request) == {
        "schema", "package_id", "legacy_root", "asset_root", "output_root",
        "original_manifest", "original_instruction_plan", "assets", "reviewers"},
        "Invalid request fields")
    require(request["schema"] == SCHEMA, "Invalid request schema")
    legacy = absolute(request["legacy_root"], directory=True)
    asset = absolute(request["asset_root"], directory=True)
    require(asset == ROOT, "Asset root differs from executing source")
    output = absolute(request["output_root"])
    require(output.is_relative_to(asset / ".temp") and output != asset / ".temp",
            "Output must be private beneath this source checkout")
    if not existing_output:
        require(not output.exists() and not output.is_symlink(), "Preserve existing attempt")
    require(read(Path(__file__)) == LOADED_SOURCE, "Executed compiler source changed")
    inputs = {str(request_path): sha(request_raw), str(Path(__file__)): sha(LOADED_SOURCE)}
    manifest_raw = pin_read(legacy, request["original_manifest"], inputs)
    manifest = parse(manifest_raw)
    old_plan = parse(pin_read(legacy, request["original_instruction_plan"], inputs))
    require(manifest.get("schema") in {"edgemech-calibration-round/v1",
                                      "edgemech-calibration-round/v2"}
            and manifest.get("package_purpose") == "scientific_calibration_candidate",
            "Expected original scientific manifest")
    pid = request["package_id"]
    require(isinstance(pid, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{7,95}", pid)
            and pid != manifest.get("round_id"), "Fresh registered package ID required")
    require(old_plan.get("round_id") == manifest["round_id"]
            and old_plan.get("manifest_path") == request["original_manifest"]["path"]
            and old_plan.get("phase") == "blinded_initial_review", "Original plan differs")
    members = manifest["files"]
    require(isinstance(members, list) and all(isinstance(m, dict) for m in members),
            "Invalid original members")
    indexed = {str(relative(m["path"])): m for m in members}
    require(len(indexed) == len(members) and FIXED <= indexed.keys(), "Invalid member set")
    # #267 ORIGINAL-SCIENTIFIC-MEMBER-REBIND-001: native freeze computes
    # current digests. A pinned envelope alone cannot preserve member identity.
    for member in members:
        pin_read(legacy, {key: member[key] for key in ("path", "sha256")}, inputs)
    require(indexed.get(request["original_instruction_plan"]["path"], {}).get("sha256")
            == request["original_instruction_plan"]["sha256"], "Unpinned original plan")
    require(set(old_plan["read_paths"]) == {PROTOCOL} | {
        m["path"] for m in members if m.get("visibility") == "reviewer"},
        "Original navigation differs")
    require(set(old_plan["instruction_paths"]) == {
        m["path"] for m in members if m.get("role") == "instructions"
        and m.get("visibility") == "reviewer"}, "Original instructions differ")
    cases = manifest["cases"]
    require(isinstance(cases, list) and len(cases) == 10
            and len({case["case_id"] for case in cases}) == 10, "Ten original cases required")
    require("fresh-47" in {case["case_id"] for case in cases}, "Missing first case")
    prefix = ".temp/" + pid + "/package"
    future_manifest = prefix + "/initial-manifest.json"
    future_plan = prefix + "/initial-plan.json"
    sessions = []
    require(isinstance(request["reviewers"], list) and len(request["reviewers"]) == 2,
            "Two reviewer bindings required")
    for rid, item in zip(("reviewer-a", "reviewer-b"), request["reviewers"], strict=True):
        require(isinstance(item, dict) and set(item) == {"reviewer_id", "workdir"}
                and item["reviewer_id"] == rid, "Reviewer identity/order differs")
        root = absolute(item["workdir"], directory=True)
        session = root / ".temp" / pid / rid
        require(not session.exists() and not session.is_symlink(), "Occupied reviewer session")
        sessions.append({"reviewer_id": rid, "workdir": str(root),
                         "session_root": str(session), "output_root": str(session / "worker")})
    left, right = (Path(s["workdir"]) for s in sessions)
    require(not left.is_relative_to(right) and not right.is_relative_to(left),
            "Reviewer roots must be distinct and nonoverlapping")
    require(isinstance(request["assets"], dict) and set(request["assets"]) == set(ASSETS),
            "Complete neutral asset pins required")
    files = {m["path"]: copy.deepcopy(m) for m in members if m["path"] not in FIXED}
    for member in files.values():
        if member["role"] in {"instructions", "scientific_instructions"}:
            require(not member.get("evidence_ids"), "Instructions cannot carry evidence IDs")
            member["visibility"] = "coordinator_only"
    payloads = {}
    for name, (origin, source, filename, role) in ASSETS.items():
        raw = pin_read(legacy if origin == "legacy" else asset,
                       {"path": source, "sha256": request["assets"][name]}, inputs)
        target = prefix + "/authoring/" + filename
        require(target not in indexed, "Neutral asset collides with original input")
        payloads[target] = raw
        files[target] = {"path": target, "role": role, "visibility": "reviewer"}
    prior = prefix + "/retained-prior-manifest.json"
    require(prior not in indexed and future_plan not in indexed
            and future_manifest not in indexed, "Successor collides with original input")
    payloads[prior] = manifest_raw
    files[prior] = {"path": prior, "role": "prior_package_provenance",
                    "visibility": "coordinator_only"}
    instruction = prefix + "/authoring/instructions.json"
    plan = {"schema": "edgemech-scientific-instructions/v1",
            "purpose": "scientific_calibration_candidate", "round_id": pid,
            "manifest_path": future_manifest, "phase": "blinded_initial_review",
            "instruction_paths": [instruction],
            "read_paths": sorted({PROTOCOL} | {p for p, m in files.items()
                                             if m.get("visibility") == "reviewer"}),
            "sessions": sessions}
    payloads[future_plan] = encode(plan)
    files[future_plan] = {"path": future_plan, "role": "scientific_instructions"}
    config = {"round_id": pid, "package_purpose": "scientific_calibration_candidate",
              "files": list(files.values()), "cases": copy.deepcopy(cases)}
    if manifest["schema"] == "edgemech-calibration-round/v2":
        config.update({"manifest_schema": manifest["schema"],
                       "presentations": copy.deepcopy(manifest["presentations"])})
    payloads[prefix + "/freeze-config.json"] = encode(config)
    plan_record = {"schema": SCHEMA, "request_sha256": request_sha256,
                   "package_id": pid, "output_root": str(output),
                   "original_manifest": request["original_manifest"],
                   "original_instruction_plan": request["original_instruction_plan"],
                   "inputs": [{"path": p, "sha256": digest}
                              for p, digest in sorted(inputs.items())],
                   "original_members": copy.deepcopy(members),
                   "files": [{"path": p, "sha256": sha(b), "bytes": len(b)}
                             for p, b in sorted(payloads.items())],
                   "future_manifest": future_manifest, "future_plan": future_plan,
                   "native_freeze_required": True, "native_invocation_check_required": True,
                   "original_successor_member_comparison_required": True,
                   "readiness_reuse": "Exact old package binding differs; do not restamp receipts.",
                   "scientific_authorization": False, "live_saves": 0, "scoring_runs": 0}
    return plan_record, payloads, inputs


def flush(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def exclusive(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    require(not any(p.is_symlink() for p in (path, *path.parents)), "Symlink output")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    flush(path.parent)
    require(read(path) == raw, "Output readback differs")


def prepare(request_path, request_sha256, *, write=False, expected_plan_sha256=None):
    planned, payloads, inputs = compile_bundle(request_path, request_sha256)
    planned_bytes = encode(planned)
    if not write:
        return {"plan": planned, "plan_sha256": sha(planned_bytes), "mutation": False}
    require(expected_plan_sha256 == sha(planned_bytes), "Reviewed plan differs")
    require(all(sha(read(Path(p))) == digest for p, digest in inputs.items()),
            "Input drift before write")
    output = Path(planned["output_root"])
    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    absolute(str(output.parent), directory=True)
    output.mkdir(mode=0o700)
    flush(output.parent)
    exclusive(output / "plan.json", planned_bytes)
    for path, raw in payloads.items():
        exclusive(output / "files" / relative(path), raw)
    require(all(sha(read(Path(p))) == digest for p, digest in inputs.items()),
            "Input drift after write")
    result = {**planned, "status": "INTAKE_BUNDLE_ONLY_NOT_FROZEN_OR_READY",
              "finished_at_utc": datetime.now(timezone.utc).isoformat(),
              "producer_sha256": sha(read(Path(__file__))), "plan_sha256": sha(planned_bytes)}
    exclusive(output / "completion.json", encode(result))
    return result


def verify_frozen(request_path, request_sha256, root, manifest_path, expected_plan_sha256):
    """Read-only exact original/successor comparison; not a native replay substitute."""
    planned, payloads, inputs = compile_bundle(request_path, request_sha256,
                                               existing_output=True)
    require(sha(encode(planned)) == expected_plan_sha256, "Reviewed plan differs")
    output = Path(planned["output_root"])
    completion = parse(read(output / "completion.json"))
    require(completion.get("plan_sha256") == expected_plan_sha256
            and completion.get("status") == "INTAKE_BUNDLE_ONLY_NOT_FROZEN_OR_READY",
            "Missing completed preparation")
    root = absolute(str(root), directory=True)
    require(manifest_path == planned["future_manifest"], "Wrong successor manifest path")
    raw = read(root / relative(manifest_path))
    successor = parse(raw)
    prefix = str(Path(manifest_path).parent)
    config = parse(payloads[prefix + "/freeze-config.json"])
    original = parse(payloads[prefix + "/retained-prior-manifest.json"])
    expected = {m["path"]: copy.deepcopy(m) for m in original["files"] if m["path"] in FIXED}
    for member in config["files"]:
        member = copy.deepcopy(member)
        if member["path"] in payloads:
            member["sha256"] = sha(payloads[member["path"]])
        expected[member["path"]] = member
    actual = {m["path"]: m for m in successor["files"]}
    require(len(actual) == len(successor["files"]) and actual == expected,
            "Original or successor member tuple changed")
    require(successor.get("round_id") == planned["package_id"]
            and successor.get("schema") == original["schema"]
            and successor.get("package_purpose") == original["package_purpose"]
            and successor.get("cases") == original["cases"]
            and successor.get("presentations") == original.get("presentations")
            and successor.get("thresholds_changed") is False,
            "Original cohort, presentation or purpose changed")
    for path, expected_raw in payloads.items():
        require(read(output / "files" / path) == expected_raw
                and read(root / path) == expected_raw, "Intake bundle bytes changed")
    for member in actual.values():
        require(sha(read(root / relative(member["path"]))) == member["sha256"],
                "Frozen successor member drifted")
    require(all(sha(read(Path(p))) == digest for p, digest in inputs.items()),
            "Original input drift during comparison")
    require(read(root / manifest_path) == raw, "Successor manifest changed during comparison")
    return {"status": "EXACT_ORIGINAL_MEMBER_AND_SUCCESSOR_READBACK_PASS",
            "manifest_sha256": sha(raw), "original_members_verified": len(original["files"]),
            "successor_members_verified": len(actual), "native_replay_still_required": True,
            "scientific_authorization": False, "live_saves": 0, "scoring_runs": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--request-sha256", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--verify-frozen", action="store_true")
    parser.add_argument("--expected-plan-sha256")
    parser.add_argument("--successor-root", type=Path)
    parser.add_argument("--successor-manifest")
    args = parser.parse_args()
    os.umask(0o077)
    if args.verify_frozen:
        require(args.successor_root is not None and args.successor_manifest is not None,
                "Successor root and manifest required")
        result = verify_frozen(args.request, args.request_sha256, args.successor_root,
                               args.successor_manifest, args.expected_plan_sha256)
    else:
        require(args.successor_root is None and args.successor_manifest is None,
                "Successor arguments belong only to frozen readback")
        result = prepare(args.request, args.request_sha256, write=args.write,
                         expected_plan_sha256=args.expected_plan_sha256)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
