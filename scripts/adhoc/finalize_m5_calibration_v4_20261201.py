"""Explicit typed v4 technical reduction, 2026-12-01; issues220/228/267.

Consumes externally pinned original-pair artifacts and final citations. One
fresh citation batch replays the complete original/final native seals; unchanged
prior twenty check invocations are reread, not reissued. Legacy finalization and
accounting remain unchanged. No SAVE, science approval, registration or dispatch.
Malformed or incomplete evidence refuses with its pinned originals preserved;
callers must retain the exception and expected20/ten/source-axis obligations.
"""
from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import finalize_m5_calibration_20261116 as legacy
import replay_m5_final_citations_v4_20261201 as citations

stage, binding, rounds = citations.stage, citations.binding, citations.rounds
pairs, accounting = legacy.pairs, legacy.accounting
HELPER = "scripts/adhoc/finalize_m5_calibration_v4_20261201.py"
CONFIG = "edgemech-v4-technical-finalization-config/v1"
RESULT = "edgemech-v4-calibration-technical-finalization/v1"
FIELDS = {"schema", "review_profile", "consumer_sha256", "manifest", "initial_selector",
          "initial_seals", "comparison", "final_selector", "final_context", "final_seal",
          "audit", "pair_config", "pair_canary", "pair_receipt", "citation_config",
          "citation_canary", "citation_receipt"}


def _same(left, right, message):
    rounds.require(binding.digest(left) == binding.digest(right), message)


def _limits(record):
    rounds.require(record["native_admission"] is False and record["scientific_approval"] is False
                   and type(record["calibration_credit"]) is int and record["calibration_credit"] == 0
                   and type(record["production_credit"]) is int and record["production_credit"] == 0,
                   "Unexpected admission or credit")


def _external(pin, readers):
    # Use the maintained strict absolute-pin reader and retain a final reread.
    raw = pairs._v4_external(pin)
    readers.append(deepcopy(pin))
    return raw


def _external_json(pin, readers):
    return json.loads(_external(pin, readers), object_pairs_hook=rounds.unique_object)


def _runtime(manifest):
    files = {item["path"]: item for item in manifest["files"]}
    sources = ((HELPER, __file__), (citations.HELPER, citations.__file__),
               ("scripts/adhoc/finalize_m5_calibration_20261116.py", legacy.__file__),
               ("scripts/adhoc/calibration_adjudication_gates_20261116.py", accounting.__file__))
    result = {}
    for name, source in sources:
        digest = rounds.digest(Path(source).read_bytes())
        rounds.require(name in files and files[name]["sha256"] == digest,
                       "Finalizer dependency not frozen before authorship: " + name)
        result[name] = digest
    result.update(citations._runtime(manifest))
    return result


def _original_pair(row, entry, source, document, matrix, settings, directory, external):
    """Reconstruct the existing pair row from immutable artifacts/current inputs.

    The original sealed validation was freshly replayed by the final citation
    call. Equality with the entire current saved document and its actual prior
    check result is required; no success label stands in for either artifact.
    """
    root = source.root
    rounds.require(row["status"] == "passed" and row["errors"] == []
                   and all(entry[key] is not None for key in ("review", "markdown", "check_binding")),
                   "Unverified original canonical slot; expected twenty remain required")
    path = entry["review"]["path"]
    rounds.require(Path(path).name == "review.yaml"
                   and entry["markdown"]["path"] == str(Path(path).with_name("review.md")),
                   "Original Markdown sibling differs")
    source.raw(entry["review"])
    source.raw(entry["markdown"])
    saved = binding.local.read_review(root, path)
    original = next(item for item in document["validations"] if item["case_id"] == entry["case_id"])
    late = source.json(original["case_binding"])
    authored, anchors = source.json(late["review"]), source.json(late["anchors"])
    _same(saved, authored, "Saved whole review differs from freshly checked original")
    control = entry["check_binding"]
    registration = source.json(control["registration"])
    rounds.require(registration["actions"] == ["check"] and registration["storage_authorization"] is None
                   and control["expected_anchors_sha256"] == late["anchors_sha256"],
                   "Original check action or anchors differ")
    binding.local._authorize("check", root, authored, anchors, registration,
                             control["expected_registration_sha256"], control["expected_anchors_sha256"],
                             control["expected_runtime_sha256"])
    out = directory / entry["reviewer"] / entry["case_id"]
    attempt = out / "check-attempt"
    command = row["canonical_command"]
    expected_argv = [settings["python"], "-B", "-m", "edgemech.occurrence_profile", "check",
                     "--root", str(root), "--review", path, "--packet", late["packet"]["path"],
                     "--proofs", late["proofs"]["path"], "--anchors", late["anchors"]["path"],
                     "--registration", control["registration"]["path"], "--attempt-dir", str(attempt),
                     "--expected-anchors-sha256", control["expected_anchors_sha256"],
                     "--expected-registration-sha256", control["expected_registration_sha256"],
                     "--expected-runtime-sha256", control["expected_runtime_sha256"]]
    rounds.require(type(command["exit_code"]) is int,
                   "Original check exit code must be an integer")
    rounds.require(command["argv"] == expected_argv and command["cwd"] == str(root)
                   and command["exit_code"] == 0 and command["timed_out"] is False,
                   "Original actual check command differs")
    for key, name in (("receipt", "command.json"), ("stdout", "stdout.log"), ("stderr", "stderr.log")):
        rounds.require(command[key]["path"] == str(out / "command" / name), "Original command artifact path differs")
    _same(_external_json(command["receipt"], external),
          {key: value for key, value in command.items() if key != "receipt"}, "Original command receipt differs")
    final = _external_json(command["stdout"], external)
    _external(command["stderr"], external)  # Warnings are retained, not assumed empty.
    nested_raw = _external(row["actual_validation"], external)
    nested = json.loads(nested_raw, object_pairs_hook=rounds.unique_object)
    binding.local._result_limits(nested)
    rounds.require(row["actual_validation"]["path"] == str(attempt / "VALIDATION-RESULT.json"),
                   "Original persisted validation path differs")
    _same(nested, original["result"]["validation"], "Prior actual check differs from fresh original native replay")
    action_reader = binding.Reader(attempt)
    final_raw = rounds.input_bytes(attempt, "FINAL.json")
    final_pin = {"path": "FINAL.json", "sha256": rounds.digest(final_raw)}
    _same(action_reader.json(final_pin), final, "Persisted original action summary differs")
    rounds.require(type(final["v4_validation_calls_attempted"]) is int
                   and type(final["shared_save_calls_attempted"]) is int
                   and type(final["validation_result"]["bytes"]) is int,
                   "Original action counters and result bytes must be integers")
    rounds.require(final["profile"] == binding.local.PROFILE
                   and final["status"] == "LOCAL_ACTION_COMPLETED_NOT_ADMITTED"
                   and final["action"] == "check" and final["review"] == path
                   and final["v4_validation_calls_attempted"] == 1
                   and final["shared_save_calls_attempted"] == 0 and final["postchecks"] == "MATCH"
                   and final["validation_result"] == {"path": "VALIDATION-RESULT.json",
                       "sha256": rounds.digest(nested_raw), "bytes": len(nested_raw)},
                   "Unexpected original check response")
    _limits(final)
    mapping = original["result"]["evidence_mapping"]
    sidecar = source.json(late["proofs"])
    declared = {item["evidence_id"]: item for item in sidecar["proofs"]}
    proof_rows, contexts = [], []
    for eid, item in mapping.items():
        if item["representation"] == "proof":
            rounds.require(item["proof_verified"] is True and eid in declared, "Original proof mapping differs")
            proof_rows.append({"evidence_id_sha256": pairs.sha(eid.encode()), "proof_count": 1,
                               "status": "passed", "kind": declared[eid]["kind"], "mapping": item})
        else:
            rounds.require(item["representation"] == "inspection_context" and item["proof_verified"] is False
                           and item["eligibility"] == "none" and eid in nested["inspection_context"],
                           "Original context gained proof eligibility")
            contexts.append({"evidence_id_sha256": pairs.sha(eid.encode()), "mapping": item,
                             "proof_credit": 0, "quote_credit": 0, "capability_credit": 0})
    rounds.require(len(proof_rows) == nested["verified_evidence"]
                   and len(contexts) == nested["inspected_context_entries"], "Original typed denominator differs")
    expected = {"reviewer": entry["reviewer"], "case_id": entry["case_id"],
                "occurrence_id": nested["occurrence_id"], "status": "passed", "errors": [],
                "review_id_sha256": pairs.sha(saved["review_id"].encode()), "canonical_pair_replayed": True,
                "canonical_command": command, "action_summary": final, "actual_validation": row["actual_validation"],
                "authored_saved_document_equal": True, "adaptation_parity": {"status": "passed"},
                "proofs": proof_rows, "inspection_context": contexts, "unknown_proof_denominator": False,
                "verified_evidence": nested["verified_evidence"], "verified_quotes": nested["verified_quotes"],
                "canonical_pair": {key: entry[key] for key in ("review", "markdown")}}
    _same(row, expected, "Original pair row differs from complete artifact correspondence")
    case = next(case for case in matrix["cases"] if case["case_id"] == entry["case_id"])
    _same(stage.initial._v4_project(saved, mapping, case), case, "Original matrix parity differs")
    action_reader.recheck()
    return (source, authored, anchors, registration, control, action_reader)


def _checked_pairs(root, config, context, originals, manifest, external):
    reader, pair_config, pair_manifest, cases = pairs._v4_config(root, config["pair_config"])
    _same(pair_manifest, manifest, "Original pair manifest differs")
    rounds.require(pair_config["manifest"] == config["manifest"]
                   and pair_config["selector"] == config["initial_selector"], "Original pair selector differs")
    for slot, settings in pair_config["reviewers"].items():
        _same({key: settings[key] for key in ("root", "seal")}, context["initial_seals"][slot],
              "Original pair root/seal differs")
    # This maintained canary readback launches no target command.
    canary = pairs.check_v4_canary(root, config_pin=config["pair_config"], canary_pin=config["pair_canary"])
    _external(config["pair_canary"], external)
    receipt = _external_json(config["pair_receipt"], external)
    directory = Path(config["pair_receipt"]["path"]).parent
    rounds.require(Path(config["pair_receipt"]["path"]).name == "receipt.json"
                   and receipt["schema"] == pairs.V4_RECEIPT and receipt["mode"] == "batch"
                   and receipt["config"] == config["pair_config"]
                   and receipt["manifest"] == config["manifest"]
                   and receipt["selector"] == config["initial_selector"]
                   and receipt["consumer_sha256"] == pair_config["consumer_sha256"]
                   and receipt["review_profile"] == config["review_profile"]
                   and receipt["context_errors"] == {}, "Incomplete or different original pair receipt")
    _limits(receipt)
    _same(pairs._v4_artifacts(directory), receipt["artifact_pins"], "Original batch artifacts changed")
    expected_keys = {(slot, cid) for slot in pair_config["reviewers"] for cid in cases}
    rows = receipt["rows"]
    keys = [(row["reviewer"], row["case_id"]) for row in rows]
    rounds.require(len(keys) == len(set(keys)) == 20 and set(keys) == expected_keys,
                   "Twenty original slots required without omissions or duplicates")
    rounds.require(len({row.get("review_id_sha256") for row in rows}) == 20,
                   "Original review identities are repeated or absent")
    entries = {(entry["reviewer"], entry["case_id"]): entry for entry in pair_config["entries"]}
    by_slot = dict(zip(("reviewer-a", "reviewer-b"), originals, strict=True))
    checks = []
    for source, _, _ in originals:
        for item in manifest["files"]:
            source.raw({key: item[key] for key in ("path", "sha256")})
    for row in rows:
        source, document, matrix = by_slot[row["reviewer"]]
        checks.append(_original_pair(row, entries[row["reviewer"], row["case_id"]], source, document,
                                     matrix, pair_config["reviewers"][row["reviewer"]], directory, external))
    rounds.require(set(receipt["contexts"]) == set(by_slot), "Both original contexts required")
    for slot, (source, document, _) in by_slot.items():
        _, _, completion = stage.initial._v4_outputs(source.root, context["initial_seals"][slot]["seal"])
        expected = {"root": str(source.root), "seal": context["initial_seals"][slot]["seal"],
                    "matrix": document["matrix"], "receipt": completion,
                    "original_saved_at": document["saved_at"],
                    "inputs": [{"path": path, "sha256": sha} for path, sha in sorted(source.pins.items())]}
        _same(receipt["contexts"][slot], expected, "Original complete input union or receipt differs")
    totals = pairs.summary(deepcopy(rows), "batch")
    totals.update(inspected_context_entries=sum(len(row["inspection_context"]) for row in rows),
                  context_proof_credit=0, context_quote_credit=0, context_capability_credit=0)
    _same(receipt["summary"], totals, "Original summary differs from actual twenty rows")
    reader.recheck()
    return receipt, checks, directory, reader, canary


def audited_gates(protocol, manifest, matrices, comparison, audit):
    """Use unchanged pure legacy audit/counting helpers after real v4 checks."""
    cases = {case["case_id"]: case for case in manifest["cases"]}
    thresholds = protocol["thresholds"]
    final = accounting.final_labels(audit, cases)
    initial = [{case["case_id"]: {a["axis"]: a["category"] for a in case["assessments"]}
                for case in matrix["cases"]} for matrix in matrices]
    critical_a = accounting.audit_critical(audit["critical_label_audit"], accounting.expected_critical([
        (matrix["reviewer"]["id"], labels) for matrix, labels in zip(matrices, initial, strict=True)]), cases)
    critical_f = accounting.audit_critical(audit["final_critical_label_audit"],
        accounting.expected_critical([("adjudicated", final)]), cases)
    disagreements, blocking = accounting.dispositions(audit["disagreement_dispositions"], comparison["disagreements"])
    errors = sum(item["unsupported_labels"] for group in (critical_a, critical_f) for item in group.values())
    gates = {"final_authored_axes": accounting.gate(sum(len(row) for row in final.values()), thresholds["final_authored_axes"]),
             "resolved_claims": accounting.gate(sum(row["claim"] in rounds.RESOLVED["claim"] for row in final.values()), thresholds["resolved_claims"]),
             "resolved_source_fidelity": accounting.gate(sum(row["source_fidelity"] in rounds.RESOLVED["source_fidelity"] for row in final.values()), thresholds["resolved_source_fidelity"]),
             "resolved_modeling_per_axis": {axis: accounting.gate(sum(row[axis] in rounds.RESOLVED[axis] for row in final.values()), thresholds["resolved_modeling_per_axis"]) for axis in rounds.MODEL_AXES},
             "critical_overclaims": {"unsupported_labels": errors, "maximum": thresholds["critical_overclaims"]["maximum"],
                                      "passed": errors <= thresholds["critical_overclaims"]["maximum"]},
             "disagreement_disposition": {"blocking_unresolved_disagreements": blocking, "passed": blocking == 0}}
    nontrivial = audit["nontrivial"]
    rounds.text(nontrivial["rationale"], "nontrivial exercise rationale")
    independent = {case["case_id"] for case in audit["final_cases"] for item in case["assessments"]
                   if item["axis"] == "claim" and item.get("assertion_basis", "independent") == "independent"}
    for field, name, eligible in (
        ("exact_paper_claim_cases", "exact_paper_backed_directional_claims",
         {cid for cid, row in final.items() if row["claim"] in rounds.RESOLVED["claim"] and cid in independent
          and row["literature"] in {"SUPPORTS", "REFUTES", "CONFLICTING"}}),
        ("exact_authority_incorrect_cases", "exact_authority_backed_incorrect_model_judgments",
         {cid for cid, row in final.items() if any(row[axis] == "INCORRECT" for axis in rounds.MODEL_AXES)})):
        ids = nontrivial[field]
        rounds.require(type(ids) is list and all(type(cid) is str for cid in ids)
                       and len(ids) == len(set(ids)) and set(ids) <= eligible, "Invalid authored exact exercise cases")
        gates[name] = {**accounting.gate(len(ids), thresholds[name]), "case_ids": list(ids)}
    supplemental = legacy.supplemental_audit({"audit": audit, "manifest": manifest,
                                             "reviewer_a": matrices[0], "reviewer_b": matrices[1]})
    applicable = protocol["experimental_literature"]["applicable_case_ids"]
    not_applicable = protocol["experimental_literature"]["not_applicable_case_ids"]
    return {"initial_gates": deepcopy(comparison["initial_gates"]), "final_gates": gates,
            "initial_critical_label_classes": critical_a, "final_critical_label_classes": critical_f,
            "disagreements": disagreements, "supplemental_semantic_audit": supplemental,
            "final_categories": final,
            "literature": {"all_ten": {cid: row["literature"] for cid, row in final.items()},
                "experimental_denominator": protocol["experimental_literature"]["denominator"],
                "exact_directional": sum(final[cid]["literature"] in {"SUPPORTS", "REFUTES", "CONFLICTING"} for cid in applicable),
                "applicability_deviations": [{"case_id": cid, "category": row["literature"]} for cid, row in final.items()
                    if (cid in applicable and row["literature"] == "NOT_APPLICABLE")
                    or (cid in not_applicable and row["literature"] != "NOT_APPLICABLE")],
                "exercise_count_policy": "unchanged_legacy_count_retained_no_silent_seven_case_filter"}}


def typed_technical_gate(pair_receipt, citation_receipt, manifest, audit):
    """Typed correspondence counts; the frontend must first establish provenance."""
    required = legacy.expected_citations(audit, manifest)
    _, rows = citations.legacy.expected_rows(audit, {"rows": citation_receipt["rows"]}, manifest)
    rounds.require(citation_receipt["mode"] == "batch" and pair_receipt["mode"] == "batch", "Complete batches required")
    inventory = citation_receipt["canonical_evidence_inventory"]
    items = {(item["case_id"], item["canonical_evidence_id"]): item for item in inventory}
    rounds.require(len(items) == len(inventory), "Repeated final canonical evidence identity")
    observed, contexts, proofs, literals, problems = set(), 0, 0, 0, []
    paper_support, authority_axes = {}, {}
    final_axes = {case["case_id"]: {a["axis"]: a for a in case["assessments"]} for case in audit["final_cases"]}
    for row in rows:
        for item in row["items"]:
            key = row["case_id"], item["canonical_evidence_id"]
            rounds.require(key in items and key not in observed
                           and item["manifest_evidence_id"] == row["evidence_id"], "Lost/repeated final item mapping")
            _same({k: v for k, v in items[key].items() if k != "case_id"}, item, "Final row/inventory item differs")
            observed.add(key)
            if item["representation"] == "inspection_context":
                rounds.require(item["proof_verified"] is False and item["eligibility"] == "none"
                               and item["literal_quote_verified"] is False
                               and not item["qualified_exact_refuting_cells"] and not item["exact_paper_directions"],
                               "Inspection acquired proof/quote/capability credit")
                contexts += 1
                continue
            rounds.require(item["representation"] == "proof" and item["proof_verified"] is True, "Final proof not verified")
            proofs += 1
            literals += item["literal_quote_verified"]
            if (item["kind"] in citations.PAPERS and item["literal_quote_verified"] is True
                    and item["scope"] == "exact" and item["support"] in {"supports", "refutes"}
                    and {"claim", "literature"} <= set(item["axes"])
                    and {"claim", "literature"} <= set(item["proof"]["axes"])):
                paper_support.setdefault(row["case_id"], set()).add(item["support"])
            if item["kind"] in citations.STRUCTURED and item["scope"] == "exact" and item["support"] == "refutes":
                for cell in item["qualified_exact_refuting_cells"]:
                    axis, dimension = cell["axis"], cell["dimension"]
                    if axis not in rounds.MODEL_AXES or final_axes[row["case_id"]][axis]["category"] != "INCORRECT":
                        continue
                    purpose = dimension if dimension in {"identity", "definition"} else "modeling"
                    if (cell in item["qualification"]["eligible_coverage"] and axis in item["axes"]
                            and dimension in item["dimensions"].get(axis, [])
                            and dimension in citations.native.literal.DETAILS[axis]
                            and any(citations.native._matches(cell, purpose, axis, dimension, field,
                                final_axes[row["case_id"]][axis]["scope"]) for field in citations.native.FIELDS[axis])):
                        authority_axes.setdefault(row["case_id"], set()).add(axis)
    rounds.require(observed == {key for key, item in items.items() if item["axes"]}, "Linked final inventory omitted")
    expected_pairs = {(slot, case["case_id"]) for slot in ("reviewer-a", "reviewer-b") for case in manifest["cases"]}
    pair_rows = pair_receipt["rows"]
    keys = [(row["reviewer"], row["case_id"]) for row in pair_rows]
    if len(keys) != 20 or len(set(keys)) != 20 or set(keys) != expected_pairs:
        problems.append("twenty_original_pair_slots_incomplete")
    unknown = sum(row.get("unknown_proof_denominator") is not False for row in pair_rows)
    passed = sum(row.get("status") == "passed" and row.get("canonical_pair_replayed") is True
                 and not row.get("errors") for row in pair_rows)
    if passed != 20 or unknown or pair_receipt["context_errors"]:
        problems.append("original_pair_or_proof_replay_incomplete")
    for cid, needed in legacy.exact_paper_requirements(audit).items():
        if not needed <= paper_support.get(cid, set()):
            problems.append("exact_directional_paper_witness_missing:" + cid)
    for cid, needed in legacy.exact_authority_requirements(audit).items():
        if not needed & authority_axes.get(cid, set()):
            problems.append("qualified_exact_refuting_model_witness_missing:" + cid)
    return {"passed": not problems, "problems": problems,
            "canonical_pairs": {"expected": 20, "retained": len(pair_rows), "verified": passed},
            "initial_proofs": {"known_expected": sum(len(row["proofs"]) for row in pair_rows),
                               "unknown_denominator_slots": unknown},
            "final_drafts": 10, "final_authored_axes": 60,
            "final_source_slots": len(required), "final_source_axis_links": sum(map(len, required.values())),
            "final_linked_proof_items": proofs, "final_linked_literal_quotes": literals,
            "final_inspection_correspondences": contexts, "inspection_proof_credit": 0,
            "inspection_quote_credit": 0, "inspection_capability_credit": 0,
            "paper_directions": {cid: sorted(values) for cid, values in paper_support.items()},
            "qualified_refuting_axes": {cid: sorted(values) for cid, values in authority_axes.items()}}


def finalize_v4(root, *, config_pin):
    """Read-only engineering/accounting result, never operational admission."""
    reader, external = binding.Reader(root), []
    config = binding.closed(reader.json(config_pin), FIELDS, "explicit v4 finalization config")
    rounds.require(config["schema"] == CONFIG and config["review_profile"] == binding.local.adapter.PROFILE,
                   "Explicit v4 schema/profile required; no legacy inference")
    manifest, audit = reader.json(config["manifest"]), reader.json(config["audit"])
    runtime = _runtime(manifest)
    rounds.require(config["consumer_sha256"] == runtime[HELPER], "External finalizer source differs")
    citation_config = reader.json(config["citation_config"])
    rounds.require(citation_config["manifest"] == config["manifest"] and citation_config["audit"] == config["audit"]
                   and citation_config["final_seal"] == config["final_seal"], "Citation configuration selects other inputs")
    retained = reader.json(config["citation_receipt"])
    rounds.require(retained["mode"] == "batch" and retained["canary"] == config["citation_canary"], "Pinned citation batch/canary differs")
    actual = citations.replay_final_citations_v4(root, config_pin=config["citation_config"],
        mode="batch", canary_pin=config["citation_canary"])
    stable = {key: value for key, value in actual.items() if key != "observed_at_utc"}
    retained_clock = citations._check_canary(reader, config["citation_receipt"], stable)
    document, _, _ = stage._outputs(reader.root, config["final_seal"])
    rounds.require(document["selector"] == config["final_selector"]
                   and document["stage_context"] == config["final_context"] and document["audit"] == config["audit"],
                   "Final stage selector/context/audit differs")
    selected, _, _, _ = stage._selector(reader, config["final_selector"], config["manifest"])
    context, originals = stage._context(reader, selected, config["final_selector"], config["manifest"],
                                         config["final_context"], replay=False)
    rounds.require(context["initial_selector"] == config["initial_selector"]
                   and context["initial_seals"] == config["initial_seals"]
                   and context["comparison"] == config["comparison"], "Original context differs from external finalizer binding")
    comparison = reader.json(config["comparison"])
    rounds.require(audit["round_id"] == manifest["round_id"] and audit["package_sha256"] == comparison["package_sha256"],
                   "Authored audit round/package differs")
    for key in ("id", "model", "session_id"):
        rounds.require(audit["adjudicator"][key] == document["reviewer"][key], "Audit adjudicator differs from final binding")
    pair_receipt, checks, directory, pair_reader, pair_canary = _checked_pairs(
        root, config, context, originals, manifest, external)
    protocol, _ = rounds.baseline(reader.root)
    evaluated = audited_gates(protocol, manifest, [matrix for _, _, matrix in originals], comparison, audit)
    technical = typed_technical_gate(pair_receipt, actual, manifest, audit)
    integrity = audit["evidence_integrity"]
    rounds.require(integrity["status"] in {"passed", "failed", "unavailable"}, "Invalid authored integrity status")
    rounds.text(integrity["rationale"], "authored integrity rationale")
    paths = integrity["receipt_paths"]
    rounds.require(type(paths) is list and len(paths) == len(set(paths)), "Integrity receipt paths repeated")
    for path in paths:
        raw = rounds.input_bytes(reader.root, path)
        rounds.require(bool(raw), "Empty authored integrity receipt")
        reader.raw({"path": path, "sha256": rounds.digest(raw)})
    required_fraction = protocol["thresholds"]["evidence_replay"]["required_fraction"]
    rounds.require(required_fraction == 1.0, "Unsupported changed evidence-integrity threshold")
    evaluated["final_gates"]["evidence_replay"] = {"required_fraction": required_fraction,
        "authored_status": integrity["status"], "passed": technical["passed"] and integrity["status"] == "passed"}
    for source, authored, anchors, registration, control, action_reader in checks:
        binding.local._authorize("check", source.root, authored, anchors, registration,
            control["expected_registration_sha256"], control["expected_anchors_sha256"], control["expected_runtime_sha256"])
        action_reader.recheck()
    stage._recheck(reader.root, document)
    stage._parents_recheck(originals)
    pair_reader.recheck()
    reader.recheck()
    for pin in external:
        pairs._v4_external(pin)
    _same(pairs._v4_artifacts(directory), pair_receipt["artifact_pins"], "Original artifacts changed during reduction")
    _same(pairs._v4_artifacts(Path(config["pair_canary"]["path"]).parent),
          pair_canary["artifact_pins"], "Original canary artifacts changed during reduction")
    _same(_runtime(manifest), runtime, "Finalizer runtime changed")
    numeric = (all(legacy.gate_leaves(evaluated["initial_gates"]))
               and all(legacy.gate_leaves(evaluated["final_gates"]))
               and evaluated["supplemental_semantic_audit"]["passed"])
    return {"schema": RESULT, "status": "TYPED_TECHNICAL_AND_AUTHORED_GATES_REPORTED_NOT_ADMITTED",
            "observed_at_utc": datetime.now(timezone.utc).isoformat(), "config": deepcopy(config_pin),
            "runtime": runtime, "technical": technical, "accounting": evaluated,
            "numeric_and_authored_gates_passed": numeric,
            "retained_citation_observed_at_utc": retained_clock,
            "fresh_citation_observed_at_utc": actual["observed_at_utc"],
            "pair_receipt": config["pair_receipt"], "citation_receipt": config["citation_receipt"],
            "new_original_pair_cli_invocations": 0, "fresh_complete_citation_replays": 1,
            "pair_evidence_scope": "unchanged_prior_actual_checks_reread_against_fresh_complete_original_seals",
            "adjudicator_production_canary": "separate_existing_requirement_not_verified_here",
            "new_invocation_gate_satisfaction": "not_claimed_for_a_gate_requiring_a_new_invocation",
            "native_admission": False, "scientific_approval": False, "scientific_calibration_passed": False,
            "calibration_credit": 0, "production_credit": 0, "remaining_90_authorized_by_result": False,
            "expansion_authorized": False, "canonical_persistence": "not_attempted"}
