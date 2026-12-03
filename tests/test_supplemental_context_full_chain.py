"""Real synthetic typed-context author/full-ten/final-citation regressions.
No actual reviewer bodies, judgments, quotation allocations, native SAVE or admission.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import test_calibration_round_v4 as comparisons
import test_m5_final_citations_v4 as citations
import test_round03_initial_seal_v4 as seals
import test_scientific_adjudication_v4 as adjudication
import test_scientific_review_binding_20261201 as base

SOURCE = Path(os.environ.get("EDGEMECH_CONTEXT_SOURCE_ROOT", Path(__file__).resolve().parents[1]))
EID = "new-supplemental-context"
SID = "supplemental-context:synthetic-first-case"
case, mixed, categorical, inspected = base.case, base.mixed, base.categorical, base.inspected


def load(name, monkeypatch):
    path = SOURCE / "scripts/adhoc" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    assert Path(module.__file__) == path
    return module


@pytest.fixture
def binding_module(monkeypatch):
    module = load("scientific_review_context_binding_20261202", monkeypatch)
    monkeypatch.setattr(base, "HELPER", module.HELPER)
    return module


@pytest.fixture
def base_package(binding_module, inspected, monkeypatch):
    data = base.package.__wrapped__(binding_module, inspected, monkeypatch)
    for case_row in data["selector"]["cases"]:
        case_row["supplemental_contexts"] = []
    base.repin_selector(data)
    return data


@pytest.fixture
def seal_module(binding_module, monkeypatch):
    module = load("seal_scientific_context_initial_20261202", monkeypatch)
    monkeypatch.setattr(seals, "HELPER", module.HELPER)
    return module


@pytest.fixture
def comparison_module(seal_module, monkeypatch):
    module = load("compare_scientific_context_20261202", monkeypatch)
    monkeypatch.setattr(comparisons, "HELPER", module.HELPER)
    return module


@pytest.fixture
def author_module(binding_module, monkeypatch):
    return load("author_science_context_review_20261202", monkeypatch)


@pytest.fixture
def adjudication_module(seal_module, comparison_module, author_module, monkeypatch):
    return load("scientific_context_adjudication_20261202", monkeypatch)


@pytest.fixture
def citation_module(adjudication_module, monkeypatch):
    module = load("replay_scientific_context_final_citations_20261202", monkeypatch)
    monkeypatch.setattr(citations, "HELPER", module.HELPER)
    return module


@pytest.fixture
def ten_cases(base_package, seal_module, citation_module, comparison_module, author_module):
    data = citations.ten_cases.__wrapped__(base_package, seal_module, citation_module)
    root = data["root"]
    original_ids = {c["case_id"]: deepcopy(c["evidence_ids"]) for c in data["manifest"]["cases"]}
    original_rows = {r["path"]: deepcopy(r) for r in data["manifest"]["files"]}
    item, selected = data["case_data"][0], data["selector"]["cases"][0]
    entry = base.v4case.context((root, item["review"], item["sidecar"]), eid=EID)
    catalog = json.loads((root / item["sidecar"]["inspection_catalog"]["path"]).read_bytes())
    catalog["entries"].append(entry)
    catalog_pin = base.put(root, item["sidecar"]["inspection_catalog"]["path"], catalog)
    item["sidecar"]["inspection_catalog"] = catalog_pin
    item["anchors"]["inspection"]["catalog"] = catalog_pin
    item["anchors"]["inspection"]["sources"][EID] = {
        "input": deepcopy(entry["input"]), "source_kind": entry["source_kind"],
        "inspection_sha256": seal_module.binding.digest(entry["inspection"])}
    proof_pin = base.put(root, item["late"]["proofs"]["path"], item["sidecar"])
    item["late"]["proofs"] = item["anchors"]["proofs"] = proof_pin
    item["late"]["authored_inputs"].update({p["path"]: p["sha256"] for p in (catalog_pin, proof_pin)})
    item["spec"]["assessments"] = deepcopy(item["review"]["assessments"])
    item["spec"]["inspection_entries"] = deepcopy(catalog["entries"])
    freeze_path = ".temp/package/seal-freeze-config.json"
    freeze = json.loads((root / freeze_path).read_bytes())
    for pin, role in ((entry["input"], "context_source"), (entry["inspection"]["source_review"], "source_review")):
        selected["primary_inputs"][pin["path"]] = pin["sha256"]
        freeze["files"].append({"path": pin["path"], "role": role,
                                "visibility": "coordinator_only", "evidence_ids": []})
    selected["context_classifications"].append({
        "input": deepcopy(entry["input"]), "source_kind": entry["source_kind"],
        "source_review": deepcopy(entry["inspection"]["source_review"])})
    selected["supplemental_contexts"] = [{
        "profile": seal_module.binding.SUPPLEMENTAL_PROFILE, "registration_id": SID,
        "case_id": selected["case_id"], "occurrence_id": selected["occurrence_id"],
        "input": deepcopy(entry["input"]), "source_kind": entry["source_kind"],
        "source_review": deepcopy(entry["inspection"]["source_review"]), "source_version": None,
        "scope": "context", "eligibility": "none", "proof_verified": False}]
    for path, source in (
        (comparison_module.HELPER, Path(comparison_module.__file__)),
        (author_module.prior.AUTHOR_HELPER, Path(author_module.prior.__file__)),
    ):
        base.put(root, path, source.read_bytes())
        if not any(r["path"] == path for r in freeze["files"]):
            freeze["files"].append({"path": path, "role": "proof_adapter"})
    data["selector_pin"] = base.put(root, base.SELECTOR, data["selector"])
    base.put(root, freeze_path, freeze)
    manifest_path = ".temp/package/supplemental-seal-manifest.json"
    seal_module.rounds.freeze(root, freeze_path, manifest_path)
    data["manifest_pin"] = base.v2case.pin(root, manifest_path)
    data["manifest"] = json.loads((root / manifest_path).read_bytes())
    assert {c["case_id"]: c["evidence_ids"] for c in data["manifest"]["cases"]} == original_ids
    after = {r["path"]: r for r in data["manifest"]["files"]}
    for path, row in original_rows.items():
        if path != base.SELECTOR:
            assert after[path] == row
    data["original_ids"] = original_ids
    data["config"].update(selector=data["selector_pin"], manifest=data["manifest_pin"])
    for index in range(10):
        seals.write_case(data, index)
    return data


final_cases = adjudication.final_cases
sealed = citations.sealed


def test_actual_imported_complete_ten_then_final_citation_canary_batch(sealed):
    module = sealed["consumer"]
    first = citations.run(sealed)
    assert first["denominator"]["cases"] == 10 and first["denominator"]["axes"] == 60
    assert first["supplemental_denominator"] == {
        "context_slots": 1, "context_axis_links": 2, "proof_credit": 0}
    rows = [r for r in first["rows"] if "supplemental_context_id" in r]
    assert len(rows) == 1 and rows[0]["supplemental_context_id"] == SID
    assert "evidence_id" not in rows[0]
    actual = rows[0]["items"][0]
    assert actual["canonical_evidence_id"] == EID
    assert actual["proof_verified"] is False and actual["eligibility"] == "none"
    assert actual["literal_quote_verified"] is False and actual["qualified_exact_refuting_cells"] == []
    assert actual["axes"] == ["claim", "literature"]
    projection = sealed["matrix"]["cases"][0]["supplemental_contexts"][EID]
    assert actual["dimensions"] == projection["dimensions"]
    assert actual["finding_ids"] == projection["finding_ids"]
    canary = base.put(sealed["root"], ".temp/adjudicator/canary-context.json", first)
    batch = module.replay_final_citations_v4(sealed["root"], config_pin=sealed["citation_pin"],
                                             mode="batch", canary_pin=canary)
    assert batch["denominator"] == first["denominator"]
    assert batch["supplemental_denominator"] == first["supplemental_denominator"]
    assert batch["canonical_evidence_inventory"] == first["canonical_evidence_inventory"]
    assert batch["scientific_approval"] is False and batch["canonical_persistence"] == "not_attempted"


def test_real_pending_adjudication_author_keeps_supplemental_context(final_cases):
    data = final_cases
    entry = data["config"]["cases"][0]
    receipt = data["module"].assemble_pending(
        data["root"], selector_pin=data["selector_pin"], manifest_pin=data["manifest_pin"],
        context_pin=data["context_pin"], spec_pin=entry["authored_spec"],
        output=".temp/adjudicator/new-pending-context")
    actual = json.loads((data["root"] / receipt["review"]["path"]).read_bytes())
    assert receipt["whole_native_validation_calls"] == 0
    assert actual["assessments"] == data["cases"][0]["spec"]["assessments"]
    assert any(e["evidence_id"] == EID for e in actual["evidence"])


@pytest.mark.parametrize("damage", ["lost_context", "lost_dimension", "wrong_source", "wrong_version",
                                    "proof_promotion", "original_promotion"])
def test_typed_matrix_reconstruction_refuses_correspondence_drift(ten_cases, damage):
    result = seals.validate(ten_cases)
    matrix = deepcopy(result["matrix"])
    context = matrix["cases"][0]["supplemental_contexts"][EID]
    if damage == "lost_context":
        matrix["cases"][0]["supplemental_contexts"] = {}
    elif damage == "lost_dimension":
        context["dimensions"] = {}
    elif damage == "wrong_source":
        context["mapping"]["input"]["sha256"] = "0" * 64
    elif damage == "wrong_version":
        context["mapping"]["source_version"] = "invented"
    elif damage == "proof_promotion":
        context["mapping"]["proof_verified"] = True
    else:
        context["mapping"]["manifest_evidence_id"] = "annotation"
    with pytest.raises(ValueError, match="Typed matrix"):
        ten_cases["module"].validate_typed_matrix(
            ten_cases["root"], ten_cases["manifest_pin"]["path"], matrix, result["validations"])


@pytest.mark.parametrize("promotion", ["report_witness", "original_id", "double_id", "proof"])
def test_pure_typed_projection_rejects_promotion(ten_cases, promotion):
    result = seals.validate(ten_cases)
    item = result["validations"][0]
    review = deepcopy(ten_cases["case_data"][0]["review"])
    mapping = deepcopy(item["result"]["evidence_mapping"])
    module = ten_cases["module"]
    if promotion == "report_witness":
        with pytest.raises(ValueError, match="report witness"):
            module._v4_mapped([EID], mapping, proof_only=True)
        return
    row = mapping[EID]
    if promotion == "original_id":
        row["supplemental_context_id"] = "annotation"
    elif promotion == "double_id":
        row["manifest_evidence_id"] = "annotation"
    else:
        row["representation"], row["proof_verified"] = "proof", True
    with pytest.raises(ValueError):
        module._v4_project(review, mapping, ten_cases["manifest"]["cases"][0])


def test_old_projector_remains_refusal_and_original_thresholds_unchanged(ten_cases):
    import seal_m5_round03_initial_20261116 as old
    result = seals.validate(ten_cases)
    mapping = result["validations"][0]["result"]["evidence_mapping"]
    assert old._v4_mapped(["annotation"], mapping) == ["annotation"]
    with pytest.raises(KeyError, match="manifest_evidence_id"):
        old._v4_mapped([EID], mapping)
    matrix = deepcopy(result["matrix"])
    # Original resolved/partial evidence minima are not satisfied by context.
    for assessment in matrix["cases"][0]["assessments"]:
        if assessment["axis"] == "literature":
            assert assessment["supplemental_context_ids"] == [SID]
            assessment["category"] = "PARTIAL"
            assessment["evidence_ids"] = []
    with pytest.raises(ValueError, match="lacks evidence"):
        ten_cases["module"].rounds.validate_matrix(
            ten_cases["root"], ten_cases["manifest_pin"]["path"], matrix)



@pytest.mark.parametrize("damage", ["wrong_case", "wrong_hash", "wrong_review", "wrong_version",
                                    "wrong_registration_version", "eligibility", "original_id"])
def test_real_selector_refuses_unbound_supplemental_source(ten_cases, damage):
    data, module = ten_cases, ten_cases["module"].binding
    selector = deepcopy(data["selector"])
    row = selector["cases"][0]["supplemental_contexts"][0]
    if damage == "wrong_case":
        row["case_id"] = "synthetic-01"
    elif damage == "wrong_hash":
        row["input"]["sha256"] = "0" * 64
    elif damage == "wrong_review":
        row["source_review"]["sha256"] = "0" * 64
    elif damage == "wrong_version":
        row["source_version"] = "invented-release"
    elif damage == "wrong_registration_version":
        row["profile"] += "-other"
    elif damage == "eligibility":
        row["eligibility"] = "proof"
    else:
        row["registration_id"] = "annotation"
    selected_pin = base.put(data["root"], base.SELECTOR, selector)
    manifest = deepcopy(data["manifest"])
    next(r for r in manifest["files"] if r["path"] == base.SELECTOR)["sha256"] = selected_pin["sha256"]
    manifest_pin = base.put(data["root"], ".temp/package/negative-manifest.json", manifest)
    with pytest.raises(ValueError):
        module._selector(module.Reader(data["root"]), selected_pin, manifest_pin)


def test_unregistered_actual_context_mapping_refuses(ten_cases):
    data = ten_cases
    checked = seals.validate(data)
    selected = deepcopy(data["selector"]["cases"][0])
    selected["supplemental_contexts"] = []
    item = data["case_data"][0]
    with pytest.raises(ValueError, match="absent original source ID"):
        data["module"].binding._mapping(
            item["review"], item["sidecar"], checked["validations"][0]["result"]["validation"],
            data["manifest"], selected)


@pytest.mark.parametrize("damage", ["missing", "duplicate"])
def test_complete_ten_threshold_is_unchanged(ten_cases, damage):
    config = deepcopy(ten_cases["config"])
    if damage == "missing":
        config["cases"].pop()
    else:
        config["cases"][-1] = deepcopy(config["cases"][0])
    cfg = base.put(ten_cases["root"], ".temp/reviewer-a/negative-seal-config.json", config)
    with pytest.raises(ValueError, match="ten"):
        ten_cases["module"].validate_v4(
            ten_cases["root"], selector_pin=ten_cases["selector_pin"],
            manifest_pin=ten_cases["manifest_pin"], config_pin=cfg)
