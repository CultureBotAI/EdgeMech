#!/usr/bin/env python3
"""Validate and seal complete authored initial reviews before comparison.

Purpose/date/issues: 2026-11-16, EdgeMech #180/#181. Inputs are a frozen round
manifest and a config with reviewer, canonical_identity, and ten case_id/review/
proofs entries. Outputs are an immutable derived matrix, its normal round receipt,
and a seal of every authored draft, proof and input. No ratings are invented;
canonical persistence and semantic sufficiency remain separate later checks.
All paths except --root are repository-relative. Quote-bearing inputs stay private.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import calibration_round_20261116 as rounds
import scientific_review_binding_20261201 as binding
from kg_microbe_reviews import load_document
from replay_m5_round02_pairs_20261116 import assessment_parity, evidence_mapping

from edgemech.occurrence_review import validate_occurrence_review

HELPER = "scripts/adhoc/seal_m5_round03_initial_20261116.py"
SCHEMA = "edgemech-round03-initial-seal/v1"
SCOPE = "initial_authored_draft_and_literal_proof_validation_not_semantic_approval_or_persistence"
IDENTITY_KEYS = ("id", "model", "session_id")
V4_SCHEMA = "edgemech-round03-initial-seal/v2"
V4_CONFIG = "edgemech-round03-initial-seal-config/v2"
V4_RECEIPT = "edgemech-round03-initial-v4-receipt/v1"
V4_SCOPE = "complete_initial_v4_drafts_not_admission_scientific_approval_or_persistence"
V4_RESULT_FIELDS = {
    "review_profile", "selector", "manifest", "config", "reviewer_slot", "reviewer",
    "matrix", "inputs", "validations", "sealer_sha256", "scope", "native_admission",
    "scientific_approval", "calibration_credit", "production_credit", "canonical_persistence",
}


def pin(root, path):
    raw = rounds.safe(root, path).read_bytes()
    return {"path": path, "sha256": rounds.digest(raw)}


def verify_pins(root, pins):
    for item in pins:
        rounds.require(pin(root, item["path"]) == item, f"Sealed input changed: {item['path']}")


def mapped_ids(ids, sidecar, manifest, allowed):
    mapped, failures = evidence_mapping(ids, sidecar, manifest, allowed)
    rounds.require(not failures, "Initial proof mapping failed: " + ", ".join(failures))
    return sorted(mapped)


def validate_frozen_proofs(sidecar, manifest, case):
    """Check every authored proof, including any absent from projected axes."""
    files = {}
    for item in manifest["files"]:
        files.setdefault((item["path"], item["sha256"]), []).append(item)
    proofs = sidecar["proofs"]
    ids = [proof["evidence_id"] for proof in proofs]
    rounds.require(len(ids) == len(set(ids)), "Repeated initial proof identity")
    for proof in proofs:
        source = proof["input"]
        matches = files.get((source["path"], source["sha256"]), [])
        rounds.require(len(matches) == 1, "Initial proof input is not uniquely frozen")
        frozen = matches[0]
        kind = proof["kind"]
        if kind == "packet":
            rounds.require(frozen["role"] == "packet" and frozen["path"] == case["packet_path"],
                           "Initial packet proof must bind the original frozen case packet")
        elif kind == "authority":
            rounds.require(frozen["role"] == "authority",
                           "Initial authority proof requires frozen authority role")
            rounds.require(isinstance(frozen.get("version"), str) and frozen["version"].strip()
                           and proof.get("version") == frozen["version"],
                           "Initial authority version differs from frozen version")
        elif kind in {"jats", "europepmc_abstract"}:
            rounds.require(frozen["role"] == "evidence",
                           "Initial paper proof requires frozen evidence role")
        else:
            raise ValueError("Unsupported initial proof representation")
        mapped_ids([proof["evidence_id"]], sidecar, manifest, case["evidence_ids"])


def project_case(authored, sidecar, manifest, case):
    axes = []
    for assessment in authored["assessments"]:
        dimensions = {d["name"]: d["value"] for d in assessment["dimensions"]}
        axis = dimensions["axis"]
        projected = {
            "axis": axis, "category": dimensions["category"], "scope": dimensions["scope"],
            "rationale": assessment["summary"],
            "dimensions": {name: value for name, value in dimensions.items()
                           if name not in {"axis", "category", "scope"}},
            "evidence_ids": mapped_ids(assessment["evidence_ids"], sidecar, manifest,
                                       case["evidence_ids"]),
        }
        if "assertion_basis" in assessment:
            projected["assertion_basis"] = assessment["assertion_basis"]
        if "report_witnesses" in assessment:
            report = assessment["report_witnesses"]
            projected["report_witnesses"] = {"scope": report["scope"], **{
                group: mapped_ids(report[group], sidecar, manifest, case["evidence_ids"])
                for group in ("source_instance_evidence_ids", "identity_evidence_ids",
                              "definition_evidence_ids")}}
        axes.append(projected)
    result = {"case_id": case["case_id"], "occurrence_id": case["occurrence_id"],
              "assessments": axes}
    rounds.require(not assessment_parity(authored, authored, result, sidecar, manifest),
                   "Derived matrix differs from complete authored assessment")
    return result


def validate(root, manifest_path, config_path):
    rounds.verify(root, manifest_path)
    manifest = rounds.read(root, manifest_path)
    frozen = {item["path"]: item["sha256"] for item in manifest["files"]}
    rounds.require(HELPER in frozen and frozen[HELPER] == pin(root, HELPER)["sha256"],
                   "Initial sealing helper must be in the frozen runtime")
    config = rounds.read(root, config_path)
    reviewer = config["reviewer"]
    for key in (*IDENTITY_KEYS, "historical_exposure"):
        rounds.text(reviewer.get(key), "actual reviewer " + key)
    rounds.require(reviewer["model"] not in {"unknown", "configured_default"},
                   "Actual reviewer model required")
    canonical_identity = rounds.text(config.get("canonical_identity"), "canonical reviewer identity")
    rounds.require(canonical_identity == reviewer["id"], "Canonical identity must equal reviewer ID")
    cases = {c["case_id"]: c for c in manifest["cases"]}
    entries = config["cases"]
    rounds.require(isinstance(entries, list) and len(entries) == 10 and len(cases) == 10,
                   "Exactly ten complete authored cases required")
    ids = [entry["case_id"] for entry in entries]
    rounds.require(len(set(ids)) == 10 and set(ids) == cases.keys(),
                   "Initial authored cases differ from frozen cohort")
    for field in ("review", "proofs"):
        rounds.require(len({entry[field] for entry in entries}) == 10,
                       f"Repeated initial {field} path")
    pins = {}

    def add_pin(path, expected=None):
        current = pin(root, path)
        rounds.require(expected is None or current["sha256"] == expected,
                       "Initial authored input hash mismatch")
        rounds.require(path not in pins or pins[path] == current, "Input changed during validation")
        pins[path] = current

    add_pin(manifest_path)
    add_pin(config_path)
    for item in manifest["files"]:
        add_pin(item["path"], item["sha256"])
    matrix = {"round_id": manifest["round_id"], "package_sha256": pins[manifest_path]["sha256"],
              "reviewer": reviewer, "cases": []}
    validations, review_ids = [], set()
    for entry in sorted(entries, key=lambda item: item["case_id"]):
        case = cases[entry["case_id"]]
        add_pin(entry["review"])
        add_pin(entry["proofs"])
        authored = load_document(rounds.safe(root, entry["review"]).read_bytes())
        sidecar = rounds.read(root, entry["proofs"])
        validate_frozen_proofs(sidecar, manifest, case)
        actual = authored["reviewer"]
        rounds.require(actual.get("identity") == canonical_identity and
                       actual.get("model") == reviewer["model"] and actual.get("kind") == "agent",
                       "Canonical reviewer identity/model differs from actual session")
        rounds.require(all(sidecar.get("reviewer", {}).get(key) == reviewer[key]
                           for key in IDENTITY_KEYS), "Proof reviewer session differs")
        rounds.require(authored["review_id"] not in review_ids, "Repeated canonical review identity")
        review_ids.add(authored["review_id"])
        for item in authored["source"]["inputs"]:
            add_pin(item["path"], item["sha256"])
        checked = validate_occurrence_review(root, authored, case["packet_path"], entry["proofs"])
        rounds.require(checked["occurrence_id"] == case["occurrence_id"],
                       "Authored review targets another occurrence")
        matrix["cases"].append(project_case(authored, sidecar, manifest, case))
        validations.append({"case_id": case["case_id"], "review": pins[entry["review"]],
                            "proofs": pins[entry["proofs"]], "packet": pins[case["packet_path"]],
                            "review_id": authored["review_id"], "validation": checked})
    rounds.validate_matrix(root, manifest_path, matrix)
    verify_pins(root, pins.values())
    return {"matrix": matrix, "inputs": sorted(pins.values(), key=lambda item: item["path"]),
            "validations": validations, "canonical_identity": canonical_identity}


def seal(root, manifest_path, config_path, output):
    rounds.require(Path(output).parts and Path(output).parts[0] == ".temp",
                   "Initial quote-bearing seal must remain private under .temp")
    ignored = subprocess.run(["git", "check-ignore", "-q", "--no-index", "--", output],
                             cwd=root, capture_output=True, check=False)
    rounds.require(ignored.returncode == 0, "Initial seal destination must be Git-ignored")
    result = validate(root, manifest_path, config_path)
    directory = rounds.safe(root, output, exists=False)
    rounds.require(not directory.exists(), "Initial seal output already exists")
    # The final receipt is the completion marker. Interrupted partial outputs stay
    # preserved and cannot be accepted by check or the normal matrix reader.
    directory.mkdir(parents=True, mode=0o700)
    matrix_path = str(Path(output) / "matrix.json")
    seal_path = str(Path(output) / "initial-seal.json")
    verify_pins(root, result["inputs"])
    matrix_sha = rounds.write(root, matrix_path, result["matrix"])
    saved_at = datetime.now(timezone.utc).isoformat()
    document = {"schema": SCHEMA, "scope": SCOPE, "saved_at": saved_at,
                "manifest": manifest_path, "config": config_path,
                "matrix": {"path": matrix_path, "sha256": matrix_sha},
                **{key: value for key, value in result.items() if key != "matrix"}}
    seal_sha = rounds.write(root, seal_path, document)
    verify_pins(root, result["inputs"])
    rounds.write(root, matrix_path + ".receipt.json", {
        "schema": rounds.SCHEMA, "matrix_path": matrix_path, "matrix_sha256": matrix_sha,
        "package_sha256": result["matrix"]["package_sha256"], "saved_at": saved_at,
        "reviewer": result["matrix"]["reviewer"], "scope": SCOPE,
        "initial_seal": {"path": seal_path, "sha256": seal_sha}})
    return check(root, seal_path)


def check(root, seal_path):
    document = rounds.read(root, seal_path)
    rounds.require(document.get("schema") == SCHEMA, "Wrong initial seal schema")
    verify_pins(root, document["inputs"])
    matrix_path = document["matrix"]["path"]
    rounds.require(pin(root, matrix_path) == document["matrix"], "Initial matrix changed")
    receipt = rounds.read(root, matrix_path + ".receipt.json")
    rounds.require(receipt.get("initial_seal") == pin(root, seal_path), "Initial seal changed")
    matrix, _ = rounds.sealed_matrix(root, document["manifest"], matrix_path)
    current = validate(root, document["manifest"], document["config"])
    rounds.require(current["matrix"] == matrix and all(current[key] == document[key]
                   for key in ("inputs", "validations", "canonical_identity")),
                   "Initial authored values or proof identities changed")
    return {"status": "passed", "scope": SCOPE, "seal": pin(root, seal_path),
            "matrix": document["matrix"], "cases": len(matrix["cases"]),
            "authored_axes": sum(len(case["assessments"]) for case in matrix["cases"]),
            "pinned_inputs": len(document["inputs"]), "canonical_persistence_checked": False}


def _v4_source_sha():
    return rounds.digest(binding.local.adapter.prior.composition._implementation_bytes(Path(__file__)))


def _v4_mapped(ids, mapping, *, proof_only=False):
    rounds.require(type(ids) is list and len(ids) == len(set(ids))
                   and all(eid in mapping for eid in ids), "Incomplete typed evidence links")
    if proof_only:
        rounds.require(all(mapping[eid]["representation"] == "proof"
                           and mapping[eid]["proof_verified"] is True for eid in ids),
                       "Inspection context cannot fill an exact report witness")
    return sorted({mapping[eid]["manifest_evidence_id"] for eid in ids})


def _v4_project(review, mapping, case):
    """Project values only; the pinned canonical review retains every original link."""
    axes = []
    for assessment in review["assessments"]:
        dims = {item["name"]: item["value"] for item in assessment["dimensions"]}
        projected = {
            "axis": dims["axis"], "category": dims["category"], "scope": dims["scope"],
            "rationale": assessment["summary"],
            "dimensions": {key: deepcopy(value) for key, value in dims.items()
                           if key not in {"axis", "category", "scope"}},
            "evidence_ids": _v4_mapped(assessment["evidence_ids"], mapping),
        }
        if "assertion_basis" in assessment:
            projected["assertion_basis"] = assessment["assertion_basis"]
        if "report_witnesses" in assessment:
            report = assessment["report_witnesses"]
            projected["report_witnesses"] = {"scope": report["scope"], **{
                group: _v4_mapped(report[group], mapping, proof_only=True)
                for group in ("source_instance_evidence_ids", "identity_evidence_ids",
                              "definition_evidence_ids")}}
        axes.append(projected)
    return {"case_id": case["case_id"], "occurrence_id": case["occurrence_id"],
            "assessments": axes}


def _v4_recheck(root, result):
    """Recheck the entire ten-case union and Git identity without another replay."""
    reader = binding.Reader(root)
    for item in result["inputs"]:
        reader.raw(item)
    selector, _, files = binding._selector(reader, result["selector"], result["manifest"])
    rounds.require(result["sealer_sha256"] == _v4_source_sha()
                   == files[HELPER]["sha256"], "V4 sealing implementation changed")
    rounds.require(selector["runtime"] == binding.runtime_manifest(), "V4 sealing runtime changed")
    runtime_sha = binding.digest(selector["runtime"]["local_actions"])
    for item in result["validations"]:
        late = reader.json(item["case_binding"])
        review, anchors, registration = (reader.json(late[key])
                                         for key in ("review", "anchors", "registration"))
        binding.local._authorize(
            "validate", reader.root, review, anchors, registration,
            late["registration_sha256"], late["anchors_sha256"], runtime_sha)
    reader.recheck()


def validate_v4(root, *, selector_pin, manifest_pin, config_pin):
    """Replay ten externally bound cases; no trust issuance, SAVE or authoring.

    Purpose/date: issue220/228/267 integration, 2026-12-01. All expected raw pins
    come from the separate caller. V1 functions above retain their old behavior.
    """
    reader = binding.Reader(root)
    selector, manifest, files = binding._selector(reader, selector_pin, manifest_pin)
    source_sha = _v4_source_sha()
    rounds.require(HELPER in files and files[HELPER]["sha256"] == source_sha,
                   "V4 sealing helper is not the exact frozen implementation")
    # Include every frozen member, not just sources of the last replayed case.
    for item in manifest["files"]:
        reader.raw({key: item[key] for key in ("path", "sha256")})
    config = binding.closed(reader.json(config_pin), {
        "schema", "review_profile", "selector", "manifest", "reviewer_slot", "cases",
    }, "v4 seal config")
    rounds.require(config["schema"] == V4_CONFIG
                   and config["review_profile"] == binding.local.adapter.PROFILE
                   and config["selector"] == selector_pin and config["manifest"] == manifest_pin,
                   "V4 seal selects another profile or package")
    slot = config["reviewer_slot"]
    rounds.require(slot in selector["reviewers"], "Unknown seal reviewer slot")
    cases = {item["case_id"]: item for item in manifest["cases"]}
    entries = config["cases"]
    rounds.require(type(entries) is list and len(entries) == len(cases) == 10,
                   "Exactly ten complete v4 cases required")
    for entry in entries:
        binding.closed(entry, {"case_id", "case_binding", "authored_spec"}, "v4 seal case")
        binding.pin(entry["case_binding"])
        binding.pin(entry["authored_spec"])
    ids = [entry["case_id"] for entry in entries]
    rounds.require(len(set(ids)) == 10 and set(ids) == cases.keys(),
                   "V4 seal differs from original ten cases")
    for name in ("case_binding", "authored_spec"):
        rounds.require(len({entry[name]["path"] for entry in entries}) == 10,
                       "Repeated v4 seal " + name)
    matrix = {"round_id": manifest["round_id"], "package_sha256": manifest_pin["sha256"],
              "reviewer": None, "cases": []}
    validations, seen_reviews, seen_proofs, review_ids = [], set(), set(), set()
    actual_reviewer = None
    for entry in sorted(entries, key=lambda item: item["case_id"]):
        late = binding.closed(reader.json(entry["case_binding"]), binding.BINDING_FIELDS,
                              "late case binding")
        rounds.require(late["case_id"] == entry["case_id"], "Case binding belongs to another case")
        identity = binding.closed(late["reviewer"], {
            "slot", "id", "model", "session_id", "namespace", "historical_exposure",
        }, "actual seal reviewer")
        rounds.require(identity["slot"] == slot, "V4 seal reviewer slot differs")
        if actual_reviewer is None:
            actual_reviewer = deepcopy(identity)
            matrix["reviewer"] = {key: identity[key] for key in (*IDENTITY_KEYS, "historical_exposure")}
        rounds.require(identity == actual_reviewer, "V4 seal actual reviewer/session differs")
        spec_pin = entry["authored_spec"]
        namespace = Path(selector["reviewers"][slot]["namespace"])
        rounds.require(Path(spec_pin["path"]).is_relative_to(namespace)
                       and Path(spec_pin["path"]) != namespace
                       and late["authored_inputs"].get(spec_pin["path"]) == spec_pin["sha256"],
                       "Authored spec is not a bound reviewer input")
        spec = reader.json(spec_pin)
        declared = binding.closed(spec["reviewer_identity"],
                                  {*IDENTITY_KEYS, "historical_exposure"}, "declared author identity")
        rounds.require(spec["case_id"] == entry["case_id"] and spec["reviewer_slot"] == slot
                       and spec["review_profile"] == binding.local.adapter.PROFILE
                       and all(declared[key] == identity[key] for key in declared),
                       "Authored spec identity/profile/case differs from late record")
        review = reader.json(late["review"])
        derived = {"source", "targets", "assessments", "evidence", "kind", "repository", "skill"}
        metadata = spec["review"]
        rounds.require(type(metadata) is dict and not derived & metadata.keys(),
                       "Authored spec contains derived review fields")
        rounds.require(spec["assessment_representation"] == "canonical"
                       and binding.digest(spec["assessments"]) == binding.digest(review["assessments"])
                       and binding.digest(metadata) == binding.digest({
                           key: value for key, value in review.items() if key not in derived}),
                       "Authored canonical assessments or metadata differ from bound review")
        for name in ("proofs", "anchors", "registration"):
            reader.json(late[name])
        rounds.require(late["review"]["path"] not in seen_reviews
                       and late["proofs"]["path"] not in seen_proofs
                       and review["review_id"] not in review_ids, "Repeated v4 review/proof identity")
        seen_reviews.add(late["review"]["path"])
        seen_proofs.add(late["proofs"]["path"])
        review_ids.add(review["review_id"])
        for item in review["source"]["inputs"]:
            reader.raw({key: item[key] for key in ("path", "sha256")})
        checked = binding.validate(reader.root, selector_pin=selector_pin, manifest_pin=manifest_pin,
                                   case_binding_pin=entry["case_binding"])
        rounds.require(checked["status"] == "TRUSTED_BINDING_REPLAYED_NOT_ADMITTED"
                       and checked["case_id"] == entry["case_id"]
                       and checked["scientific_approval"] is False
                       and checked["calibration_credit"] == checked["production_credit"] == 0
                       and checked["canonical_persistence"] == "not_attempted",
                       "Unexpected whole-case binding result")
        mapping = checked["evidence_mapping"]
        rounds.require(set(mapping) == {item["evidence_id"] for item in review["evidence"]},
                       "Incomplete v4 seal evidence mapping")
        for item in mapping.values():
            rounds.require(item["representation"] in {"proof", "inspection_context"}
                           and (item["proof_verified"] is (item["representation"] == "proof")),
                           "Invalid v4 typed proof mapping")
            if item["representation"] == "inspection_context":
                rounds.require(item["eligibility"] == "none", "Context gained seal eligibility")
        matrix["cases"].append(_v4_project(review, mapping, cases[entry["case_id"]]))
        validations.append({"case_id": entry["case_id"],
                            "case_binding": deepcopy(entry["case_binding"]),
                            "authored_spec": deepcopy(spec_pin), "review": deepcopy(late["review"]),
                            "proofs": deepcopy(late["proofs"]), "review_id": review["review_id"],
                            "result": checked})
    rounds.validate_matrix(reader.root, manifest_pin["path"], matrix)
    result = {
        "review_profile": binding.local.adapter.PROFILE, "selector": deepcopy(selector_pin),
        "manifest": deepcopy(manifest_pin), "config": deepcopy(config_pin), "reviewer_slot": slot,
        "reviewer": actual_reviewer, "matrix": matrix,
        "inputs": [{"path": path, "sha256": sha} for path, sha in sorted(reader.pins.items())],
        "validations": validations, "sealer_sha256": source_sha, "scope": V4_SCOPE,
        "native_admission": False, "scientific_approval": False,
        "calibration_credit": 0, "production_credit": 0, "canonical_persistence": "not_attempted",
    }
    _v4_recheck(reader.root, result)
    return result


def _v4_outputs(root, seal_pin):
    reader = binding.Reader(root)
    document = binding.closed(reader.json(seal_pin), V4_RESULT_FIELDS | {"schema", "saved_at"},
                              "v4 initial seal")
    rounds.require(document["schema"] == V4_SCHEMA
                   and document["review_profile"] == binding.local.adapter.PROFILE
                   and document["scope"] == V4_SCOPE, "Wrong v4 initial seal")
    matrix = reader.json(document["matrix"])
    receipt_path = str(Path(seal_pin["path"]).parent / "matrix.v4-receipt.json")
    receipt_raw = rounds.input_bytes(reader.root, receipt_path)
    receipt_pin = {"path": receipt_path, "sha256": rounds.digest(receipt_raw)}
    receipt = reader.json(receipt_pin)
    rounds.require(receipt == {"schema": V4_RECEIPT, "seal": seal_pin,
                              "matrix": document["matrix"], "saved_at": document["saved_at"],
                              "scope": V4_SCOPE}, "V4 completion receipt differs")
    reader.recheck()
    return document, matrix, receipt_pin


def _v4_summary(status, seal_pin, document, matrix, receipt_pin):
    return {"status": status, "scope": V4_SCOPE, "seal": deepcopy(seal_pin),
            "receipt": receipt_pin, "matrix": document["matrix"], "cases": len(matrix["cases"]),
            "authored_axes": sum(len(case["assessments"]) for case in matrix["cases"]),
            "pinned_inputs": len(document["inputs"]), "native_admission": False,
            "scientific_approval": False, "calibration_credit": 0, "production_credit": 0,
            "canonical_persistence": "not_attempted"}


def seal_v4(root, *, selector_pin, manifest_pin, config_pin, output):
    binding.relative(output)
    rounds.require(Path(output).parts[0] == ".temp" and len(Path(output).parts) > 1,
                   "V4 seal must remain in a new private directory")
    directory = rounds.safe(root, output, exists=False)
    rounds.require(not directory.exists(), "V4 seal output already exists")
    ignored = subprocess.run(["git", "check-ignore", "-q", "--no-index", "--", output],
                             cwd=root, capture_output=True, check=False)
    rounds.require(ignored.returncode == 0, "V4 seal output is not Git-ignored")
    result = validate_v4(root, selector_pin=selector_pin, manifest_pin=manifest_pin, config_pin=config_pin)
    directory.mkdir(parents=True, mode=0o700)
    matrix_path, seal_path = output + "/matrix.json", output + "/initial-v4-seal.json"
    saved_at = datetime.now(timezone.utc).isoformat()
    matrix_sha = rounds.write(root, matrix_path, result["matrix"])
    document = {**result, "schema": V4_SCHEMA, "saved_at": saved_at,
                "matrix": {"path": matrix_path, "sha256": matrix_sha}}
    seal_pin = {"path": seal_path, "sha256": rounds.write(root, seal_path, document)}
    _v4_recheck(root, result)
    # This distinct marker cannot satisfy the legacy sealed_matrix lookup.
    rounds.write(root, output + "/matrix.v4-receipt.json", {
        "schema": V4_RECEIPT, "seal": seal_pin, "matrix": document["matrix"],
        "saved_at": saved_at, "scope": V4_SCOPE})
    observed, matrix, receipt_pin = _v4_outputs(root, seal_pin)
    rounds.require(observed == document and matrix == result["matrix"], "V4 seal readback differs")
    _v4_recheck(root, result)
    return _v4_summary("V4_INITIAL_SEALED_NOT_ADMITTED", seal_pin, document, matrix, receipt_pin)


def check_v4(root, *, seal_pin):
    document, matrix, receipt_pin = _v4_outputs(root, seal_pin)
    current = validate_v4(root, selector_pin=document["selector"], manifest_pin=document["manifest"],
                          config_pin=document["config"])
    rounds.require(current["matrix"] == matrix and all(current[key] == document[key]
                   for key in V4_RESULT_FIELDS - {"matrix"}), "V4 sealed values or sources changed")
    observed, observed_matrix, observed_receipt = _v4_outputs(root, seal_pin)
    rounds.require(observed == document and observed_matrix == matrix and observed_receipt == receipt_pin,
                   "V4 seal changed during check")
    return _v4_summary("V4_INITIAL_SEAL_CHECKED_NOT_ADMITTED", seal_pin, document, matrix, receipt_pin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "seal"):
        sub = commands.add_parser(name)
        sub.add_argument("--manifest", required=True)
        sub.add_argument("--config", required=True)
        if name == "seal":
            sub.add_argument("--output", required=True)
    commands.add_parser("check").add_argument("--seal", required=True)
    for name in ("validate-v4", "seal-v4"):
        sub = commands.add_parser(name)
        for field in ("selector", "manifest", "config"):
            sub.add_argument("--" + field, required=True)
            sub.add_argument("--" + field + "-sha256", required=True)
        if name == "seal-v4":
            sub.add_argument("--output", required=True)
    sub = commands.add_parser("check-v4")
    sub.add_argument("--seal", required=True)
    sub.add_argument("--seal-sha256", required=True)
    args = parser.parse_args()
    root = args.root.absolute()
    if args.command in {"validate-v4", "seal-v4"}:
        pins = {field + "_pin": {"path": getattr(args, field),
                                "sha256": getattr(args, field + "_sha256")}
                for field in ("selector", "manifest", "config")}
        result = (seal_v4(root, output=args.output, **pins) if args.command == "seal-v4"
                  else validate_v4(root, **pins))
    elif args.command == "check-v4":
        result = check_v4(root, seal_pin={"path": args.seal, "sha256": args.seal_sha256})
    elif args.command == "check":
        result = check(root, args.seal)
    elif args.command == "seal":
        result = seal(root, args.manifest, args.config, args.output)
    else:
        checked = validate(root, args.manifest, args.config)
        result = {"status": "passed", "scope": SCOPE, "cases": len(checked["validations"]),
                  "pinned_inputs": len(checked["inputs"]), "canonical_persistence_checked": False}
    json.dump(result, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
