#!/usr/bin/env python3
"""Pending-author companion for frozen context and own definition proofs; 2026-12-03.
Issues220/228/267. Original author/default paths remain unchanged.
No classification, registration, scientific decision, validation or SAVE is issued.
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).parent))

import author_m5_review_data_20261116 as prior  # noqa: E402
import calibration_round_20261116 as rounds  # noqa: E402

CATEGORIES, DETAILS = prior.CATEGORIES, prior.DETAILS
V4_SPEC_FIELDS = prior.V4_SPEC_FIELDS
make_evidence = prior.make_evidence
AUTHOR_HELPER = "scripts/adhoc/author_science_context_review_20261202.py"

def _registered_paper_evidence(reader, manifest, case, specs, accessed_at, binding):
    """Assemble only registered abstract context using unchanged literal primitives."""
    rows = {r["source_registration_id"]: r
            for r in binding._paper_contexts(reader, manifest, case).values()}
    proofs, evidence = [], []
    for authored in specs:
        item = copy.deepcopy(authored)
        identity = item.pop("paper_context_registration_id")
        rounds.require(identity in rows, "Unknown frozen paper context registration")
        row = rows[identity]
        rounds.require("manifest_evidence_id" not in item and "input" not in item,
                       "Registered paper input is derived without original evidence identity")
        for key in ("text_sha256", "start", "end", "extractor"):
            rounds.require(key not in item, "Literal offsets must be computed")
        summary = rounds.text(item.pop("summary"), "evidence summary")
        locator = rounds.text(item.pop("locator"), "authored locator")
        quote = item.pop("quote")
        rounds.require(locator.startswith("abstract;"), "Abstract locator must disclose extent")
        item["input"] = copy.deepcopy(row["input"])
        binding._paper_context_proof(row, item)
        text, _ = prior._europepmc_abstract(reader.raw(row["input"]), item)
        span = prior.verify_quote(prior.LiteratureCache._document(
            {"response_sha256": row["input"]["sha256"]}, "abstract", text), quote)
        for key in ("text_sha256", "start", "end", "extractor"):
            item[key] = span[key]
        proofs.append(item)
        evidence.append({
            "evidence_id": item["evidence_id"], "kind": "primary_source",
            "reference": item["reference"],
            "locator": locator + f"; chars {span['start']}:{span['end']}",
            "accessed_at": accessed_at, "support": item["support"], "summary": summary,
            "snapshot_sha256": row["input"]["sha256"], "quote": span["quote"],
        })
    return proofs, evidence



def assemble_v4(root, *, selector_pin, manifest_pin, spec_pin, output,
                review_profile="edgemech-occurrence-review/v4-inspection-candidate"):
    """Write a pending v4 draft; an external caller must bind and validate it.

    Prospective integration, 2026-12-01, issues220/228/267. Complete canonical
    assessments preserve authored dimension/finding links. No anchors, action
    registration, case binding, qualification, SAVE or scientific approval is
    generated. The unchanged legacy assemble path remains independent.
    """
    import scientific_review_context_binding_20261202 as binding

    reader = binding.Reader(root)
    selector, manifest, files = binding._selector(reader, selector_pin, manifest_pin, review_profile=review_profile)
    authored = binding.closed(reader.json(spec_pin), V4_SPEC_FIELDS, "v4 authored spec")
    slot = authored["reviewer_slot"]
    rounds.require(slot in selector["reviewers"], "Unknown reviewer slot")
    return _assemble_v4(reader, selector_pin=selector_pin, manifest_pin=manifest_pin,
                        spec_pin=spec_pin, output=output, selector=selector,
                        manifest=manifest, files=files, authored=authored,
                        declaration=selector["reviewers"][slot], review_profile=review_profile)


def _assemble_v4(reader, *, selector_pin, manifest_pin, spec_pin, output, selector,
                 manifest, files, authored, declaration, stage_context_pin=None,
                 review_profile="edgemech-occurrence-review/v4-inspection-candidate"):
    """Shared canonical construction after fixed-stage selection; no trust issuance."""
    import scientific_review_context_binding_20261202 as binding

    adapter = binding.local.adapter
    adapter.base_profile(review_profile)
    actual_helper = rounds.digest(Path(__file__).read_bytes())
    rounds.require(AUTHOR_HELPER in files
                   and files[AUTHOR_HELPER]["sha256"] == actual_helper,
                   "V4 author must be in the frozen runtime")
    reader.raw({"path": AUTHOR_HELPER, "sha256": actual_helper})
    prior_sha = rounds.digest(Path(prior.__file__).read_bytes())
    rounds.require(prior.AUTHOR_HELPER in files
                   and files[prior.AUTHOR_HELPER]["sha256"] == prior_sha,
                   "Prior canonical author is not the frozen implementation")
    reader.raw({"path": prior.AUTHOR_HELPER, "sha256": prior_sha})
    rounds.require(authored["review_profile"] == review_profile
                   and authored["assessment_representation"] == "canonical",
                   "Explicit v4 canonical assessment representation required")
    selected = [c for c in selector["cases"] if c["case_id"] == authored["case_id"]]
    rounds.require(len(selected) == 1, "Authored case is outside original cohort")
    case = selected[0]
    original = next(c for c in manifest["cases"] if c["case_id"] == case["case_id"])
    slot = authored["reviewer_slot"]
    namespace = Path(declaration["namespace"])
    rounds.require(str(reader.root) == declaration["workdir"], "Wrong reviewer root")

    def own(path):
        binding.relative(path)
        rounds.require(Path(path).is_relative_to(namespace) and Path(path) != namespace,
                       "Authored artifact escapes reviewer namespace")

    own(spec_pin["path"])
    own(output)
    destination = rounds.safe(reader.root, output, exists=False)
    rounds.require(not destination.exists(), "V4 draft output already exists")
    ignored = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", "--", output],
                             cwd=reader.root, check=False)
    rounds.require(ignored.returncode == 0, "V4 output is not Git-ignored")
    identity = binding.closed(authored["reviewer_identity"],
                              {"id", "model", "session_id", "historical_exposure"},
                              "declared author identity")
    for value in identity.values():
        rounds.text(value, "declared author identity")
    rounds.require(identity["model"] not in {"unknown", "configured_default"},
                   "Declared actual model required")
    metadata = copy.deepcopy(authored["review"])
    rounds.require(type(metadata) is dict and not {
        "source", "targets", "assessments", "evidence", "kind", "repository", "skill"
    } & metadata.keys(), "Canonical mechanical fields are derived")
    rounds.require(metadata["reviewer"].get("identity") == identity["id"]
                   and metadata["reviewer"].get("model") == identity["model"]
                   and metadata["reviewer"].get("kind") == "agent",
                   "Canonical and declared reviewer differ")
    primary = case["primary_inputs"]
    additional = copy.deepcopy(binding.input_map(authored["authored_inputs"]))
    rounds.require(not additional.keys() & primary.keys(), "Authored input replaces primary source")
    for path, sha in additional.items():
        own(path)
        reader.raw({"path": path, "sha256": sha})
    for item in (spec_pin, manifest_pin):
        rounds.require(item["path"] not in primary and additional.get(item["path"], item["sha256"])
                       == item["sha256"], "Conflicting author control source")
        additional[item["path"]] = item["sha256"]

    assessments = copy.deepcopy(authored["assessments"])
    rounds.require(type(assessments) is list and len(assessments) == 6,
                   "Six complete authored assessments required")
    scope = rounds.text(authored["assertion_scope"], "original assertion scope")
    axes, assessment_ids = set(), set()
    for assessment in assessments:
        dimensions = assessment["dimensions"]
        dims = {d["name"]: d for d in dimensions}
        rounds.require(len(dims) == len(dimensions), "Duplicate canonical dimension")
        axis, category = dims["axis"]["value"], dims["category"]["value"]
        rounds.require(axis in CATEGORIES and axis not in axes
                       and category in CATEGORIES[axis] and category != "UNASSESSED"
                       and assessment["outcome"] == CATEGORIES[axis][category],
                       "Incomplete or inconsistent canonical category")
        rounds.require(assessment["assessment_id"] not in assessment_ids
                       and assessment["target_ids"] == [case["occurrence_id"]]
                       and DETAILS[axis] <= dims.keys() and dims["scope"]["value"] == scope,
                       "Canonical assessment identity, scope or dimensions differ")
        if axis == "claim":
            rounds.require(dims["assertion_scope"]["value"] == scope,
                           "Claim assertion scope differs")
        axes.add(axis)
        assessment_ids.add(assessment["assessment_id"])

    rounds.require(type(authored["proofs"]) is list
                   and type(authored["structured_proofs"]) is list
                   and type(authored["inspection_entries"]) is list,
                   "Explicit proof and inspection lists required")
    ordinary_specs = [p for p in authored["proofs"] if "paper_context_registration_id" not in p]
    paper_specs = [p for p in authored["proofs"] if "paper_context_registration_id" in p]
    proofs, evidence = make_evidence(reader.root, manifest, original, ordinary_specs,
                                     authored["accessed_at"])
    for proof in proofs:
        # The source selection remains in the pinned spec; v4's unchanged
        # closed literal representation does not admit this author annotation.
        proof.pop("manifest_evidence_id")
    registered, paper_evidence = _registered_paper_evidence(
        reader, manifest, case, paper_specs, authored["accessed_at"], binding)
    proofs.extend(registered)
    evidence.extend(paper_evidence)
    for pair in authored["structured_proofs"]:
        binding.closed(pair, {"proof", "canonical_evidence"}, "structured authored pair")
        proof, item = copy.deepcopy(pair["proof"]), copy.deepcopy(pair["canonical_evidence"])
        rounds.require(proof["kind"] in ({adapter.prior.STRUCTURED, adapter.prior.CATEGORY_STRUCTURED}
                    | adapter.prior.role_kinds(adapter.base_profile(review_profile))),
                       "Unsupported structured proof kind")
        binding.pin(proof["input"])
        rounds.require(primary.get(proof["input"]["path"]) == proof["input"]["sha256"]
                       and item["evidence_id"] == proof["evidence_id"]
                       and item["kind"] == "authority"
                       and item["snapshot_sha256"] == proof["input"]["sha256"]
                       and "quote" not in item,
                       "Structured proof/canonical source differs")
        proofs.append(proof)
        evidence.append(item)
    entries = copy.deepcopy(authored["inspection_entries"])
    classes = {e["input"]["path"]: e for e in case["context_classifications"]}
    for entry in entries:
        binding.closed(entry, adapter.ENTRY_FIELDS, "authored context entry")
        binding.closed(entry["inspection"], adapter.INSPECTION_FIELDS, "authored inspection")
        expected = classes.get(entry["input"]["path"])
        rounds.require(expected is not None and entry["input"] == expected["input"]
                       and entry["source_kind"] == expected["source_kind"]
                       and entry["inspection"]["source_review"] == expected["source_review"]
                       and entry["eligibility"] == "none",
                       "Context differs from frozen independent classification")
        evidence.append(copy.deepcopy(entry["canonical_evidence"]))
    ids = [e["evidence_id"] for e in evidence]
    rounds.require(len(ids) == len(set(ids)) and len(proofs) + len(entries) == len(ids),
                   "Duplicate proof/context/canonical evidence identity")
    for assessment in assessments:
        rounds.require(set(assessment["evidence_ids"]) <= set(ids), "Unknown assessment evidence")
        for dimension in assessment["dimensions"]:
            rounds.require(set(dimension["evidence_ids"]) <= set(assessment["evidence_ids"]),
                           "Dimension link is outside its assessment")
    for finding in metadata["findings"]:
        rounds.require(set(finding["evidence_ids"]) <= set(ids), "Unknown finding evidence")
    packet = reader.json(case["packet"])
    catalog = {"profile": adapter.CATALOG_PROFILE, "occurrence_id": case["occurrence_id"],
               "assertion_scope": scope, "entries": entries}
    catalog_path, proof_path = output + "/inspection-catalog.json", output + "/proofs.json"
    review_path, receipt_path = output + "/review.json", output + "/draft-receipt.json"
    rounds.require(not {catalog_path, proof_path, review_path, receipt_path}
                   & (primary.keys() | additional.keys()), "Cyclic generated source input")
    # Preflight the explicitly selected source branch before any generated file.
    # This verifies own input/policy confinement, never issues qualification.
    if "external_definition_sources" in case:
        binding._primary_sources(
            packet, {"proofs": proofs}, primary, review_profile=review_profile,
            reader=reader, case=case, authored_inputs=additional,
            reviewer={"namespace": str(namespace), "id": identity["id"]})
    catalog_pin = {"path": catalog_path, "sha256": rounds.write(reader.root, catalog_path, catalog)}
    reader.raw(catalog_pin)
    sidecar = {"profile": review_profile, "occurrence_id": case["occurrence_id"],
               "proofs": proofs, "inspection_catalog": catalog_pin}
    binding._primary_sources(
        packet, sidecar, primary, review_profile=review_profile,
        reader=reader, case=case, authored_inputs=additional,
        reviewer={"namespace": str(namespace), "id": identity["id"]})
    proof_pin = {"path": proof_path, "sha256": rounds.write(reader.root, proof_path, sidecar)}
    reader.raw(proof_pin)
    additional.update({p["path"]: p["sha256"] for p in (catalog_pin, proof_pin)})
    closure = primary | additional
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=reader.root, text=True).strip()
    review = {**metadata, "kind": "record", "repository": "CultureBotAI/EdgeMech",
              "skill": review_profile,
              "source": {"git_revision": head, "state": "working_tree", "inputs": [
                  {"path": path, "sha256": sha, "role": "authored v4 review input"}
                  for path, sha in sorted(closure.items())]},
              "targets": [{"target_id": case["occurrence_id"], "path": case["packet"]["path"],
                           "selector": "occurrence_id=" + case["occurrence_id"],
                           "label": case["case_id"], "kind": "snapshot_row",
                           "ownership_note": authored["ownership_note"]}],
              "assessments": assessments, "evidence": evidence}
    review_pin = {"path": review_path, "sha256": rounds.write(reader.root, review_path, review)}
    reader.raw(review_pin)
    # Construction consistency only: no whole-review proof validation, caller
    # anchors or authorization are emitted. Real validation requires late trust.
    proposed_context = {"evidence": {proof["evidence_id"]: {} for proof in proofs},
                        "inspection": {"catalog": catalog_pin,
                            "paper_exclusions": case["paper_exclusions"], "sources": {
                                e["evidence_id"]: {"input": e["input"], "source_kind": e["source_kind"],
                                    "inspection_sha256": binding.digest(e["inspection"])}
                                for e in entries}}}
    adapter._inspection_context(reader.root, review, sidecar, closure, proposed_context,
                                case["occurrence_id"], review_profile=review_profile)
    for path, sha in closure.items():
        reader.raw({"path": path, "sha256": sha})
    reader.recheck()
    rounds.verify(reader.root, manifest_pin["path"])
    rounds.require(selector["runtime"] == binding.runtime_manifest(review_profile=review_profile)
                   and subprocess.check_output(["git", "rev-parse", "HEAD"],
                       cwd=reader.root, text=True).strip() == head,
                   "Author runtime or Git identity changed")
    receipt = {"status": "draft_pending_external_binding", "review_profile": review_profile,
               "case_id": case["case_id"], "selector": copy.deepcopy(selector_pin),
               "manifest": copy.deepcopy(manifest_pin), "authored_spec": copy.deepcopy(spec_pin),
               "declared_reviewer": copy.deepcopy(identity), "reviewer_slot": slot,
               "review": review_pin, "proofs": proof_pin,
               "inspection_catalog": catalog_pin, "authored_inputs": additional,
               "source_inputs": closure, "whole_native_validation_calls": 0,
               "inspection_construction_checked": True, "canonical_persistence": "not_attempted",
               "native_admission": False, "scientific_approval": False,
               "calibration_credit": 0, "production_credit": 0}
    if stage_context_pin is not None:
        receipt["stage_context"] = copy.deepcopy(stage_context_pin)
    rounds.write(reader.root, receipt_path, receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    for key in ("selector", "selector-sha256", "manifest", "manifest-sha256",
                "spec", "spec-sha256", "output"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--review-profile",
                        choices=("v4-context-pending", "v4-union-context-pending",
                                 "v4-union-nonpaper-applicability-context-pending"), required=True)
    args = parser.parse_args()
    import scientific_review_context_binding_20261202 as binding

    adapter = binding.local.adapter
    result = assemble_v4(
        args.root,
        selector_pin={"path": args.selector, "sha256": args.selector_sha256},
        manifest_pin={"path": args.manifest, "sha256": args.manifest_sha256},
        spec_pin={"path": args.spec, "sha256": args.spec_sha256},
        output=args.output,
        review_profile={
            "v4-context-pending": adapter.PROFILE,
            "v4-union-context-pending": adapter.UNION_PROFILE,
            "v4-union-nonpaper-applicability-context-pending": adapter.NONPAPER_PROFILE,
        }[args.review_profile],
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
