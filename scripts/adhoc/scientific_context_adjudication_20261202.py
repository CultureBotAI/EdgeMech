#!/usr/bin/env python3
"""Fixed v4 adjudication binding and complete-ten draft seals; 2026-12-01.

Issues220/228/267. Inputs are separately expected raw pins for a predeclared
stage, original package/seals/comparison, and later authored cases. Reuses the
initial pure replay/assembly/projection functions. Outputs are pending drafts
or private final-stage validation records, never canonical SAVE, semantic
approval, reviewer independence attestation, dispatch or calibration credit.
"""
from __future__ import annotations

import subprocess
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import calibration_round_20261116 as rounds
import compare_scientific_context_20261202 as comparison
import scientific_review_context_binding_20261202 as binding
import seal_scientific_context_initial_20261202 as initial

HELPER = "scripts/adhoc/scientific_context_adjudication_20261202.py"
SCHEMA = "edgemech-supplemental-context-adjudication-execution/v1-candidate"
CONTEXT = "edgemech-supplemental-context-adjudication-context/v1-candidate"
CASE_SCHEMA = "edgemech-supplemental-context-adjudication-case-binding/v1-candidate"
CONFIG = "edgemech-supplemental-context-final-seal-config/v1-candidate"
SEAL = "edgemech-supplemental-context-final-seal/v1-candidate"
RECEIPT = "edgemech-supplemental-context-final-receipt/v1-candidate"
SCOPE = "complete_final_v4_drafts_not_semantic_approval_or_persistence"
SELECTOR_FIELDS = {"schema", "review_profile", "initial_selector", "adjudicator",
                   "runtime", "runtime_sha256"}
CONTEXT_FIELDS = {"schema", "manifest", "initial_selector", "adjudication_selector",
                  "initial_seals", "comparison"}
CASE_FIELDS = binding.BINDING_FIELDS | {"stage_context"}
RESULT_FIELDS = {"review_profile", "selector", "manifest", "stage_context", "config",
                 "audit", "reviewer", "matrix", "validations", "inputs", "original_inputs",
                 "runtime", "scope", "native_admission", "scientific_approval",
                 "calibration_credit", "production_credit", "canonical_persistence"}
DERIVED = {"source", "targets", "assessments", "evidence", "kind", "repository", "skill"}


def runtime_manifest(*, review_profile=binding.local.adapter.PROFILE):
    return {"binding": binding.runtime_manifest(review_profile=review_profile),
            "adjudication_sha256": rounds.digest(
                binding.local.adapter.prior.composition._implementation_bytes(Path(__file__)))}


def _selector(reader, selector_pin, manifest_pin):
    stage = binding.closed(reader.json(selector_pin), SELECTOR_FIELDS, "adjudication selector")
    rounds.require(stage["schema"] == SCHEMA
                   and stage["review_profile"] in {binding.local.adapter.PROFILE, binding.local.adapter.UNION_PROFILE,
                                                    binding.local.adapter.NONPAPER_PROFILE},
                   "Unknown fixed adjudication profile")
    execution, manifest, files = binding._selector(reader, stage["initial_selector"], manifest_pin, review_profile=stage["review_profile"])
    for item in (selector_pin, {"path": HELPER,
                                "sha256": runtime_manifest(review_profile=stage["review_profile"])["adjudication_sha256"]}):
        binding.pin(item)
        rounds.require(item["path"] in files and files[item["path"]]["sha256"] == item["sha256"],
                       "Adjudication selector/consumer is not frozen")
        reader.raw(item)
    rounds.require(stage["runtime"] == runtime_manifest(review_profile=stage["review_profile"])
                   and stage["runtime_sha256"] == binding.digest(stage["runtime"]),
                   "Adjudication runtime differs")
    declaration = binding.closed(stage["adjudicator"], {"workdir", "namespace"},
                                 "adjudicator declaration")
    namespace = Path(binding.relative(declaration["namespace"]))
    target = Path(rounds.text(declaration["workdir"], "adjudicator root"))
    rounds.require(target.is_absolute() and ".." not in target.parts
                   and str(target.resolve()) == declaration["workdir"]
                   and target == reader.root and namespace.parts[0] == ".temp"
                   and len(namespace.parts) > 1, "Wrong adjudication root/namespace")
    for value in execution["reviewers"].values():
        for left, right in ((target, Path(value["workdir"])),
                            (namespace, Path(value["namespace"]))):
            rounds.require(not left.is_relative_to(right) and not right.is_relative_to(left),
                           "Adjudication overlaps an initial reviewer")
    return stage, execution, manifest, files


def _context(reader, stage, selector_pin, manifest_pin, context_pin, *, replay):
    context = binding.closed(reader.json(context_pin), CONTEXT_FIELDS, "adjudication context")
    rounds.require(context["schema"] == CONTEXT and context["manifest"] == manifest_pin
                   and context["initial_selector"] == stage["initial_selector"]
                   and context["adjudication_selector"] == selector_pin,
                   "Adjudication context selects another stage/package")
    refs = binding.closed(context["initial_seals"], {"reviewer-a", "reviewer-b"},
                          "original seal references")
    execution = reader.json(stage["initial_selector"])
    originals = []
    for slot in ("reviewer-a", "reviewer-b"):
        ref = binding.closed(refs[slot], {"root", "seal"}, "original seal reference")
        rounds.require(ref["root"] == execution["reviewers"][slot]["workdir"],
                       "Original seal root differs from execution declaration")
        source = binding.Reader(Path(ref["root"]))
        document, matrix, receipt_pin = initial._v4_outputs(source.root, ref["seal"])
        source.json(ref["seal"])
        source.json(document["matrix"])
        source.json(receipt_pin)
        rounds.require(document["selector"] == stage["initial_selector"]
                       and document["manifest"] == manifest_pin
                       and document["reviewer_slot"] == slot
                       and source.json(manifest_pin) == reader.json(manifest_pin),
                       "Original seal selects another execution/package")
        for item in document["inputs"]:
            source.raw(item)
        originals.append((source, document, matrix))
    retained_comparison = reader.json(context["comparison"])
    rounds.require(retained_comparison.get("schema") == comparison.SCHEMA
                   and retained_comparison.get("manifest") == manifest_pin
                   and retained_comparison.get("selector") == stage["initial_selector"],
                   "Original comparison selects another execution/package")
    if replay:
        # The maintained comparator checks each complete original seal once.
        # Final case loops below reuse this context without another parent replay.
        actual = comparison.compare_v4(reader.root, manifest_pin=manifest_pin, reviewers=refs)
        rounds.require(binding.digest(actual) == binding.digest(retained_comparison),
                       "Retained original comparison differs from actual replay")
    return context, originals


def _parents_recheck(originals):
    for reader, document, _ in originals:
        initial._v4_recheck(reader.root, document)
        reader.recheck()


def _identity(identity, stage, originals):
    binding.closed(identity, {"slot", "id", "model", "session_id", "namespace",
                              "historical_exposure"}, "adjudicator identity")
    for value in identity.values():
        rounds.text(value, "actual adjudicator identity")
    rounds.require(identity["slot"] == "adjudicator"
                   and identity["namespace"] == stage["adjudicator"]["namespace"]
                   and identity["model"] not in {"unknown", "configured_default"},
                   "Wrong adjudicator slot/namespace/model")
    for _, original, _ in originals:
        rounds.require(identity["id"] != original["reviewer"]["id"]
                       and identity["session_id"] != original["reviewer"]["session_id"],
                       "Adjudicator reuses an original identity/session")


def _case(reader, stage, execution, manifest, selector_pin, manifest_pin,
          context_pin, case_binding_pin, originals):
    late = binding.closed(reader.json(case_binding_pin), CASE_FIELDS, "adjudication case binding")
    rounds.require(late["schema"] == CASE_SCHEMA and late["selector"] == selector_pin
                   and late["manifest"] == manifest_pin and late["stage_context"] == context_pin,
                   "Late adjudication binding selects another stage/context")
    selected = [c for c in execution["cases"] if c["case_id"] == late["case_id"]]
    rounds.require(len(selected) == 1 and late["packet"] == selected[0]["packet"],
                   "Adjudication case/packet differs from original cohort")
    case = selected[0]
    _identity(late["reviewer"], stage, originals)
    rounds.require(context_pin["path"] not in case["primary_inputs"]
                   and context_pin["path"] not in late["authored_inputs"],
                   "Stage trust context cannot become a scientific source")
    checked = binding._replay_case(
        reader, execution["runtime"], selector_pin, manifest_pin,
        case_binding_pin, late, case, manifest, review_profile=stage["review_profile"])
    return {**checked, "status": "ADJUDICATION_BINDING_REPLAYED_NOT_ADMITTED",
            "stage_context": deepcopy(context_pin)}


def validate_adjudication_v4(root, *, selector_pin, manifest_pin, context_pin, case_binding_pin):
    reader = binding.Reader(root)
    stage, execution, manifest, _ = _selector(reader, selector_pin, manifest_pin)
    _, originals = _context(reader, stage, selector_pin, manifest_pin, context_pin, replay=True)
    result = _case(reader, stage, execution, manifest, selector_pin, manifest_pin,
                   context_pin, case_binding_pin, originals)
    _parents_recheck(originals)
    reader.recheck()
    _selector(reader, selector_pin, manifest_pin)
    _authorize_case(reader, execution, reader.json(case_binding_pin))
    return result


def _authorize_case(reader, execution, late):
    review, anchors, registration = (reader.json(late[key])
                                     for key in ("review", "anchors", "registration"))
    binding.local._authorize(
        "validate", reader.root, review, anchors, registration,
        late["registration_sha256"], late["anchors_sha256"],
        binding.digest(execution["runtime"]["local_actions"]),
        review_profile=execution["review_profile"])


def assemble_pending(root, *, selector_pin, manifest_pin, context_pin, spec_pin, output):
    import author_science_context_review_20261202 as author

    reader = binding.Reader(root)
    stage, execution, manifest, files = _selector(reader, selector_pin, manifest_pin)
    _, originals = _context(reader, stage, selector_pin, manifest_pin, context_pin, replay=False)
    spec = binding.closed(reader.json(spec_pin), author.V4_SPEC_FIELDS | {"stage_context"},
                           "adjudication authored spec")
    rounds.require(spec["stage_context"] == context_pin and spec["reviewer_slot"] == "adjudicator",
                   "Authored adjudication stage differs")
    identity = binding.closed(spec["reviewer_identity"],
                              {"id", "model", "session_id", "historical_exposure"},
                              "declared adjudicator")
    _identity({**identity, "slot": "adjudicator",
               "namespace": stage["adjudicator"]["namespace"]}, stage, originals)
    result = author._assemble_v4(
        reader, selector_pin=selector_pin, manifest_pin=manifest_pin, spec_pin=spec_pin,
        output=output, selector=execution, manifest=manifest, files=files, authored=spec,
        declaration=stage["adjudicator"], stage_context_pin=context_pin, review_profile=stage["review_profile"])
    # Authoring did not replay original or final reviews and issues no trust.
    for source, _, _ in originals:
        source.recheck()
    reader.recheck()
    _selector(reader, selector_pin, manifest_pin)
    return result


def _original_pins(originals):
    return [{"root": str(source.root), "inputs": [
        {"path": path, "sha256": sha} for path, sha in sorted(source.pins.items())]}
        for source, _, _ in originals]


def _recheck(root, result):
    reader = binding.Reader(root)
    for item in result["inputs"]:
        reader.raw(item)
    stage, execution, _, _ = _selector(reader, result["selector"], result["manifest"])
    _, originals = _context(reader, stage, result["selector"], result["manifest"],
                             result["stage_context"], replay=False)
    rounds.require(_original_pins(originals) == result["original_inputs"]
                   and result["runtime"] == runtime_manifest(review_profile=stage["review_profile"]), "Final seal input/runtime changed")
    _parents_recheck(originals)
    for item in result["validations"]:
        late = reader.json(item["case_binding"])
        _authorize_case(reader, execution, late)
    reader.recheck()


def validate_final_v4(root, *, selector_pin, manifest_pin, context_pin, config_pin):
    reader = binding.Reader(root)
    stage, execution, manifest, _ = _selector(reader, selector_pin, manifest_pin)
    _, originals = _context(reader, stage, selector_pin, manifest_pin, context_pin, replay=True)
    for item in manifest["files"]:
        reader.raw({key: item[key] for key in ("path", "sha256")})
    config = binding.closed(reader.json(config_pin), {
        "schema", "review_profile", "selector", "manifest", "stage_context", "audit", "cases",
    }, "final-ten config")
    rounds.require(config["schema"] == CONFIG and config["review_profile"] == stage["review_profile"]
                   and config["selector"] == selector_pin and config["manifest"] == manifest_pin
                   and config["stage_context"] == context_pin, "Final config selects another stage")
    audit = reader.json(config["audit"])
    rounds.require(type(audit) is dict and type(audit.get("final_cases")) is list,
                   "Externally pinned final audit cases required")
    cases = {case["case_id"]: case for case in manifest["cases"]}
    entries = config["cases"]
    rounds.require(type(entries) is list and len(entries) == len(cases) == 10,
                   "Exactly ten final cases required")
    for entry in entries:
        binding.closed(entry, {"case_id", "case_binding", "authored_spec"}, "final case")
        binding.pin(entry["case_binding"])
        binding.pin(entry["authored_spec"])
    rounds.require({e["case_id"] for e in entries} == cases.keys(), "Final cohort differs")
    for key in ("case_binding", "authored_spec"):
        rounds.require(len({e[key]["path"] for e in entries}) == 10, "Repeated final " + key)
    matrix = {"round_id": manifest["round_id"], "package_sha256": manifest_pin["sha256"],
              "reviewer": None, "cases": []}
    validations, seen_review, seen_proof, seen_id = [], set(), set(), set()
    identity = None
    import author_science_context_review_20261202 as author

    for entry in sorted(entries, key=lambda e: e["case_id"]):
        late = binding.closed(reader.json(entry["case_binding"]), CASE_FIELDS, "final case binding")
        rounds.require(late["case_id"] == entry["case_id"], "Final entry/binding case differs")
        _identity(late["reviewer"], stage, originals)
        if identity is None:
            identity = deepcopy(late["reviewer"])
            matrix["reviewer"] = {key: identity[key] for key in (*initial.IDENTITY_KEYS,
                                                                "historical_exposure")}
        rounds.require(late["reviewer"] == identity, "Final reviewer/session differs across cases")
        spec_pin = entry["authored_spec"]
        namespace = Path(stage["adjudicator"]["namespace"])
        rounds.require(Path(spec_pin["path"]).is_relative_to(namespace)
                       and Path(spec_pin["path"]) != namespace
                       and late["authored_inputs"].get(spec_pin["path"]) == spec_pin["sha256"],
                       "Final spec is not in the bound adjudicator inputs")
        spec = binding.closed(reader.json(spec_pin), author.V4_SPEC_FIELDS | {"stage_context"},
                               "final authored spec")
        rounds.require(spec["case_id"] == entry["case_id"] and spec["reviewer_slot"] == "adjudicator"
                       and spec["stage_context"] == context_pin
                       and spec["review_profile"] == stage["review_profile"]
                       and spec["reviewer_identity"] == matrix["reviewer"],
                       "Final spec identity/stage differs")
        review = reader.json(late["review"])
        rounds.require(type(spec["review"]) is dict and not DERIVED & spec["review"].keys()
                       and spec["assessment_representation"] == "canonical"
                       and binding.digest(spec["assessments"]) == binding.digest(review["assessments"])
                       and binding.digest(spec["review"]) == binding.digest({
                           key: value for key, value in review.items() if key not in DERIVED}),
                       "Final authored assessments or metadata differ")
        rounds.require(late["review"]["path"] not in seen_review
                       and late["proofs"]["path"] not in seen_proof
                       and review["review_id"] not in seen_id, "Repeated final review/proof identity")
        seen_review.add(late["review"]["path"])
        seen_proof.add(late["proofs"]["path"])
        seen_id.add(review["review_id"])
        checked = _case(reader, stage, execution, manifest, selector_pin, manifest_pin,
                         context_pin, entry["case_binding"], originals)
        matrix["cases"].append(initial._v4_project(review, checked["evidence_mapping"],
                                                   cases[entry["case_id"]]))
        validations.append({"case_id": entry["case_id"], "case_binding": entry["case_binding"],
                            "authored_spec": spec_pin, "review": late["review"],
                            "proofs": late["proofs"], "review_id": review["review_id"], "result": checked})
    initial.validate_typed_matrix(reader.root, manifest_pin["path"], matrix, validations)
    rounds.require(binding.digest(matrix["cases"]) == binding.digest(audit["final_cases"]),
                   "Final projection differs from pinned audit; no semantic approval inferred")
    result = {"review_profile": stage["review_profile"], "selector": deepcopy(selector_pin),
              "manifest": deepcopy(manifest_pin), "stage_context": deepcopy(context_pin),
              "config": deepcopy(config_pin), "audit": deepcopy(config["audit"]),
              "reviewer": identity, "matrix": matrix, "validations": validations,
              "inputs": [{"path": path, "sha256": sha} for path, sha in sorted(reader.pins.items())],
              "original_inputs": _original_pins(originals), "runtime": runtime_manifest(review_profile=stage["review_profile"]),
              "scope": SCOPE, "native_admission": False, "scientific_approval": False,
              "calibration_credit": 0, "production_credit": 0, "canonical_persistence": "not_attempted"}
    _recheck(reader.root, result)
    return result


def _outputs(root, seal_pin):
    reader = binding.Reader(root)
    document = binding.closed(reader.json(seal_pin), RESULT_FIELDS | {"schema", "saved_at"},
                               "final v4 seal")
    rounds.require(document["schema"] == SEAL and document["scope"] == SCOPE,
                   "Wrong final v4 seal")
    matrix = reader.json(document["matrix"])
    path = str(Path(seal_pin["path"]).parent / "matrix.final-v4-receipt.json")
    receipt_pin = {"path": path, "sha256": rounds.digest(rounds.input_bytes(reader.root, path))}
    rounds.require(reader.json(receipt_pin) == {
        "schema": RECEIPT, "seal": seal_pin, "matrix": document["matrix"],
        "saved_at": document["saved_at"], "scope": SCOPE}, "Final completion receipt differs")
    reader.recheck()
    return document, matrix, receipt_pin


def seal_final_v4(root, *, selector_pin, manifest_pin, context_pin, config_pin, output):
    binding.relative(output)
    rounds.require(Path(output).parts[0] == ".temp" and len(Path(output).parts) > 1,
                   "Final seal requires a private output")
    destination = rounds.safe(root, output, exists=False)
    rounds.require(not destination.exists(), "Final seal output exists")
    ignored = subprocess.run(["git", "check-ignore", "-q", "--no-index", "--", output],
                             cwd=root, capture_output=True, check=False)
    rounds.require(ignored.returncode == 0, "Final seal output is not Git-ignored")
    result = validate_final_v4(root, selector_pin=selector_pin, manifest_pin=manifest_pin,
                               context_pin=context_pin, config_pin=config_pin)
    destination.mkdir(parents=True, mode=0o700)
    matrix_path = output + "/matrix.json"
    matrix_pin = {"path": matrix_path, "sha256": rounds.write(root, matrix_path, result["matrix"])}
    document = {**result, "matrix": matrix_pin, "schema": SEAL,
                "saved_at": datetime.now(timezone.utc).isoformat()}
    path = output + "/final-v4-seal.json"
    seal_pin = {"path": path, "sha256": rounds.write(root, path, document)}
    _recheck(root, result)
    rounds.write(root, output + "/matrix.final-v4-receipt.json", {
        "schema": RECEIPT, "seal": seal_pin, "matrix": matrix_pin,
        "saved_at": document["saved_at"], "scope": SCOPE})
    observed, matrix, receipt = _outputs(root, seal_pin)
    rounds.require(observed == document and matrix == result["matrix"], "Final seal readback differs")
    _recheck(root, result)
    return {"status": "FINAL_V4_DRAFTS_SEALED_NOT_ADMITTED", "seal": seal_pin, "receipt": receipt,
            "cases": 10, "authored_axes": 60, "native_admission": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0, "canonical_persistence": "not_attempted"}


def check_final_v4(root, *, seal_pin):
    document, matrix, receipt = _outputs(root, seal_pin)
    current = validate_final_v4(root, selector_pin=document["selector"], manifest_pin=document["manifest"],
                                 context_pin=document["stage_context"], config_pin=document["config"])
    rounds.require(current["matrix"] == matrix and all(current[key] == document[key]
                   for key in RESULT_FIELDS - {"matrix"}), "Final sealed values/sources changed")
    observed, observed_matrix, observed_receipt = _outputs(root, seal_pin)
    rounds.require(observed == document and observed_matrix == matrix and observed_receipt == receipt,
                   "Final seal changed during check")
    return {"status": "FINAL_V4_DRAFT_SEAL_CHECKED_NOT_ADMITTED", "seal": deepcopy(seal_pin),
            "receipt": receipt, "cases": 10, "authored_axes": 60,
            "native_admission": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0, "canonical_persistence": "not_attempted"}
