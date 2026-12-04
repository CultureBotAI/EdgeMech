"""Typed context and neutral-source initial seals;2026-12-03 issues220/228/267.
Private validation records only; original default sealer remains unchanged.
"""
from __future__ import annotations

import subprocess
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import calibration_round_20261116 as rounds
import scientific_review_context_binding_20261202 as binding

HELPER = "scripts/adhoc/seal_scientific_context_initial_20261202.py"
IDENTITY_KEYS = ("id", "model", "session_id")
V4_SCHEMA = "edgemech-supplemental-context-initial-seal/v1-candidate"
V4_CONFIG = "edgemech-supplemental-context-initial-seal-config/v1-candidate"
V4_RECEIPT = "edgemech-supplemental-context-initial-receipt/v1-candidate"
V4_SCOPE = "complete_initial_typed_context_drafts_not_admission_or_persistence"
V4_RESULT_FIELDS = {
    "review_profile", "selector", "manifest", "config", "reviewer_slot", "reviewer",
    "matrix", "inputs", "validations", "sealer_sha256", "scope", "native_admission",
    "scientific_approval", "calibration_credit", "production_credit", "canonical_persistence",
}

def _selected(reader, selector_pin, manifest_pin):
    profile = reader.json(selector_pin)["review_profile"]
    binding.local.adapter.base_profile(profile)
    return binding._selector(reader, selector_pin, manifest_pin, review_profile=profile)


def _source_identity(row):
    if "paper_context_id" in row:
        binding.closed(row, {"paper_context_id", "input", "source_review", "publication",
                             "permitted_use", "representation", "proof_verified", "scope",
                             "support", "axes", "eligibility"}, "registered paper context mapping")
        identity = rounds.text(row["paper_context_id"], "paper context identity")
        rounds.require(identity.startswith("paper-context-source:")
                       and identity != "paper-context-source:"
                       and row["representation"] == "literal_paper_context"
                       and row["proof_verified"] is True and row["scope"] == "context"
                       and row["eligibility"] == "none"
                       and row["permitted_use"] == binding.PAPER_CONTEXT_USE
                       and row["permitted_use"]["source_instance"] is False
                       and row["permitted_use"]["qualified_identity_definition"] is False
                       and row["support"] in binding.PAPER_CONTEXT_USE["supports"]
                       and type(row["axes"]) is list and row["axes"]
                       and len(row["axes"]) == len(set(row["axes"]))
                       and set(row["axes"]) <= set(binding.PAPER_CONTEXT_USE["axes"]),
                       "Paper mapping cannot acquire exact or qualified capability")
        binding.closed(row["publication"], binding.PAPER_PUBLICATION_FIELDS, "mapped paper identity")
        rounds.require(row["publication"]["kind"] == "europepmc_abstract"
                       and row["publication"]["inspected_extent"] == "abstract"
                       and (not {"claim", "literature"} & set(row["axes"])
                            or {"claim", "literature"} <= set(row["axes"])),
                       "Mapped paper extent/axes differs")
        binding.pin(row["input"])
        binding.pin(row["source_review"])
        return "paper_context_id", identity

    external_keys = {"external_authority_id", "external_source_id"} & row.keys()
    if external_keys:
        rounds.require(len(external_keys) == 1
                       and not {"manifest_evidence_id", "supplemental_context_id"} & row.keys(),
                       "External source cannot acquire another source identity")
        key = next(iter(external_keys))
        identity = rounds.text(row[key], "neutral external source identity")
        rounds.require(identity.startswith("external-definition-source:")
                       and identity != "external-definition-source:",
                       "Only the new neutral source-association identity is supported")
        common = {key, "input", "representation", "proof_verified", "source", "legacy_membership"}
        if key == "external_authority_id":
            binding.closed(row, common | {"source_entity", "qualification_policy",
                                          "qualification_registration", "coverage"},
                           "qualified neutral source mapping")
            rounds.require(row["representation"] == "qualified_predicate_definition"
                           and row["proof_verified"] is True,
                           "External definition lacks typed qualified representation")
            coverage = binding.closed(row["coverage"], binding.EXTERNAL_COVERAGE_FIELDS,
                                      "qualified source coverage")
            rounds.require(all(coverage[k] == v for k, v in binding.DEFINITION_USE.items()
                               if k not in {"complete_source_report", "original_generating_version"})
                           and coverage["scope"] == "exact"
                           and coverage["disposition"] == "QUALIFIED_EXACT",
                           "External source projection exceeds definition-only scope")
            binding.pin(row["qualification_policy"])
            binding.pin(row["qualification_registration"])
            binding.local._hash(coverage["review_receipt_sha256"])
        else:
            binding.closed(row, common | {"source_kind", "source_review", "inspection",
                                          "scope", "eligibility"}, "neutral source context")
            rounds.require(row["representation"] == "inspection_context"
                           and row["proof_verified"] is False and row["eligibility"] == "none"
                           and row["scope"] == "context"
                           and row["inspection"]["input"] == row["input"]
                           and row["inspection"]["eligibility"] == "none"
                           and row["inspection"]["proof_verified"] is False,
                           "Neutral source context gained proof eligibility")
            binding.pin(row["source_review"])
        binding.pin(row["input"])
        rounds.require(row["source"]["sha256"] == row["input"]["sha256"]
                       and row["source"]["original_generating_version"] == "NOT_ESTABLISHED",
                       "External source provenance differs")
        return key, identity
    original = "manifest_evidence_id" in row
    supplemental = "supplemental_context_id" in row
    rounds.require(original != supplemental, "Exactly one typed source identity required")
    if original:
        rounds.text(row["manifest_evidence_id"], "original source identity")
        rounds.require(row["representation"] in {"proof", "inspection_context"}
                       and row["proof_verified"] is (row["representation"] == "proof"),
                       "Original proof/context type differs")
        if row["representation"] == "inspection_context":
            rounds.require(row["eligibility"] == "none", "Context gained proof eligibility")
        return "manifest_evidence_id", row["manifest_evidence_id"]
    binding.closed(row, {"supplemental_context_id", "input", "representation",
                         "source_kind", "source_review", "source_version", "scope",
                         "proof_verified", "eligibility"}, "supplemental mapped context")
    identity = rounds.text(row["supplemental_context_id"], "supplemental source identity")
    rounds.require(identity.startswith("supplemental-context:")
                   and identity != "supplemental-context:"
                   and row["representation"] == "inspection_context"
                   and row["proof_verified"] is False and row["eligibility"] == "none"
                   and row["scope"] == "context", "Supplemental context gained proof/original identity")
    binding.pin(row["input"])
    binding.pin(row["source_review"])
    rounds.text(row["source_kind"], "supplemental source kind")
    if row["source_version"] is not None:
        rounds.text(row["source_version"], "supplemental source version")
    return "supplemental_context_id", identity


def _v4_mapped(ids, mapping, *, proof_only=False):
    rounds.require(type(ids) is list and len(ids) == len(set(ids))
                   and all(eid in mapping for eid in ids), "Incomplete typed evidence links")
    output = set()
    for eid in ids:
        row = mapping[eid]
        kind, identity = _source_identity(row)
        if proof_only:
            rounds.require(kind == "manifest_evidence_id" and row["representation"] == "proof"
                           and row["proof_verified"] is True,
                           "Inspection context cannot fill an exact report witness")
        if kind == "manifest_evidence_id":
            output.add(identity)
    return sorted(output)


def _v4_project(review, mapping, case):
    """Retain all typed context links beside the unchanged original-ID matrix."""
    canonical = [e["evidence_id"] for e in review["evidence"]]
    rounds.require(len(canonical) == len(set(canonical)) and set(mapping) == set(canonical),
                   "Incomplete canonical projection partition")
    supplemental, external, papers = {}, {}, {}
    for eid, row in mapping.items():
        kind, identity = _source_identity(row)
        if kind == "manifest_evidence_id":
            rounds.require(identity in case["evidence_ids"], "Original source outside case")
        else:
            rounds.require(identity not in case["evidence_ids"], "Supplemental original-ID collision")
            axes, dimensions, findings = binding.local.adapter._links(review, eid)
            if kind == "paper_context_id":
                rounds.require(axes == row["axes"], "Paper projection changed canonical axes")
            destination = (papers if kind == "paper_context_id" else
                           supplemental if kind == "supplemental_context_id" else external)
            destination[eid] = {"mapping": deepcopy(row), "axes": axes,
                                "dimensions": dimensions, "finding_ids": findings}
    axes = []
    for assessment in review["assessments"]:
        dims = {item["name"]: item["value"] for item in assessment["dimensions"]}
        linked = assessment["evidence_ids"]
        projected = {
            "axis": dims["axis"], "category": dims["category"], "scope": dims["scope"],
            "rationale": assessment["summary"],
            "dimensions": {key: deepcopy(value) for key, value in dims.items()
                           if key not in {"axis", "category", "scope"}},
            "evidence_ids": _v4_mapped(linked, mapping),
            "supplemental_context_ids": sorted({
                mapping[eid]["supplemental_context_id"] for eid in linked if eid in supplemental}),
        }
        if external:
            projected["external_definition_source_ids"] = sorted({
                _source_identity(mapping[eid])[1] for eid in linked if eid in external})
        if papers:
            projected["external_paper_context_ids"] = sorted({
                mapping[eid]["paper_context_id"] for eid in linked if eid in papers})
        if "assertion_basis" in assessment:
            projected["assertion_basis"] = assessment["assertion_basis"]
        if "report_witnesses" in assessment:
            report = assessment["report_witnesses"]
            projected["report_witnesses"] = {"scope": report["scope"], **{
                group: _v4_mapped(report[group], mapping, proof_only=True)
                for group in ("source_instance_evidence_ids", "identity_evidence_ids",
                              "definition_evidence_ids")}}
        axes.append(projected)
    result = {"case_id": case["case_id"], "occurrence_id": case["occurrence_id"],
              "assessments": axes, "supplemental_contexts": supplemental}
    if external:
        result["external_definition_sources"] = external
    if papers:
        result["external_paper_contexts"] = papers
    return result


def validate_typed_matrix(root, manifest_path, matrix, validations):
    """Reconstruct typed links from checked replays; preserve original thresholds."""
    reader = binding.Reader(root)
    manifest = rounds.read(root, manifest_path)
    cases = {c["case_id"]: c for c in manifest["cases"]}
    rounds.require(len(validations) == len(cases) == 10
                   and {v["case_id"] for v in validations} == set(cases),
                   "Complete typed matrix replay inputs required")
    projected = [_v4_project(reader.json(v["review"]), v["result"]["evidence_mapping"],
                             cases[v["case_id"]]) for v in validations]
    rounds.require(binding.digest(matrix["cases"]) == binding.digest(projected),
                   "Typed matrix lost or changed canonical context links")
    labels = rounds.validate_matrix(root, manifest_path, matrix)
    reader.recheck()
    return labels

def _v4_source_sha():
    return rounds.digest(binding.local.adapter.prior.composition._implementation_bytes(Path(__file__)))

def _v4_recheck(root, result):
    """Recheck the entire ten-case union and Git identity without another replay."""
    reader = binding.Reader(root)
    for item in result["inputs"]:
        reader.raw(item)
    selector, _, files = _selected(reader, result["selector"], result["manifest"])
    rounds.require(result["sealer_sha256"] == _v4_source_sha()
                   == files[HELPER]["sha256"], "V4 sealing implementation changed")
    rounds.require(selector["runtime"] == binding.runtime_manifest(review_profile=selector["review_profile"]), "V4 sealing runtime changed")
    runtime_sha = binding.digest(selector["runtime"]["local_actions"])
    for item in result["validations"]:
        late = reader.json(item["case_binding"])
        review, anchors, registration = (reader.json(late[key])
                                         for key in ("review", "anchors", "registration"))
        binding.local._authorize(
            "validate", reader.root, review, anchors, registration,
            late["registration_sha256"], late["anchors_sha256"], runtime_sha,
            review_profile=selector["review_profile"])
    reader.recheck()

def validate_v4(root, *, selector_pin, manifest_pin, config_pin):
    """Replay ten externally bound cases; no trust issuance, SAVE or authoring.

    Purpose/date: issue220/228/267 integration, 2026-12-01. All expected raw pins
    come from the separate caller. V1 functions above retain their old behavior.
    """
    reader = binding.Reader(root)
    selector, manifest, files = _selected(reader, selector_pin, manifest_pin)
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
                   and config["review_profile"] == selector["review_profile"]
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
                       and spec["review_profile"] == selector["review_profile"]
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
                                   case_binding_pin=entry["case_binding"], review_profile=selector["review_profile"])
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
            if "paper_context_id" in item:
                rounds.require(selector["schema"] == binding.PAPER_SOURCE_UNION_SCHEMA,
                               "Paper mapping requires the explicit paper-context selector")
                _source_identity(item)
                continue
            if {"external_authority_id", "external_source_id"} & item.keys():
                rounds.require(selector["schema"] in {binding.SOURCE_UNION_SCHEMA, binding.PAPER_SOURCE_UNION_SCHEMA},
                               "External mapping requires the neutral source selector")
                _source_identity(item)
                continue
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
    validate_typed_matrix(reader.root, manifest_pin["path"], matrix, validations)
    result = {
        "review_profile": selector["review_profile"], "selector": deepcopy(selector_pin),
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
                   and document["review_profile"] in {binding.local.adapter.PROFILE, binding.local.adapter.UNION_PROFILE}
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
