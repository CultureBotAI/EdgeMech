"""Real UNION supplemental-context full-ten dispatch and pending author controls.
Synthetic source/policy fixtures only; no actual judgments, quotes, authority or SAVE.
"""
from __future__ import annotations

import json
import shutil
from copy import deepcopy
from pathlib import Path

import pytest
import test_calibration_round_v4 as comparison_cases
import test_occurrence_role_union_profile_candidate as union_case
import test_round03_initial_seal_v4 as seal_cases
import test_scientific_adjudication_v4 as adjudication
import test_supplemental_context_full_chain as standard

from edgemech import occurrence_review_v3 as v3
from edgemech import occurrence_review_v4 as v4

case, mixed, categorical = standard.case, standard.mixed, standard.categorical
binding_module, base_package = standard.binding_module, standard.base_package
seal_module, comparison_module = standard.seal_module, standard.comparison_module
author_module, adjudication_module = standard.author_module, standard.adjudication_module
citation_module = standard.citation_module
put = standard.base.put
NS, STAGE, CONTEXT, CONFIG = adjudication.NS, adjudication.STAGE, adjudication.CONTEXT, adjudication.CONFIG
authored_evidence, write_final = adjudication.authored_evidence, adjudication.write_final

@pytest.fixture
def inspected(categorical):
    return union_case.inspected.__wrapped__(categorical)

@pytest.fixture
def ten_cases(base_package, seal_module, citation_module, comparison_module, author_module):
    data = standard.ten_cases.__wrapped__(
        base_package, seal_module, citation_module, comparison_module, author_module)
    root, binding = data["root"], seal_module.binding
    original_ids = deepcopy(data["original_ids"])
    runtime = binding.runtime_manifest(review_profile=v4.UNION_PROFILE)
    native_runtime = v3.runtime_manifest(review_profile=v3.UNION_PROFILE)
    adapter_runtime = v4.runtime_manifest(review_profile=v4.UNION_PROFILE)
    union_runtime = union_case.union.runtime_manifest()
    policy = union_case.pin(root, "union/qualification-policy.json")
    extra = {
        "runtime": native_runtime, "runtime_sha256": binding.digest(native_runtime),
        "adapter_runtime": adapter_runtime, "adapter_runtime_sha256": binding.digest(adapter_runtime),
        "role_union_qualification_policy": policy,
        "role_union_composition_runtime": union_runtime,
        "role_union_composition_runtime_sha256": binding.digest(union_runtime),
    }
    data["selector"].update(schema=binding.UNION_SCHEMA, review_profile=v4.UNION_PROFILE,
                            runtime=runtime, runtime_sha256=binding.digest(runtime))
    for selected, item in zip(data["selector"]["cases"], data["case_data"], strict=True):
        selected["static_anchors"].update(deepcopy(extra))
        selected["primary_inputs"][policy["path"]] = policy["sha256"]
        item["review"]["skill"] = item["sidecar"]["profile"] = v4.UNION_PROFILE
        item["anchors"].update(deepcopy(extra), profile=v4.UNION_ANCHOR_PROFILE)
        for proof in item["sidecar"]["proofs"]:
            if proof["kind"] == v3.UNION_ROLE_STRUCTURED:
                item["anchors"]["evidence"][proof["evidence_id"]] = {
                    k: deepcopy(proof[k]) for k in (
                        "kind", "input", "bridge", "binding", "role_policy", "use", "qualification")}
        proof_pin = put(root, item["late"]["proofs"]["path"], item["sidecar"])
        item["late"]["proofs"] = item["anchors"]["proofs"] = proof_pin
        item["late"]["authored_inputs"][proof_pin["path"]] = proof_pin["sha256"]
        item["late"]["schema"] = binding.UNION_CASE_SCHEMA
        item["registration"].update(profile=binding.local.UNION_REGISTRATION_PROFILE,
            review_profile=v4.UNION_PROFILE, runtime_sha256=binding.digest(runtime["local_actions"]))
        item["spec"]["review_profile"] = v4.UNION_PROFILE
    data["selector_pin"] = put(root, standard.base.SELECTOR, data["selector"])
    path = ".temp/package/union-supplemental-seal-manifest.json"
    seal_module.rounds.freeze(root, ".temp/package/seal-freeze-config.json", path)
    data["manifest"] = json.loads((root / path).read_bytes())
    data["manifest_pin"] = union_case.pin(root, path)
    assert {c["case_id"]: c["evidence_ids"] for c in data["manifest"]["cases"]} == original_ids
    data["config"].update(review_profile=v4.UNION_PROFILE, selector=data["selector_pin"],
                          manifest=data["manifest_pin"])
    for index in range(10):
        seal_cases.write_case(data, index)
    return data

@pytest.fixture
def final_cases(ten_cases, comparison_module, adjudication_module, author_module,
                monkeypatch, request):
    left, module = ten_cases, adjudication_module
    root = left["root"]
    final_root = root.parent / "adjudication-input"
    freeze = json.loads((root / ".temp/package/seal-freeze-config.json").read_bytes())
    for path, source in ((module.HELPER, Path(module.__file__)),
                         (author_module.AUTHOR_HELPER, Path(author_module.__file__))):
        put(root, path, source.read_bytes())
        if not any(row["path"] == path for row in freeze["files"]):
            freeze["files"].append({"path": path, "role": "proof_adapter"})
    # Declare the final stage BEFORE the original A/B freeze and authored seals.
    stage = {"schema": module.SCHEMA, "review_profile": v4.UNION_PROFILE,
             "initial_selector": left["selector_pin"],
             "adjudicator": {"workdir": str(final_root), "namespace": NS},
             "runtime": module.runtime_manifest(review_profile=v4.UNION_PROFILE),
             "runtime_sha256": module.binding.digest(module.runtime_manifest(review_profile=v4.UNION_PROFILE))}
    stage_pin = put(root, STAGE, stage)
    freeze["files"].append({"path": STAGE, "role": "proof_adapter"})
    for proof in left["case_data"][0]["sidecar"]["proofs"]:
        if proof["kind"] == "authority":
            next(row for row in freeze["files"] if row["path"] == proof["input"]["path"])["version"] = proof["version"]
    put(root, ".temp/package/seal-freeze-config.json", freeze)
    parents = comparison_cases.two_originals.__wrapped__(
        left, comparison_module, monkeypatch, request)
    shutil.copytree(root, final_root)
    comparison = comparison_module.compare_v4(final_root, manifest_pin=parents["manifest_pin"],
                                               reviewers=parents["reviewers"])
    comparison_pin = put(final_root, NS + "/original-comparison.json", comparison)
    context = {"schema": module.CONTEXT, "manifest": parents["manifest_pin"],
               "initial_selector": left["selector_pin"], "adjudication_selector": stage_pin,
               "initial_seals": deepcopy(parents["reviewers"]), "comparison": comparison_pin}
    context_pin = put(final_root, CONTEXT, context)
    data = {"root": final_root, "module": module, "author": author_module,
            "parents": parents, "stage": stage, "selector_pin": stage_pin,
            "initial_selector": left["selector"], "manifest_pin": parents["manifest_pin"],
            "context": context, "context_pin": context_pin, "cases": [], "config": {
                "schema": module.CONFIG, "review_profile": v4.UNION_PROFILE,
                "selector": stage_pin, "manifest": parents["manifest_pin"],
                "stage_context": context_pin, "audit": None, "cases": [None] * 10}}
    left_doc, _, _ = parents["sealer"]._v4_outputs(root, parents["reviewers"]["reviewer-a"]["seal"])
    mappings = {v["case_id"]: v["result"]["evidence_mapping"] for v in left_doc["validations"]}
    final_projection = []
    for index, old in enumerate(left["case_data"]):
        item = comparison_cases.relocated(old, seal_cases.NAMESPACE, NS)
        item["catalog"] = json.loads((root / old["sidecar"]["inspection_catalog"]["path"]).read_bytes())
        cid = item["late"]["case_id"]
        item["late"]["reviewer"].update(slot="adjudicator", id="Synthetic adjudicator",
                                           session_id="synthetic-final-session", namespace=NS)
        item["review"]["review_id"] = "20000101T000000Z-final-" + cid
        item["review"]["reviewer"]["identity"] = "Synthetic adjudicator"
        spec = item["spec"]
        spec.update(reviewer_slot="adjudicator", stage_context=context_pin,
                    reviewer_identity={k: item["late"]["reviewer"][k]
                                       for k in (*module.initial.IDENTITY_KEYS, "historical_exposure")},
                    review={k: deepcopy(v) for k, v in item["review"].items() if k not in module.DERIVED})
        case = next(c for c in left["manifest"]["cases"] if c["case_id"] == cid)
        spec["proofs"], spec["structured_proofs"] = authored_evidence(item, left["manifest"], case)
        spec["inspection_entries"] = deepcopy(item["catalog"]["entries"])
        data["cases"].append(item)
        final_projection.append(module.initial._v4_project(item["review"], mappings[cid], case))
    audit = {"final_cases": sorted(final_projection, key=lambda c: c["case_id"]),
             "limitation": "Synthetic correspondence only, no semantic audit approval"}
    data["config"]["audit"] = put(final_root, NS + "/audit.json", audit)
    for index in range(10):
        write_final(data, index)
    return data

@pytest.fixture
def sealed(final_cases, citation_module):
    data, stage = final_cases, final_cases["module"]
    saved = stage.seal_final_v4(
        data["root"], **{key: data[key] for key in (
            "selector_pin", "manifest_pin", "context_pin", "config_pin")},
        output=adjudication.NS + "/citation-final-seal")
    document, matrix, receipt = stage._outputs(data["root"], saved["seal"])
    config = {"schema": citation_module.CONFIG,
              "review_profile": v4.UNION_PROFILE,
              "manifest": data["manifest_pin"], "final_seal": saved["seal"],
              "audit": data["config"]["audit"],
              "consumer_sha256": stage.rounds.digest(Path(citation_module.__file__).read_bytes())}
    return {**data, "consumer": citation_module, "citation_config": config,
            "citation_pin": put(data["root"], adjudication.NS + "/citations.json", config),
            "document": document, "matrix": matrix, "receipt": receipt}

def test_union_complete_ten_comparison_adjudication_citation_canary_batch(sealed):
    assert sealed["initial_selector"]["review_profile"] == v4.UNION_PROFILE
    assert sealed["initial_selector"]["schema"] == sealed["module"].binding.UNION_SCHEMA
    assert sealed["stage"]["review_profile"] == v4.UNION_PROFILE
    assert sealed["document"]["review_profile"] == v4.UNION_PROFILE
    first = sealed["document"]["validations"][0]["result"]
    assert first["validation"]["profile"] == v4.UNION_PROFILE
    assert first["validation"]["verified_role_definition_replays"] == 2
    assert first["evidence_mapping"][standard.EID]["eligibility"] == "none"
    assert first["evidence_mapping"][standard.EID]["proof_verified"] is False
    assert "manifest_evidence_id" not in first["evidence_mapping"][standard.EID]
    standard.test_actual_imported_complete_ten_then_final_citation_canary_batch(sealed)


@pytest.mark.parametrize("damage", ["missing_union_policy", "wrong_runtime"])
def test_union_exact_selector_policy_runtime_refusals(ten_cases, damage):
    data, binding = ten_cases, ten_cases["module"].binding
    selector = deepcopy(data["selector"])
    if damage == "missing_union_policy":
        del selector["cases"][0]["static_anchors"]["role_union_qualification_policy"]
    else:
        selector["runtime"]["profile"] = "synthetic-wrong-runtime-profile"
        selector["runtime_sha256"] = binding.digest(selector["runtime"])
    selected = put(data["root"], standard.base.SELECTOR, selector)
    manifest = deepcopy(data["manifest"])
    next(r for r in manifest["files"] if r["path"] == standard.base.SELECTOR)["sha256"] = selected["sha256"]
    frozen = put(data["root"], ".temp/package/negative-union-manifest.json", manifest)
    with pytest.raises(ValueError):
        binding._selector(binding.Reader(data["root"]), selected, frozen, review_profile=v4.UNION_PROFILE)


def test_union_pending_author_then_external_single_case(final_cases):
    data, module = final_cases, final_cases["module"]
    before = deepcopy(data["cases"][0]["spec"])
    receipt = module.assemble_pending(
        data["root"], selector_pin=data["selector_pin"], manifest_pin=data["manifest_pin"],
        context_pin=data["context_pin"], spec_pin=data["config"]["cases"][0]["authored_spec"],
        output=NS + "/pending-output")
    assert receipt["status"] == "draft_pending_external_binding"
    assert receipt["reviewer_slot"] == "adjudicator" and receipt["stage_context"] == data["context_pin"]
    assert receipt["whole_native_validation_calls"] == 0
    assert receipt["native_admission"] is receipt["scientific_approval"] is False
    review = json.loads((data["root"] / receipt["review"]["path"]).read_bytes())
    assert review["assessments"] == before["assessments"]
    assert {p.name for p in (data["root"] / NS / "pending-output").iterdir()} == {
        "review.json", "proofs.json", "inspection-catalog.json", "draft-receipt.json"}
    # A separate synthetic caller, not the author, supplies actual expected
    # whole-review/anchors/registration pins for the newly constructed draft.
    item = deepcopy(data["cases"][0])
    late, anchors, registration = item["late"], item["anchors"], item["registration"]
    late.update(review=receipt["review"], proofs=receipt["proofs"],
                authored_inputs=receipt["authored_inputs"])
    anchors.update(proofs=receipt["proofs"], source_inputs=receipt["source_inputs"],
                   review_sha256=module.binding.digest(review))
    anchors["inspection"]["catalog"] = receipt["inspection_catalog"]
    registration.update(review_sha256=module.binding.digest(review),
                         anchors_sha256=module.binding.digest(anchors))
    for key, value in (("review", review), ("anchors", anchors), ("registration", registration)):
        late[key] = put(data["root"], NS + "/pending-caller/" + key + ".json", value)
        late[key + "_sha256"] = module.binding.digest(value)
    late_pin = put(data["root"], NS + "/pending-caller/binding.json", late)
    actual = module.validate_adjudication_v4(
        data["root"], selector_pin=data["selector_pin"], manifest_pin=data["manifest_pin"],
        context_pin=data["context_pin"], case_binding_pin=late_pin)
    assert actual["status"] == "ADJUDICATION_BINDING_REPLAYED_NOT_ADMITTED"
    assert actual["scientific_approval"] is False and actual["canonical_persistence"] == "not_attempted"
    assert json.loads((data["root"] / late["review"]["path"]).read_bytes())["assessments"] == before["assessments"]
    assert receipt["review_profile"] == v4.UNION_PROFILE
    mapping = actual["evidence_mapping"]
    assert mapping[standard.EID]["supplemental_context_id"] == standard.SID
    assert mapping[standard.EID]["proof_verified"] is False
    assert mapping[standard.EID]["eligibility"] == "none"
    assert actual["validation"]["profile"] == v4.UNION_PROFILE
    assert actual["validation"]["verified_role_definition_replays"] == 2

