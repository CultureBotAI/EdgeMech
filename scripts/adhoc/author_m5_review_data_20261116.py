#!/usr/bin/env python3
"""Assemble authored review data without inventing judgments; 2026-11-16, #180/#181/#192.

Inputs: frozen manifest, one case ID, authored canonical metadata, six compact
assessments and explicit proof specifications. Outputs: exclusive private
review/proof JSON and validation receipt. Computes only pins, literal offsets,
schema representation and canonical outcomes. No retrieval or canonical save.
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

import calibration_round_20261116 as rounds  # noqa: E402

from edgemech.literature_cache import LiteratureCache, verify_quote  # noqa: E402
from edgemech.occurrence_review import (  # noqa: E402
    CATEGORIES,
    DETAILS,
    PROFILE,
    _europepmc_abstract,
    _jats,
    validate_occurrence_review,
)


def input_pin(root, path):
    return {"path": path, "sha256": rounds.digest(rounds.safe(root, path).read_bytes())}


def make_evidence(root, manifest, case, specs, accessed_at):
    files = {eid: pin for pin in manifest["files"] for eid in pin.get("evidence_ids", [])}
    proofs, evidence, seen = [], [], set()
    for authored in specs:
        item = copy.deepcopy(authored)
        eid = rounds.text(item["evidence_id"], "evidence ID")
        rounds.require(eid not in seen, "Duplicate authored evidence ID")
        seen.add(eid)
        mid = item["manifest_evidence_id"]
        rounds.require(mid in case["evidence_ids"] and mid in files, "Evidence outside case")
        pin = files[mid]
        raw_pin = input_pin(root, pin["path"])
        rounds.require(raw_pin["sha256"] == pin["sha256"], "Manifest evidence changed")
        rounds.require("input" not in item, "Input is derived from frozen manifest")
        summary = rounds.text(item.pop("summary"), "evidence summary")
        locator = rounds.text(item.pop("locator"), "authored locator")
        quote = item.pop("quote", None)
        item["input"] = raw_pin
        kind = item["kind"]
        if kind == "packet":
            rounds.require(pin["path"] == case["packet_path"], "Packet proof must use original packet")
            rounds.require(quote is None, "Packet proof cannot contain a quote")
            canonical_kind = "record_content"
        else:
            raw = rounds.safe(root, pin["path"]).read_bytes()
            if kind == "authority":
                rounds.require(pin["role"] == "authority", "Authority proof requires authority input")
                rounds.require(item.get("version") == pin["version"], "Authority version differs")
                text, extractor_kind, canonical_kind = raw.decode(), "authority_text", "authority"
            elif kind == "europepmc_abstract":
                rounds.require(pin["role"] == "evidence", "Paper proof requires frozen evidence input")
                text, _ = _europepmc_abstract(raw, item)
                extractor_kind, canonical_kind = "abstract", "primary_source"
                rounds.require(locator.startswith("abstract;"), "Abstract locator must disclose extent")
            elif kind == "jats":
                rounds.require(pin["role"] == "evidence", "Paper proof requires frozen evidence input")
                text, _ = _jats(raw, item)
                extractor_kind, canonical_kind = "oa_fulltext", "primary_source"
            else:
                raise ValueError("Unsupported proof representation")
            span = verify_quote(LiteratureCache._document(
                {"response_sha256": raw_pin["sha256"]}, extractor_kind, text), quote)
            for key in ("text_sha256", "start", "end", "extractor"):
                rounds.require(key not in item, "Quote offsets are computed from literal text")
                item[key] = span[key]
            locator += f"; chars {span['start']}:{span['end']}"
            quote = span["quote"]
        ev = {"evidence_id": eid, "kind": canonical_kind, "reference": item["reference"],
              "locator": locator, "accessed_at": accessed_at, "support": item["support"],
              "summary": summary, "snapshot_sha256": raw_pin["sha256"]}
        if quote is not None:
            ev["quote"] = quote
        proofs.append(item)
        evidence.append(ev)
    return proofs, evidence


def make_assessments(authored, oid):
    output, seen = [], set()
    for item in authored:
        axis, category = item["axis"], item["category"]
        rounds.require(axis in CATEGORIES and axis not in seen, "Duplicate or unknown axis")
        seen.add(axis)
        rounds.require(category in CATEGORIES[axis] and category != "UNASSESSED", "Incomplete category")
        rounds.require(DETAILS[axis] <= item["dimensions"].keys(), "Missing authored dimensions")
        rounds.require(not {"axis", "category", "scope"} & item["dimensions"].keys(),
                       "Reserved dimension override")
        ids = item["evidence_ids"]
        dims = {"axis": axis, "category": category, "scope": item["scope"], **item["dimensions"]}
        assessment = {
            "assessment_id": axis, "area": "evidence", "topic": axis,
            "outcome": CATEGORIES[axis][category], "summary": item["rationale"],
            "target_ids": [oid], "evidence_ids": ids,
            "dimensions": [{"name": key, "value": value, "definition": key,
                            "evidence_ids": ids} for key, value in dims.items()],
        }
        for key in ("assertion_basis", "report_witnesses"):
            if key in item:
                assessment[key] = copy.deepcopy(item[key])
        output.append(assessment)
    rounds.require(seen == CATEGORIES.keys(), "All six authored axes required")
    return output


def assemble(root, manifest_path, spec_path, output):
    rounds.verify(root, manifest_path)
    initial_spec_pin = input_pin(root, spec_path)
    manifest, authored = rounds.read(root, manifest_path), rounds.read(root, spec_path)
    matches = [c for c in manifest["cases"] if c["case_id"] == authored["case_id"]]
    rounds.require(len(matches) == 1, "Unknown or repeated case")
    case = matches[0]
    destination = rounds.safe(root, output, exists=False)
    rounds.require(Path(output).parts[0] == ".temp" and not destination.exists(),
                   "Output must be a new private .temp directory")
    check = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", output], cwd=root)
    rounds.require(check.returncode == 0, "Output is not gitignored")
    metadata = copy.deepcopy(authored["review"])
    identity = authored["reviewer_identity"]
    for key in ("id", "model", "session_id", "historical_exposure"):
        rounds.text(identity.get(key), "reviewer " + key)
    rounds.require(metadata["reviewer"]["identity"] == identity["id"]
                   and metadata["reviewer"].get("model") == identity["model"]
                   and metadata["reviewer"].get("kind") == "agent",
                   "Canonical reviewer identity/model differs from session identity")
    reserved = {"source", "targets", "assessments", "evidence", "kind", "repository", "skill"}
    rounds.require(not reserved & metadata.keys(), "Canonical mechanical fields are derived")
    packet_path = case["packet_path"]
    packet = rounds.read(root, packet_path)
    proofs, evidence = make_evidence(root, manifest, case, authored["proofs"], authored["accessed_at"])
    assessments = make_assessments(authored["assessments"], case["occurrence_id"])
    sidecar = {"profile": PROFILE, "occurrence_id": case["occurrence_id"], "proofs": proofs,
               "reviewer": identity}
    proof_path, review_path = output + "/proofs.json", output + "/review.json"
    # Preserve authored attempts even if the production validator rejects them.
    rounds.write(root, proof_path, sidecar)
    paths = {manifest_path, spec_path, packet_path, proof_path,
             *(p["path"] for p in packet["inputs"].values()),
             *(p["input"]["path"] for p in proofs)}
    review = {**metadata, "kind": "record", "repository": "CultureBotAI/EdgeMech", "skill": PROFILE,
              "source": {"git_revision": subprocess.check_output(
                  ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
                  "state": "working_tree", "inputs": [
                      {**input_pin(root, path), "role": "authored review input"} for path in sorted(paths)]},
              "targets": [{"target_id": case["occurrence_id"], "path": packet_path,
                           "selector": "occurrence_id=" + case["occurrence_id"],
                           "label": case["case_id"], "kind": "snapshot_row",
                           "ownership_note": authored["ownership_note"]}],
              "assessments": assessments, "evidence": evidence}
    rounds.write(root, review_path, review)
    result = validate_occurrence_review(root, review, packet_path, proof_path)
    rounds.verify(root, manifest_path)
    rounds.require(input_pin(root, spec_path) == initial_spec_pin, "Authored spec changed during assembly")
    receipt = {"status": "validated_draft_only", "case_id": case["case_id"],
               "authored_spec": input_pin(root, spec_path), "review": input_pin(root, review_path),
               "proofs": input_pin(root, proof_path), "validation": result,
               "canonical_persistence": "not_attempted", "scientific_approval": False}
    rounds.write(root, output + "/draft-receipt.json", receipt)
    return receipt


V4_SPEC_FIELDS = {
    "review_profile", "reviewer_slot", "case_id", "review", "reviewer_identity",
    "ownership_note", "accessed_at", "assessments", "assessment_representation",
    "assertion_scope", "proofs", "structured_proofs", "inspection_entries", "authored_inputs",
}
AUTHOR_HELPER = "scripts/adhoc/author_m5_review_data_20261116.py"


def assemble_v4(root, *, selector_pin, manifest_pin, spec_pin, output,
                review_profile="edgemech-occurrence-review/v4-inspection-candidate"):
    """Write a pending v4 draft; an external caller must bind and validate it.

    Prospective integration, 2026-12-01, issues220/228/267. Complete canonical
    assessments preserve authored dimension/finding links. No anchors, action
    registration, case binding, qualification, SAVE or scientific approval is
    generated. The unchanged legacy assemble path remains independent.
    """
    import scientific_review_binding_20261201 as binding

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
    import scientific_review_binding_20261201 as binding

    adapter = binding.local.adapter
    adapter.base_profile(review_profile)
    actual_helper = rounds.digest(Path(__file__).read_bytes())
    rounds.require(AUTHOR_HELPER in files
                   and files[AUTHOR_HELPER]["sha256"] == actual_helper,
                   "V4 author must be in the frozen runtime")
    reader.raw({"path": AUTHOR_HELPER, "sha256": actual_helper})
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
    proofs, evidence = make_evidence(reader.root, manifest, original, authored["proofs"],
                                     authored["accessed_at"])
    for proof in proofs:
        # The source selection remains in the pinned spec; v4's unchanged
        # closed literal representation does not admit this author annotation.
        proof.pop("manifest_evidence_id")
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
    catalog_pin = {"path": catalog_path, "sha256": rounds.write(reader.root, catalog_path, catalog)}
    reader.raw(catalog_pin)
    sidecar = {"profile": review_profile, "occurrence_id": case["occurrence_id"],
               "proofs": proofs, "inspection_catalog": catalog_pin}
    binding._primary_sources(packet, sidecar, primary, review_profile=review_profile)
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


def assemble_adjudication_v4(root, *, selector_pin, manifest_pin, context_pin, spec_pin, output):
    """Construct only a pending adjudication draft using separately pinned stage inputs."""
    import scientific_adjudication_v4_20261201 as adjudication

    return adjudication.assemble_pending(
        root, selector_pin=selector_pin, manifest_pin=manifest_pin,
        context_pin=context_pin, spec_pin=spec_pin, output=output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--review-profile", choices=("legacy", "v4-pending", "v4-union-pending"), default="legacy")
    parser.add_argument("--selector")
    parser.add_argument("--selector-sha256")
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--spec-sha256")
    args = parser.parse_args()
    if args.review_profile in ("v4-pending", "v4-union-pending"):
        from edgemech import occurrence_review_v4 as adapter
        result = assemble_v4(args.root, selector_pin={"path": args.selector, "sha256": args.selector_sha256},
                             manifest_pin={"path": args.manifest, "sha256": args.manifest_sha256},
                             spec_pin={"path": args.spec, "sha256": args.spec_sha256}, output=args.output,
                             review_profile=adapter.UNION_PROFILE if args.review_profile == "v4-union-pending" else adapter.PROFILE)
    else:
        rounds.require(not any((args.selector, args.selector_sha256, args.manifest_sha256,
                                args.spec_sha256)), "V4 pins require explicit v4 profile")
        result = assemble(args.root, args.manifest, args.spec, args.output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
