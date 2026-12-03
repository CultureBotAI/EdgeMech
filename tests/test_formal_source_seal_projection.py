"""Typed sealing projections for neutral source associations, using synthetic replay.

Original manifest evidence IDs and exact source-report witness requirements stay
unchanged. No live seal, comparison, policy registration or canonical SAVE.
"""
import importlib.util
import sys

import pytest
import test_formal_source_association as source

neutral = source.neutral
sample = source.sample
role_case = source.role_case
pending_author = source.pending_author
module = source.module


@pytest.fixture
def sealer(monkeypatch):
    path = source.prior.ADHOC / "seal_scientific_context_initial_20261202.py"
    monkeypatch.setitem(sys.modules, "scientific_review_context_binding_20261202", module)
    spec = importlib.util.spec_from_file_location("neutral_source_sealer", path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def context_mapping(s):
    context = {"input": s["raw"], "source_kind": s["row"]["source_kind"],
               "scope": "context", "eligibility": "none", "proof_verified": False,
               "inspected_extent": "Synthetic full definition and restrictive context."}
    return module._mapping({"evidence": [{"evidence_id": "own-inspection"}]}, {"proofs": []},
                           {"inspection_context": {"own-inspection": context}},
                           s["manifest"], s["case"])["own-inspection"]


def test_qualified_mapping_is_preserved_but_never_becomes_original_report_witness(neutral, sealer):
    s, o = neutral, source.own(neutral)
    mapped = source.replay_map(s, o)
    eid = o["proof"]["evidence_id"]
    row = mapped[eid]
    assert sealer._source_identity(row) == ("external_authority_id", s["row"]["source_registration_id"])
    assert sealer._v4_mapped([eid], mapped) == []
    with pytest.raises(ValueError, match="exact report witness"):
        sealer._v4_mapped([eid], mapped, proof_only=True)
    original = {"manifest_evidence_id": "original", "representation": "proof", "proof_verified": True}
    assert sealer._v4_mapped(["original-proof"], {"original-proof": original}, proof_only=True) == ["original"]


def test_context_is_preserved_without_proof_or_definition_coverage(neutral, sealer):
    row = context_mapping(neutral)
    assert sealer._source_identity(row) == ("external_source_id", neutral["row"]["source_registration_id"])
    assert row["inspection"]["inspected_extent"]
    assert "coverage" not in row
    with pytest.raises(ValueError, match="exact report witness"):
        sealer._v4_mapped(["context"], {"context": row}, proof_only=True)


def test_projection_keeps_exact_external_mapping_and_all_canonical_links(pending_author, sealer):
    s, o, _, _, _, _ = pending_author
    receipt = source.author_run(pending_author)
    review = module.Reader(s["tmp_path"]).json(receipt["review"])
    mapping = source.replay_map(s, o)
    eid = o["proof"]["evidence_id"]
    for assessment in review["assessments"]:
        assessment["summary"] = "Synthetic authored assessment."
        if assessment["assessment_id"] == "relation":
            assessment["evidence_ids"] = [eid]
            assessment["dimensions"][0]["evidence_ids"] = [eid]
    original = s["manifest"]["cases"][0]
    projection = sealer._v4_project(review, mapping, original)
    retained = projection["external_definition_sources"][eid]
    assert retained["mapping"] == mapping[eid]
    assert retained["axes"] == ["relation"]
    assert retained["dimensions"]
    assert retained["finding_ids"] == []
    assert projection["supplemental_contexts"] == {}
    assert len(projection["assessments"]) == 6
    relation = next(a for a in projection["assessments"] if a["axis"] == "relation")
    assert relation["external_definition_source_ids"] == [s["row"]["source_registration_id"]]
    assert relation["evidence_ids"] == []
    assert relation["supplemental_context_ids"] == []
    # The unchanged original-ID/report contract still rejects an unfilled role.
    report = {"axis": "claim", "category": next(iter(module.rounds.RESOLVED["claim"])),
              "assertion_basis": "source_report", "dimensions": {"assertion_scope": "scope"},
              "evidence_ids": [], "report_witnesses": {"scope": "scope",
                "source_instance_evidence_ids": [], "identity_evidence_ids": [],
                "definition_evidence_ids": []}}
    with pytest.raises(ValueError, match="required witness group"):
        module.rounds.validate_assertion_basis(report)


@pytest.mark.parametrize("mutation", [
    lambda r: r.update(manifest_evidence_id="legacy-source"),
    lambda r: r.update(supplemental_context_id="supplemental-context:alias"),
    lambda r: r.update(external_source_id=r["external_authority_id"]),
    lambda r: r.update(external_authority_id="external-definition:old-fixed-proof"),
    lambda r: r.update(proof_verified=False),
    lambda r: r["coverage"].update(purpose="source_report"),
    lambda r: r["coverage"].update(scope="partial"),
    lambda r: r["coverage"].update(dimension="activity"),
    lambda r: r["source"].update(original_generating_version="claimed"),
    lambda r: r.update(extra=True),
])
def test_sealer_refuses_external_identity_and_scope_promotion(neutral, sealer, mutation):
    o = source.own(neutral)
    row = source.replay_map(neutral, o)[o["proof"]["evidence_id"]]
    mutation(row)
    with pytest.raises(ValueError):
        sealer._source_identity(row)


@pytest.mark.parametrize("mutation", [
    lambda r: r.update(proof_verified=True),
    lambda r: r.update(eligibility="definition"),
    lambda r: r["inspection"].update(proof_verified=True),
    lambda r: r.update(scope="exact"),
    lambda r: r.update(coverage={}),
])
def test_context_projection_cannot_claim_proof(neutral, sealer, mutation):
    row = context_mapping(neutral)
    mutation(row)
    with pytest.raises(ValueError):
        sealer._source_identity(row)


def test_initial_seal_delegate_preserves_common_ten_case_selector(neutral, sealer):
    s = neutral
    source.prior.selected(s)
    def pin(p):
        return {"path": p, "sha256": module.rounds.digest((s["tmp_path"] / p).read_bytes())}
    selector, manifest, _ = sealer._selected(module.Reader(s["tmp_path"]),
        pin(s["selector_pin"]["path"]), pin(s["manifest_pin"]["path"]))
    assert selector == s["selector"]
    assert len(selector["cases"]) == len(manifest["cases"]) == 10
    assert selector["schema"] == module.SOURCE_UNION_SCHEMA


def test_legacy_original_projection_shape_has_no_new_fields(neutral, sealer):
    review = {"evidence": [{"evidence_id": "literal"}], "findings": [], "assessments": [{
        "assessment_id": "relation", "summary": "Original synthetic judgment.",
        "evidence_ids": ["literal"], "dimensions": [
            {"name": "axis", "value": "relation", "evidence_ids": []},
            {"name": "category", "value": "UNRESOLVED", "evidence_ids": []},
            {"name": "scope", "value": "synthetic", "evidence_ids": []}]}]}
    case = {**neutral["manifest"]["cases"][0], "evidence_ids": ["original"]}
    mapping = {"literal": {"manifest_evidence_id": "original", "representation": "proof",
                           "proof_verified": True}}
    projected = sealer._v4_project(review, mapping, case)
    assert set(projected) == {"case_id", "occurrence_id", "assessments", "supplemental_contexts"}
    assert set(projected["assessments"][0]) == {
        "axis", "category", "scope", "rationale", "dimensions", "evidence_ids", "supplemental_context_ids"}
    assert projected["assessments"][0]["evidence_ids"] == ["original"]

@pytest.fixture
def seal_validation(neutral, sealer, monkeypatch):
    """Exercise validate_v4 and its real matrix path with one actual qualified row.

    Package selection and ten whole-case replay calls are synthetic boundaries.
    The definition row comes from real synthetic role replay/qualification;
    validate_v4's guard, canonical checks, projection and matrix checks all run.
    No live registry, whole-case validation, seal write or postflight is claimed.
    """
    from copy import deepcopy

    s, o = neutral, source.own(neutral)
    mapped = source.replay_map(s, o)
    eid = o["proof"]["evidence_id"]
    selector = deepcopy(s["selector"])
    manifest = {"round_id": "synthetic-round", "cases": deepcopy(s["manifest"]["cases"]),
                "files": []}
    manifest_pin = s["put"]("seal/manifest.json", manifest)
    selector_pin = s["put"]("seal/selector.json", selector)
    identity = {**o["reviewer"], "slot": "reviewer-a", "model": "synthetic-model",
                "session_id": "synthetic-session", "historical_exposure": "synthetic-exposed"}
    entries, replayed, results = [], [], {}
    for case in manifest["cases"]:
        cid = case["case_id"]
        prefix = ".temp/reviewer-a/" + cid
        mapping = deepcopy(mapped) if cid == s["case"]["case_id"] else {}
        evidence = [deepcopy(o["evidence"])] if mapping else []
        assessments = []
        for axis, categories in module.rounds.CATEGORIES.items():
            forbidden = module.rounds.RESOLVED.get(axis, set()) | {
                "UNASSESSED", "SUPPORTS", "REFUTES", "CONFLICTING", "PARTIAL"}
            category = next(c for c in sorted(categories) if c not in forbidden)
            dims = {name: "Synthetic scope." for name in module.rounds.DETAILS[axis]}
            dims.update(axis=axis, category=category, scope="Synthetic scope.")
            links = [eid] if mapping and axis == "relation" else []
            assessments.append({"assessment_id": axis, "summary": "Synthetic unresolved judgment.",
                                "evidence_ids": links, "dimensions": [
                                    {"name": key, "value": value, "evidence_ids": links}
                                    for key, value in dims.items()]})
        metadata = {"review_id": "synthetic-" + cid, "findings": []}
        review = {**metadata, "assessments": assessments, "evidence": evidence,
                  "source": {"inputs": []}}
        review_pin = s["put"](prefix + "/review.json", review)
        spec = {"reviewer_identity": {key: identity[key] for key in
                                     (*sealer.IDENTITY_KEYS, "historical_exposure")},
                "case_id": cid, "reviewer_slot": "reviewer-a",
                "review_profile": s["profile"], "assessment_representation": "canonical",
                "assessments": deepcopy(assessments), "review": deepcopy(metadata)}
        spec_pin = s["put"](prefix + "/spec.json", spec)
        late = {key: None for key in module.BINDING_FIELDS}
        late.update(case_id=cid, reviewer=deepcopy(identity), review=review_pin,
                    authored_inputs={spec_pin["path"]: spec_pin["sha256"]})
        for name in ("proofs", "anchors", "registration"):
            late[name] = s["put"](prefix + "/" + name + ".json", {})
        late_pin = s["put"](prefix + "/binding.json", late)
        entries.append({"case_id": cid, "case_binding": late_pin, "authored_spec": spec_pin})
        results[late_pin["path"]] = {
            "status": "TRUSTED_BINDING_REPLAYED_NOT_ADMITTED", "case_id": cid,
            "scientific_approval": False, "calibration_credit": 0, "production_credit": 0,
            "canonical_persistence": "not_attempted", "evidence_mapping": mapping}
    config_pin = s["put"]("seal/config.json", {
        "schema": sealer.V4_CONFIG, "review_profile": s["profile"],
        "selector": selector_pin, "manifest": manifest_pin, "reviewer_slot": "reviewer-a",
        "cases": entries})
    files = {sealer.HELPER: {"sha256": sealer._v4_source_sha()}}
    monkeypatch.setattr(sealer, "_selected", lambda *args: (selector, manifest, files))

    def checked(root, *, case_binding_pin, **kwargs):
        replayed.append(case_binding_pin["path"])
        return deepcopy(results[case_binding_pin["path"]])

    monkeypatch.setattr(module, "validate", checked)
    monkeypatch.setattr(sealer, "_v4_recheck", lambda *args: None)

    def run():
        return sealer.validate_v4(s["tmp_path"], selector_pin=selector_pin,
                                  manifest_pin=manifest_pin, config_pin=config_pin)

    return {"run": run, "selector": selector, "manifest": manifest, "results": results,
            "entries": entries, "replayed": replayed, "eid": eid, "source": s, "own": o}


def test_validate_v4_accepts_actual_definition_mapping_through_complete_matrix(seal_validation):
    f = seal_validation
    result = f["run"]()
    assert len(f["replayed"]) == len(result["matrix"]["cases"]) == 10
    assert sum(len(c["assessments"]) for c in result["matrix"]["cases"]) == 60
    first = result["matrix"]["cases"][0]
    retained = first["external_definition_sources"][f["eid"]]["mapping"]
    assert retained["representation"] == "qualified_predicate_definition"
    assert retained["proof_verified"] is True
    assert all(not axis["evidence_ids"] for axis in first["assessments"])
    assert result["native_admission"] is result["scientific_approval"] is False


@pytest.mark.parametrize("defect", [
    "legacy_schema", "unknown_schema", "unknown_type", "false_proof",
    "old_external_id", "mixed_original_id", "context_promotion", "original_third_type",
])
def test_validate_v4_refuses_schema_type_and_context_promotion(seal_validation, defect):
    f = seal_validation
    row = f["results"][f["entries"][0]["case_binding"]["path"]]["evidence_mapping"][f["eid"]]
    if defect == "legacy_schema":
        f["selector"]["schema"] = module.UNION_SCHEMA
    elif defect == "unknown_schema":
        f["selector"]["schema"] = "unknown-selector"
    elif defect == "unknown_type":
        row["representation"] = "unknown"
    elif defect == "false_proof":
        row["proof_verified"] = False
    elif defect == "old_external_id":
        row["external_authority_id"] = "external-definition:old-fixed"
    elif defect == "mixed_original_id":
        row["manifest_evidence_id"] = "legacy-source"
    elif defect == "context_promotion":
        row.clear()
        row.update(context_mapping(f["source"]), proof_verified=True)
    elif defect == "original_third_type":
        row.clear()
        row.update(manifest_evidence_id="legacy-source",
                   representation="qualified_predicate_definition", proof_verified=True)
    with pytest.raises(ValueError):
        f["run"]()
    assert len(f["replayed"]) == 1


def test_validate_v4_preserves_source_context_without_proof_eligibility(seal_validation):
    f = seal_validation
    mapping = f["results"][f["entries"][0]["case_binding"]["path"]]["evidence_mapping"]
    mapping[f["eid"]] = context_mapping(f["source"])
    result = f["run"]()
    row = result["matrix"]["cases"][0]["external_definition_sources"][f["eid"]]["mapping"]
    assert row["representation"] == "inspection_context"
    assert row["proof_verified"] is False
    assert row["eligibility"] == "none"


