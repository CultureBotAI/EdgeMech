"""Typed final citation correspondence after complete real v4 seal replay.

2026-12-01; issues220/228/267. Fixed-profile, externally pinned data only.
The original final reader and finalizer remain unchanged. Inspection is retained
without proof, quote or capability credit. This API neither saves nor approves
reviews, assesses scientific correctness, allocates quotations, or dispatches
workers. Callers must retain exceptions and returned records outside old seals.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import replay_m5_round02_final_citations_20261116 as legacy
import scientific_context_adjudication_20261202 as stage

from edgemech import occurrence_review_v3 as native

binding, rounds = stage.binding, stage.rounds
HELPER = "scripts/adhoc/replay_scientific_context_final_citations_20261202.py"
LEGACY = "scripts/adhoc/replay_m5_round02_final_citations_20261116.py"
LEGACY_PAIRS = "scripts/adhoc/replay_m5_round02_pairs_20261116.py"
CONFIG = "edgemech-supplemental-context-final-citation-config/v1-candidate"
RESULT = "edgemech-supplemental-context-final-citation-replay/v1-candidate"
PAPERS = {"jats", "europepmc_abstract"}
STRUCTURED = {native.STRUCTURED, native.ROLE_STRUCTURED, native.UNION_ROLE_STRUCTURED,
              native.CATEGORY_STRUCTURED}


def _require(condition, message):
    rounds.require(condition, message)


def _runtime(manifest):
    """Require the loaded consumer and reused helpers in the original freeze."""
    files = {item["path"]: item for item in manifest["files"]}
    result = {}
    for path, source in ((HELPER, __file__), (LEGACY, legacy.__file__),
                         (LEGACY_PAIRS, legacy.pairs.__file__),
                         (stage.HELPER, stage.__file__)):
        sha = rounds.digest(Path(source).read_bytes())
        _require(path in files and files[path]["sha256"] == sha,
                 "Citation consumer/dependency was not frozen before authorship: " + path)
        result[path] = sha
    return result


def _axes(review):
    result = {}
    for assessment in review["assessments"]:
        dims = {item["name"]: item for item in assessment["dimensions"]}
        axis = dims["axis"]["value"]
        _require(axis not in result, "Repeated canonical axis")
        result[axis] = (assessment, dims)
    _require(set(result) == set(rounds.CATEGORIES), "Incomplete canonical axes")
    return result


def _structured_cells(review, eid, proof, validation):
    """Report only actually qualified exact cells linked to an INCORRECT axis.

    This reports a technical exercise candidate, never a scientific decision.
    Field, dimension, scope and polarity remain distinct; context coverage is
    deliberately excluded even if the same witness carries eligible coverage.
    """
    witnesses = validation["authority_candidates"]
    _require(eid in witnesses, "Structured proof lacks actual qualified replay")
    witness = witnesses[eid]
    use = witness["candidate_replay"] if proof["kind"] == native.STRUCTURED else witness["evidence_use"]
    _require(use["evidence_id"] == eid, "Qualified evidence identity differs")
    coverage = native._coverage(witnesses, eid, eligible=True)
    cells = []
    for axis, (assessment, dims) in _axes(review).items():
        if (axis not in native.FIELDS or dims["category"]["value"] != "INCORRECT"
                or eid not in assessment["evidence_ids"]):
            continue
        if use["scope"] != "exact" or use["support"] != "refutes" or axis not in use["axes"]:
            continue
        for dimension in native.literal.DETAILS[axis]:
            if eid not in dims[dimension]["evidence_ids"]:
                continue
            purpose = dimension if dimension in {"identity", "definition"} else "modeling"
            for field in native.FIELDS[axis]:
                for cell in coverage:
                    if native._matches(cell, purpose, axis, dimension, field, dims["scope"]["value"]):
                        if cell not in cells:
                            cells.append(deepcopy(cell))
    return cells


def _typed_item(review, eid, mapping, proofs, contexts, validation):
    evidence = next(item for item in review["evidence"] if item["evidence_id"] == eid)
    axes, dimensions, findings = binding.local.adapter._links(review, eid)
    identity_key, identity = stage.initial._source_identity(mapping)
    item = {"canonical_evidence_id": eid, identity_key: identity,
            "input": deepcopy(mapping["input"]), "canonical_evidence": deepcopy(evidence),
            "axes": axes, "dimensions": dimensions, "finding_ids": findings,
            "literal_quote_verified": False, "exact_paper_directions": [],
            "qualified_exact_refuting_cells": [], "scientific_credit": 0}
    if mapping["representation"] == "inspection_context":
        _require(mapping["proof_verified"] is False and mapping["eligibility"] == "none"
                 and eid in contexts and eid not in proofs, "Inspection partition differs")
        actual = validation["inspection_context"][eid]
        _require(actual["proof_verified"] is False and actual["eligibility"] == "none"
                 and actual["input"] == mapping["input"], "Inspection replay correspondence differs")
        entry = contexts[eid]
        _require(entry["canonical_evidence"] == evidence and entry["input"] == mapping["input"],
                 "Inspection catalog changed")
        if identity_key == "supplemental_context_id":
            _require(entry["source_kind"] == mapping["source_kind"]
                     and entry["inspection"]["source_review"] == mapping["source_review"],
                     "Supplemental catalog/source-review correspondence differs")
            item["supplemental_mapping"] = deepcopy(mapping)
        item.update(representation="inspection_context", proof_verified=False, eligibility="none",
                    correspondence_verified=True, inspected_context=deepcopy(entry))
        return item
    _require(identity_key == "manifest_evidence_id"
             and mapping["representation"] == "proof" and mapping["proof_verified"] is True
             and eid in proofs and eid not in contexts, "Proof partition differs")
    proof = proofs[eid]
    _require(proof["input"] == mapping["input"], "Proof input differs from checked mapping")
    kind = proof["kind"]
    _require(kind in PAPERS | STRUCTURED | {"packet", "authority"}, "Unknown typed proof kind")
    use = proof
    if kind in STRUCTURED:
        witness = validation["authority_candidates"][eid]
        use = witness["candidate_replay"] if kind == native.STRUCTURED else witness["evidence_use"]
    item.update(representation="proof", proof_verified=True, kind=kind,
                proof=deepcopy(proof), scope=use["scope"], support=use["support"])
    if kind in PAPERS | {"authority"}:
        # The complete seal check has already replayed identity, literal bytes,
        # offsets, aliases and budgets against this exact whole canonical review.
        _require(bool(evidence.get("quote")), "Replayed literal quote missing")
        item["literal_quote_verified"] = True
    if kind in PAPERS:
        if (proof["scope"] == "exact" and proof["support"] in {"supports", "refutes"}
                and {"claim", "literature"} <= set(proof["axes"])
                and {"claim", "literature"} <= set(axes)):
            item["exact_paper_directions"] = [proof["support"]]
    elif kind in STRUCTURED:
        item["qualified_exact_refuting_cells"] = _structured_cells(review, eid, proof, validation)
        item["qualification"] = deepcopy(validation["authority_candidates"][eid]["qualification"])
    return item


def _group_items(case, items):
    grouped = {}
    for item in items:
        if item["axes"]:
            key = "supplemental_context_id" if "supplemental_context_id" in item else "manifest_evidence_id"
            grouped.setdefault((key, item[key]), []).append(item)
    rows = []
    for (key, identity), group in sorted(grouped.items()):
        row = {"case_id": case["case_id"], "occurrence_id": case["occurrence_id"],
               "final_axes": sorted({axis for item in group for axis in item["axes"]}),
               "items": group, "correspondence_verified": True}
        row["evidence_id" if key == "manifest_evidence_id" else key] = identity
        rows.append(row)
    return rows


def _project(reader, document, manifest, audit):
    cases = {case["case_id"]: case for case in manifest["cases"]}
    rows, inventory = [], []
    _require(len(document["validations"]) == 10
             and {item["case_id"] for item in document["validations"]} == set(cases),
             "Complete ten final validations required")
    for validated in document["validations"]:
        cid = validated["case_id"]
        review = reader.json(validated["review"])
        sidecar = reader.json(validated["proofs"])
        catalog = reader.json(sidecar["inspection_catalog"])
        result = validated["result"]
        mapping, actual = result["evidence_mapping"], result["validation"]
        binding.local._result_limits(actual, review_profile=document["review_profile"])
        _require(actual["occurrence_id"] == cases[cid]["occurrence_id"], "Final occurrence differs")
        proofs = {item["evidence_id"]: item for item in sidecar["proofs"]}
        contexts = {item["evidence_id"]: item for item in catalog["entries"]}
        ids = [item["evidence_id"] for item in review["evidence"]]
        _require(len(ids) == len(set(ids)) and set(ids) == set(mapping)
                 == proofs.keys() | contexts.keys() and not proofs.keys() & contexts.keys(),
                 "Whole canonical evidence partition differs")
        items = []
        for eid in ids:
            item = _typed_item(review, eid, mapping[eid], proofs, contexts, actual)
            inventory.append({"case_id": cid, **deepcopy(item)})
            items.append(item)
        rows.extend(_group_items(cases[cid], items))
    # Preserve the existing exact ten-case/source/axis denominator, including
    # inspection-only links. They are correspondence rows, never literal proof.
    original = [r for r in rows if "evidence_id" in r]
    supplemental = [r for r in rows if "supplemental_context_id" in r]
    _, ordered = legacy.expected_rows(audit, {"rows": original}, manifest)
    expected = {}
    for case in audit["final_cases"]:
        for axis in case["assessments"]:
            identities = axis["supplemental_context_ids"]
            _require(len(identities) == len(set(identities)), "Repeated supplemental final axis identity")
            for identity in identities:
                expected.setdefault((case["case_id"], identity), set()).add(axis["axis"])
    actual_rows = {(r["case_id"], r["supplemental_context_id"]): r for r in supplemental}
    _require(len(actual_rows) == len(supplemental) and actual_rows.keys() == expected.keys(),
             "Supplemental final citation partition incomplete")
    for key, row in actual_rows.items():
        _require(set(row["final_axes"]) == expected[key]
                 and all(i["proof_verified"] is False and i["eligibility"] == "none"
                         and "manifest_evidence_id" not in i for i in row["items"]),
                 "Supplemental final citation links or proof capability differ")
    return ordered + [actual_rows[k] for k in sorted(actual_rows)], inventory


def _stable_result(*, config_pin, config, runtime, document, check, rows, inventory,
                   inputs, mode, case_id, canary_pin=None, canary_observed_at=None):
    """Project stable result fields without inventing an observation clock."""
    original_rows = [row for row in rows if "evidence_id" in row]
    supplemental_rows = [row for row in rows if "supplemental_context_id" in row]
    selected = rows if mode == "batch" else [row for row in rows if row["case_id"] == case_id]
    items = [item for row in selected for item in row["items"]]
    return {"schema": RESULT, "status": "TYPED_FINAL_CITATIONS_VERIFIED_NOT_ADMITTED",
            "mode": mode, "selected_case": case_id, "config": deepcopy(config_pin),
            "runtime": deepcopy(runtime), "manifest": deepcopy(config["manifest"]),
            "final_seal": deepcopy(config["final_seal"]),
            "original_saved_at": document["saved_at"], "seal_check": deepcopy(check),
            "audit": deepcopy(config["audit"]), "canary": deepcopy(canary_pin),
            "prior_canary_observed_at_utc": canary_observed_at,
            "denominator": {"cases": 10, "axes": 60, "source_slots": len(original_rows),
                            "source_axis_links": sum(len(row["final_axes"]) for row in original_rows)},
            "supplemental_denominator": {"context_slots": len(supplemental_rows),
                "context_axis_links": sum(len(row["final_axes"]) for row in supplemental_rows),
                "proof_credit": 0},
            "rows": deepcopy(selected), "canonical_evidence_inventory": deepcopy(inventory),
            "exercised_evidence_paths": sorted({item.get("kind", "inspection_context") for item in inventory}),
            "selected_evidence_paths": sorted({item.get("kind", "inspection_context") for item in items}),
            "counts": {"selected_source_slots": len(selected),
                       "proof_items": sum(item["proof_verified"] for item in items),
                       "literal_quotes": sum(item["literal_quote_verified"] for item in items),
                       "inspection_items": sum(item["representation"] == "inspection_context" for item in items),
                       "inspection_proof_credit": 0, "inspection_quote_credit": 0,
                       "inspection_capability_credit": 0},
            "inputs": deepcopy(inputs),
            "sealed_input_union": deepcopy(document["inputs"]),
            "original_input_unions": deepcopy(document["original_inputs"]),
            "source_wide_quote_allocation": "separate_retained_campaign_ledger_required",
            "canonical_pairs_verified": 0, "canonical_persistence": "not_attempted",
            "native_admission": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0,
            "finalizer_integration": "not_implemented"}


def _check_canary(reader, canary_pin, expected):
    """Bind a retained canary to fresh projection, not to an execution claim."""
    canary = binding.closed(reader.json(canary_pin), set(expected) | {"observed_at_utc"},
                            "Batch canary result")
    clock = canary["observed_at_utc"]
    _require(type(clock) is str and bool(clock.strip()), "Batch canary observation clock missing")
    stable = {key: value for key, value in canary.items() if key != "observed_at_utc"}
    # Canonical JSON distinguishes false from numeric zero and rejects nonfinite
    # values. The historical clock is retained verbatim, never restamped.
    _require(binding.digest(stable) == binding.digest(expected),
             "Batch canary stable projection differs from current complete replay")
    return clock


def replay_final_citations_v4(root, *, config_pin, mode, case_id=None, canary_pin=None):
    """One complete final seal replay, followed by typed correspondence.

    Config SHA is supplied by the caller. A batch requires a separately pinned
    successful canary from this exact config/runtime; no implicit self-issued
    authorization or source-wide quotation allowance is created here.
    """
    reader = binding.Reader(root)
    config = binding.closed(reader.json(config_pin), {
        "schema", "review_profile", "manifest", "final_seal", "audit", "consumer_sha256"},
        "final v4 citation config")
    _require(config["schema"] == CONFIG and config["review_profile"] in {binding.local.adapter.PROFILE, binding.local.adapter.UNION_PROFILE},
             "Wrong final citation profile/config")
    manifest, audit = reader.json(config["manifest"]), reader.json(config["audit"])
    runtime = _runtime(manifest)
    _require(config["consumer_sha256"] == runtime[HELPER], "External consumer pin differs")
    _require(mode in {"canary", "batch"}, "Unsupported final citation mode")
    case_ids = {case["case_id"] for case in manifest["cases"]}
    _require((mode == "canary" and case_id in case_ids and canary_pin is None)
             or (mode == "batch" and case_id is None and canary_pin is not None),
             "Explicit canary case or bound batch canary required")
    document, matrix, receipt = stage._outputs(reader.root, config["final_seal"])
    _require(document["manifest"] == config["manifest"] and document["audit"] == config["audit"]
             and document["review_profile"] == config["review_profile"], "Final seal/config differs")
    check = stage.check_final_v4(reader.root, seal_pin=config["final_seal"])
    _require(check["status"] == "FINAL_V4_DRAFT_SEAL_CHECKED_NOT_ADMITTED"
             and check["cases"] == 10 and check["authored_axes"] == 60
             and check["native_admission"] is False and check["scientific_approval"] is False
             and check["calibration_credit"] == check["production_credit"] == 0
             and check["canonical_persistence"] == "not_attempted", "Unexpected final check result")
    observed = stage._outputs(reader.root, config["final_seal"])
    _require(observed == (document, matrix, receipt), "Final containers changed during replay")
    rows, inventory = _project(reader, document, manifest, audit)
    # Capture all genuine projection inputs before reading the separate prior
    # canary. A returned canary cannot include its own future container pin.
    inputs = [{"path": path, "sha256": sha} for path, sha in sorted(reader.pins.items())]
    common = {"config_pin": config_pin, "config": config, "runtime": runtime,
              "document": document, "check": check, "rows": rows, "inventory": inventory,
              "inputs": inputs}
    canary_observed_at = None
    if mode == "batch":
        _require(canary_pin["path"] not in reader.pins, "Prior canary cannot replace a projection input")
        prior = reader.json(canary_pin)
        _require(type(prior) is dict and prior.get("selected_case") in case_ids,
                 "Batch canary selected case differs")
        expected = _stable_result(**common, mode="canary", case_id=prior["selected_case"])
        canary_observed_at = _check_canary(reader, canary_pin, expected)
    # Reuse the whole final and both original input-union/identity recheck.
    # Do not add another semantic or component replay merely for readback.
    stage._recheck(reader.root, document)
    reader.recheck()
    _require(_runtime(manifest) == runtime, "Citation runtime changed during projection")
    _require(stage._outputs(reader.root, config["final_seal"]) == observed,
             "Final containers changed during projection")
    result = _stable_result(**common, mode=mode, case_id=case_id, canary_pin=canary_pin,
                            canary_observed_at=canary_observed_at)
    result["observed_at_utc"] = datetime.now(timezone.utc).isoformat()
    return result
