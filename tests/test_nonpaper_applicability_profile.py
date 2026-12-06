"""Synthetic regressions for the separately versioned nonpaper applicability profile.

No campaign source, reviewer judgment or live native operation is used. Full adapter
replay exercises the unchanged schema and provenance checks; explicitly marked
reducer corruption tests exercise only the normalized partition boundary.
"""
import importlib.util
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import test_occurrence_literature_availability as availability
import test_occurrence_review as legacy
import test_occurrence_review_v2 as v2case
import test_occurrence_review_v4 as inspection
import test_occurrence_role_union_profile_candidate as unioncase
import test_paper_context_association as packagecase
from kg_microbe_reviews import ReviewError

from edgemech import occurrence_profile as local
from edgemech import occurrence_review_v3 as v3
from edgemech import occurrence_review_v4 as adapter

NEW = "edgemech-occurrence-review/v4-inspection-role-union-nonpaper-applicability-candidate/v1"
ANCHOR = "edgemech-occurrence-v4-inspection-role-union-nonpaper-applicability-caller-anchors/v1-candidate"
RUNTIME = "edgemech-occurrence-v4-inspection-role-union-nonpaper-applicability-extension/v1-candidate"
LOCAL = "edgemech-occurrence-local-role-union-nonpaper-applicability-actions/v1-candidate"
REGISTRATION = "edgemech-occurrence-local-role-union-nonpaper-applicability-action-binding/v1-candidate"
LOCAL_RUNTIME = "edgemech-occurrence-local-role-union-nonpaper-applicability-action-runtime/v1-candidate"
CLI_ALIAS = "v4-union-nonpaper-applicability-context-pending"
nonpaper = availability.nonpaper
sample = packagecase.sample
case = unioncase.case
mixed = unioncase.mixed
categorical = unioncase.categorical
inspected = unioncase.inspected
encode, sha, put, pin = v2case.encode, v2case.sha, v2case.put, v2case.pin
binding = packagecase.module


def freeze(case, profile=NEW):
    if profile == adapter.PROFILE:
        case[1]["skill"] = case[2]["profile"] = profile
        return inspection.freeze(case)
    frozen = unioncase.union_anchors(case)
    case[1]["skill"] = case[2]["profile"] = profile
    v2case.repin(case)
    anchors = frozen["anchors"]
    anchors.update(
        profile=ANCHOR if profile == NEW else adapter.UNION_ANCHOR_PROFILE,
        review_sha256=sha(encode(case[1])),
        source_inputs={i["path"]: i["sha256"] for i in case[1]["source"]["inputs"]},
        proofs=pin(case[0], "proofs.json"),
        adapter_runtime=adapter.runtime_manifest(review_profile=profile),
    )
    anchors["adapter_runtime_sha256"] = sha(encode(anchors["adapter_runtime"]))
    frozen["expected_anchors_sha256"] = sha(encode(anchors))
    return frozen


def validate(case, profile=NEW, frozen=None):
    return adapter.validate_occurrence_review(
        case[0], case[1], "packet.json", "proofs.json",
        **(freeze(case, profile) if frozen is None else frozen), review_profile=profile,
    )


def set_category(case, value):
    legacy.category(case[1], "literature", value)


def detach_literature(case):
    """Synthetic no-literature-context control, retaining the claim inspection."""
    assessment = v2case.assessment(case, "literature")
    for item in [assessment, *assessment["dimensions"]]:
        item["evidence_ids"] = []
    value = availability.current_catalog(case)
    for entry in value["entries"]:
        entry["axes"].remove("literature")
        del entry["dimensions"]["literature"]
    inspection.store_catalog(case, value)


def add_finding(case):
    case[1]["findings"].append({
        "finding_id": "inspection", "issue_key": "synthetic-context", "category": "evidence",
        "severity": "informational", "status": "open", "certainty": "confirmed",
        "title": "Synthetic inspection", "description": "Nonpaper context, no proof promotion",
        "target_ids": [case[2]["occurrence_id"]], "evidence_ids": ["annotation"],
        "ownership_note": "Synthetic fixture, not a scientific vote",
    })
    value = availability.current_catalog(case)
    value["entries"][0]["finding_ids"] = ["inspection"]
    inspection.store_catalog(case, value)


def test_new_not_applicable_reuses_validated_nonpaper_predicate(nonpaper):
    """Pre-fix contrast: this exact normalized context was formerly refused."""
    set_category(nonpaper, "NOT_APPLICABLE")
    result = availability.reducer(
        nonpaper, {"annotation": availability.normalized_context()}, profile=NEW
    )
    assert result["literature"] == "NOT_APPLICABLE"


def test_new_profile_full_replay_preserves_all_authored_statements(nonpaper):
    """Pre-fix contrast also traverses the complete schema/replay/profile path."""
    set_category(nonpaper, "NOT_APPLICABLE")
    add_finding(nonpaper)
    frozen = freeze(nonpaper)
    before = deepcopy(nonpaper[1])
    result = validate(nonpaper, frozen=frozen)
    assert nonpaper[1] == before
    assert len(result["assessments"]) == 6
    assert result["assessments"]["literature"] == "NOT_APPLICABLE"
    assert result["inspection_context"]["annotation"]["eligibility"] == "none"
    assert result["inspection_context"]["annotation"]["proof_verified"] is False
    assert result["verified_quotes"] == 0
    assert all(result[k] is False for k in local.FALSE_FIELDS)
    assert all(result[k] == 0 for k in local.ZERO_FIELDS)


def test_new_profile_replays_union_role_witness_without_capability(inspected):
    before = deepcopy(inspected[1]["assessments"])
    result = validate(inspected)
    assert result["profile"] == NEW
    assert result["verified_role_definition_replays"] == 1
    witness = result["authority_candidates"]["union-relation"]
    assert witness["qualification"]["eligible_coverage"] == []
    assert witness["qualification"]["context_coverage"]
    assert inspected[1]["assessments"] == before
    assert all(result[k] is False for k in local.FALSE_FIELDS)
    assert all(result[k] == 0 for k in local.ZERO_FIELDS)


def test_new_profile_context_cannot_supply_source_report_roles(nonpaper):
    """Reducer-only corruption control; context cannot become a role witness."""
    assessment = v2case.assessment(nonpaper, "claim")
    assessment["assertion_basis"] = "source_report"
    assessment["report_witnesses"] = {
        key: ["annotation"] for key in (
            "source_instance_evidence_ids", "identity_evidence_ids", "definition_evidence_ids"
        )
    }
    with pytest.raises(ReviewError, match="Inspection context cannot supply source-report roles"):
        availability.reducer(
            nonpaper, {"annotation": availability.normalized_context()}, profile=NEW
        )


@pytest.mark.parametrize("profile", [adapter.PROFILE, adapter.UNION_PROFILE, NEW])
@pytest.mark.parametrize("category", ["NOT_APPLICABLE", "UNAVAILABLE", "UNASSESSED"])
@pytest.mark.parametrize("has_context", [False, True])
def test_profile_category_matrix_keeps_old_semantics(nonpaper, profile, category, has_context):
    set_category(nonpaper, category)
    if category == "UNASSESSED":
        nonpaper[1]["completion"] = "partial"
    if not has_context:
        detach_literature(nonpaper)
    allowed = (
        not has_context
        or (category == "UNAVAILABLE" and profile in (adapter.UNION_PROFILE, NEW))
        or (category == "NOT_APPLICABLE" and profile == NEW)
    )
    if allowed:
        assert validate(nonpaper, profile)["assessments"]["literature"] == category
    else:
        with pytest.raises(ReviewError, match="cannot conceal inspected evidence"):
            validate(nonpaper, profile)


@pytest.mark.parametrize("kind", sorted(adapter.SOURCE_KINDS))
@pytest.mark.parametrize("support", ["supports", "refutes", "context_only", "unknown"])
def test_new_profile_all_nonpaper_classes_keep_nonproof_flags(nonpaper, kind, support):
    set_category(nonpaper, "NOT_APPLICABLE")
    value = availability.current_catalog(nonpaper)
    value["entries"].append(inspection.context(nonpaper, eid="second", kind=kind, support=support))
    inspection.store_catalog(nonpaper, value)
    result = validate(nonpaper)
    assert result["inspected_context_entries"] == 2
    assert result["verified_quotes"] == 0
    assert result["inspection_context"]["second"]["support"] == support
    assert result["inspection_context"]["second"]["proof_verified"] is False


@pytest.mark.parametrize("category", ["NOT_APPLICABLE", "UNAVAILABLE"])
@pytest.mark.parametrize("kind", ["jats", "europepmc_abstract"])
@pytest.mark.parametrize("support,scope", [
    ("supports", "exact"), ("refutes", "exact"), ("partial", "partial"),
    ("context_only", "context"), ("unknown", "context"),
])
def test_actual_literal_paper_or_mixture_cannot_hide(nonpaper, category, kind, support, scope):
    set_category(nonpaper, category)
    availability.add_paper(nonpaper, kind)
    proof = next(p for p in nonpaper[2]["proofs"] if p["evidence_id"] == "paper")
    proof.update(support=support, scope=scope)
    next(e for e in nonpaper[1]["evidence"] if e["evidence_id"] == "paper")["support"] = support
    with pytest.raises(ReviewError, match="only replayed nonpaper context"):
        validate(nonpaper)


@pytest.mark.parametrize("category", ["SUPPORTS", "REFUTES", "CONFLICTING", "PARTIAL"])
def test_nonpaper_cannot_satisfy_directional_literature_thresholds(nonpaper, category):
    set_category(nonpaper, category)
    with pytest.raises(ReviewError, match="Literature lacks|Partial paper"):
        validate(nonpaper)


@pytest.mark.parametrize("category,support,scope", [
    ("SUPPORTS", "supports", "exact"), ("REFUTES", "refutes", "exact"),
    ("PARTIAL", "partial", "partial"), ("NO_MATCH", "context_only", "context"),
    ("NO_MATCH", "unknown", "context"),
])
def test_existing_literal_literature_routes_remain_available(nonpaper, category, support, scope):
    availability.add_paper(nonpaper)
    proof = next(p for p in nonpaper[2]["proofs"] if p["evidence_id"] == "paper")
    proof.update(support=support, scope=scope)
    next(e for e in nonpaper[1]["evidence"] if e["evidence_id"] == "paper")["support"] = support
    set_category(nonpaper, category)
    result = validate(nonpaper)
    assert result["assessments"]["literature"] == category
    assert result["verified_quotes"] == 1


@pytest.mark.parametrize("axis,category", [
    ("claim", "SUPPORTED_AS_STATED"), ("claim", "CONTRADICTED_AS_STATED"),
    ("claim", "CONFLICTING_EVIDENCE"), ("relation", "CORRECT"),
    ("subject_node", "INCORRECT"), ("object_node", "CORRECT"),
])
def test_other_axes_keep_their_original_evidence_requirements(nonpaper, axis, category):
    set_category(nonpaper, "NOT_APPLICABLE")
    legacy.category(nonpaper[1], axis, category)
    with pytest.raises(ReviewError):
        validate(nonpaper)


@pytest.mark.parametrize("field,value", [
    ("kind", "jats"), ("scope", "exact"), ("eligibility", "proof"),
    ("proof_verified", True), ("proof_verified", 0), ("proof_verified", None),
])
def test_normalized_partition_predicate_is_strict(nonpaper, field, value):
    set_category(nonpaper, "NOT_APPLICABLE")
    context = availability.normalized_context()
    context[field] = value
    with pytest.raises(ReviewError, match="only replayed nonpaper context"):
        availability.reducer(nonpaper, {"annotation": context}, profile=NEW)


def test_missing_nonproof_flag_and_overlapping_id_refuse(nonpaper):
    set_category(nonpaper, "NOT_APPLICABLE")
    context = availability.normalized_context()
    del context["proof_verified"]
    with pytest.raises(ReviewError, match="only replayed nonpaper context"):
        availability.reducer(nonpaper, {"annotation": context}, profile=NEW)
    context = availability.normalized_context()
    for contexts in ({}, {"annotation": context}):
        with pytest.raises(ReviewError):
            availability.reducer(
                nonpaper, contexts, {"annotation": {**context, "kind": "jats"}}, profile=NEW
            )


@pytest.mark.parametrize("damage", [
    "missing", "duplicate", "overlap", "unknown_kind", "eligibility", "quote",
    "raw_hash", "source_review_hash", "representation", "timestamp", "future",
])
def test_full_partition_and_provenance_guards_remain(nonpaper, damage):
    set_category(nonpaper, "NOT_APPLICABLE")
    value = availability.current_catalog(nonpaper)
    entry = value["entries"][0]
    if damage == "missing":
        value["entries"] = []
    elif damage == "duplicate":
        value["entries"].append(deepcopy(entry))
    elif damage == "overlap":
        nonpaper[2]["proofs"].append({**nonpaper[2]["proofs"][0], "evidence_id": "annotation"})
    elif damage == "unknown_kind":
        entry["source_kind"] = "paper"
    elif damage == "eligibility":
        entry["eligibility"] = "proof"
    elif damage == "quote":
        entry["canonical_evidence"]["quote"] = "not permitted"
        next(e for e in nonpaper[1]["evidence"] if e["evidence_id"] == "annotation")["quote"] = "not permitted"
    elif damage == "raw_hash":
        entry["input"]["sha256"] = "0" * 64
    elif damage == "source_review_hash":
        entry["inspection"]["source_review"]["sha256"] = "0" * 64
    elif damage == "representation":
        entry["inspection"]["representation_sha256s"] = []
    elif damage == "timestamp":
        entry["inspection"]["inspected_at"] = "not-a-time"
    else:
        entry["inspection"]["inspected_at"] = "2000-01-02T00:00:00Z"
    inspection.store_catalog(nonpaper, value)
    with pytest.raises(ReviewError):
        validate(nonpaper)


@pytest.mark.parametrize("identity", [
    "doi:10.1234/synthetic", " DOI:10.1234/SYNTHETIC ", "PMID:12345",
    "pmid:12345", "PMC12345", "https://pubmed.ncbi.nlm.nih.gov/12345/",
])
def test_known_paper_identity_forms_cannot_be_context(nonpaper, identity):
    set_category(nonpaper, "NOT_APPLICABLE")
    value = availability.current_catalog(nonpaper)
    value["entries"][0]["inspection"]["identifiers"].append(identity)
    inspection.store_catalog(nonpaper, value)
    with pytest.raises(ReviewError, match="paper representation or identifier"):
        validate(nonpaper)


@pytest.mark.parametrize("exclusion", ["sha256s", "identifiers", "references"])
def test_frozen_paper_exclusions_are_still_enforced(nonpaper, exclusion):
    set_category(nonpaper, "NOT_APPLICABLE")
    frozen = freeze(nonpaper)
    entry = availability.current_catalog(nonpaper)["entries"][0]
    item = {
        "sha256s": entry["input"]["sha256"],
        "identifiers": entry["inspection"]["identifiers"][0],
        "references": entry["canonical_evidence"]["reference"],
    }[exclusion]
    frozen["anchors"]["inspection"]["paper_exclusions"][exclusion].append(item)
    frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError, match="paper representation or identifier"):
        validate(nonpaper, frozen=frozen)


@pytest.mark.parametrize("field", ["axes", "dimensions", "finding_ids"])
def test_catalog_cannot_drop_applicability(nonpaper, field):
    set_category(nonpaper, "NOT_APPLICABLE")
    add_finding(nonpaper)
    value = availability.current_catalog(nonpaper)
    value["entries"][0][field] = {} if field == "dimensions" else []
    inspection.store_catalog(nonpaper, value)
    with pytest.raises(ReviewError, match="canonical applicability links"):
        validate(nonpaper)


@pytest.mark.parametrize("field", ["assessment", "dimension", "finding"])
def test_one_sided_link_edits_refuse(nonpaper, field):
    set_category(nonpaper, "NOT_APPLICABLE")
    add_finding(nonpaper)
    if field == "assessment":
        v2case.assessment(nonpaper, "literature")["evidence_ids"] = []
    elif field == "dimension":
        v2case.assessment(nonpaper, "literature")["dimensions"][0]["evidence_ids"] = []
    else:
        nonpaper[1]["findings"][0]["evidence_ids"] = ["source"]
    with pytest.raises(ReviewError):
        validate(nonpaper)


@pytest.mark.parametrize("field", ["evidence_ids", "target_ids"])
def test_shared_finding_minimum_one_is_unchanged(nonpaper, field):
    set_category(nonpaper, "NOT_APPLICABLE")
    add_finding(nonpaper)
    nonpaper[1]["findings"][0][field] = []
    with pytest.raises(ReviewError):
        validate(nonpaper)


def test_frozen_inspection_hash_cannot_follow_rewritten_narrative(nonpaper):
    set_category(nonpaper, "NOT_APPLICABLE")
    old = freeze(nonpaper)
    value = availability.current_catalog(nonpaper)
    value["entries"][0]["inspection"]["inferences"] = ["Different synthetic interpretation"]
    inspection.store_catalog(nonpaper, value)
    new = freeze(nonpaper)
    new["anchors"]["inspection"]["sources"] = old["anchors"]["inspection"]["sources"]
    new["expected_anchors_sha256"] = sha(encode(new["anchors"]))
    with pytest.raises(ReviewError, match="Inspection provenance differs"):
        validate(nonpaper, frozen=new)


@pytest.mark.parametrize("damage", ["anchor_profile", "runtime", "review_profile", "sidecar", "protocol"])
def test_profile_and_runtime_bindings_fail_closed(nonpaper, damage):
    set_category(nonpaper, "NOT_APPLICABLE")
    frozen = freeze(nonpaper)
    anchors = frozen["anchors"]
    if damage == "anchor_profile":
        anchors["profile"] = adapter.UNION_ANCHOR_PROFILE
    elif damage == "runtime":
        anchors["adapter_runtime"] = adapter.runtime_manifest(review_profile=adapter.UNION_PROFILE)
        anchors["adapter_runtime_sha256"] = sha(encode(anchors["adapter_runtime"]))
    elif damage == "review_profile":
        nonpaper[1]["skill"] = adapter.UNION_PROFILE
        anchors["review_sha256"] = sha(encode(nonpaper[1]))
    elif damage == "sidecar":
        nonpaper[2]["profile"] = adapter.UNION_PROFILE
        v2case.repin(nonpaper)
        anchors.update(
            source_inputs={i["path"]: i["sha256"] for i in nonpaper[1]["source"]["inputs"]},
            proofs=pin(nonpaper[0], "proofs.json"), review_sha256=sha(encode(nonpaper[1])),
        )
    else:
        anchors["protocol_id"] = "mismatched-protocol"
    frozen["expected_anchors_sha256"] = sha(encode(anchors))
    with pytest.raises(ReviewError):
        validate(nonpaper, frozen=frozen)


def test_new_profile_and_local_runtime_have_distinct_names():
    assert adapter.base_profile(NEW) == v3.UNION_PROFILE
    assert adapter.runtime_manifest(review_profile=NEW)["profile"] == RUNTIME
    assert local._profiles(NEW) == (LOCAL, REGISTRATION, LOCAL_RUNTIME)
    assert local.runtime_manifest(review_profile=NEW)["profile"] == LOCAL_RUNTIME
    with pytest.raises(ReviewError, match="Unknown fixed"):
        adapter.runtime_manifest(review_profile=NEW + "-unknown")


@pytest.mark.parametrize("options", [{}, {"external": True}, {"source_association": True},
                                    {"source_association": True, "paper_context": True}])
def test_binding_retains_union_shapes_and_policy(options):
    assert binding.profile_fields(NEW, **options) == binding.profile_fields(adapter.UNION_PROFILE, **options)
    fields = binding.profile_fields(NEW, **options)
    assert "role_union_qualification_policy" in fields[2]
    assert "role_union_qualification_policy" in fields[3]


def test_union_primary_source_gate_accepts_only_explicit_profiles():
    p = {"path": "synthetic.json", "sha256": "a" * 64}
    proof = {"evidence_id": "union", "kind": v3.UNION_ROLE_STRUCTURED,
             "input": p, "bridge": p, "role_policy": p}
    for profile in (adapter.UNION_PROFILE, NEW):
        binding._primary_sources({"inputs": {}}, {"proofs": [proof]}, {p["path"]: p["sha256"]},
                                 review_profile=profile)
    with pytest.raises(ValueError, match="explicit selector profile"):
        binding._primary_sources({"inputs": {}}, {"proofs": [proof]}, {p["path"]: p["sha256"]})


def test_new_selector_dispatch_and_mismatched_review_profile(sample):
    sample["selector"]["review_profile"] = sample["profile"] = NEW
    packagecase.select(sample)
    sample["selector"]["review_profile"] = adapter.UNION_PROFILE
    with pytest.raises(ValueError):
        packagecase.select(sample)


@pytest.mark.parametrize("alias,profile", [
    ("v4-context-pending", adapter.PROFILE), ("v4-union-context-pending", adapter.UNION_PROFILE),
    (CLI_ALIAS, NEW),
])
def test_author_cli_exact_translation_without_authoring(monkeypatch, alias, profile):
    author = packagecase.author
    captured = []
    monkeypatch.setitem(sys.modules, "scientific_review_context_binding_20261202", binding)
    monkeypatch.setattr(author, "assemble_v4", lambda *args, **kwargs: captured.append(kwargs) or {})
    monkeypatch.setattr(sys, "argv", ["author", "--review-profile", alias, "--selector", "selector.json",
        "--selector-sha256", "a"*64, "--manifest", "manifest.json", "--manifest-sha256", "b"*64,
        "--spec", "own.json", "--spec-sha256", "c"*64, "--output", "private-output"])
    author.main()
    assert captured[0]["review_profile"] == profile


@pytest.mark.parametrize("profile", [adapter.PROFILE, adapter.UNION_PROFILE, NEW])
def test_sealer_explicit_profile_gate_without_sealing(tmp_path, profile):
    path = Path(__file__).resolve().parents[1] / "scripts/adhoc/seal_scientific_context_initial_20261202.py"
    spec = importlib.util.spec_from_file_location("nonpaper_sealer_test", path)
    sealer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sealer)
    matrix = put(tmp_path, "seal/matrix.json", {"cases": []})
    document = {key: None for key in sealer.V4_RESULT_FIELDS}
    document.update(schema=sealer.V4_SCHEMA, review_profile=profile, scope=sealer.V4_SCOPE,
                    matrix=matrix, saved_at="2000-01-01T00:00:00Z")
    seal = put(tmp_path, "seal/seal.json", document)
    put(tmp_path, "seal/matrix.v4-receipt.json", {"schema": sealer.V4_RECEIPT, "seal": seal,
        "matrix": matrix, "saved_at": document["saved_at"], "scope": sealer.V4_SCOPE})
    assert sealer._v4_outputs(tmp_path, seal)[0]["review_profile"] == profile


def test_local_registration_profile_and_authority_unchanged(nonpaper):
    set_category(nonpaper, "NOT_APPLICABLE")
    frozen = freeze(nonpaper)
    anchors, review = frozen["anchors"], nonpaper[1]
    runtime = sha(encode(local.runtime_manifest(review_profile=NEW)))
    reg = {"profile": REGISTRATION, "registration_id": "synthetic-nonpaper-validation",
        "review_profile": NEW, "root": str(nonpaper[0]), "git_head": None,
        "repository": review["repository"], "review_sha256": sha(encode(review)),
        "anchors_sha256": frozen["expected_anchors_sha256"], "runtime_sha256": runtime,
        "protocol": anchors["protocol"], "protocol_id": anchors["protocol_id"],
        "actions": ["validate"], "storage_authorization": None}
    local._authorize("validate", nonpaper[0], review, anchors, reg, sha(encode(reg)),
                     frozen["expected_anchors_sha256"], runtime, review_profile=NEW)
    for field, value in (("profile", local.UNION_REGISTRATION_PROFILE),
                         ("review_profile", adapter.UNION_PROFILE),
                         ("runtime_sha256", "0"*64), ("protocol_id", "changed")):
        bad = {**reg, field: value}
        with pytest.raises(ReviewError):
            local._authorize("validate", nonpaper[0], review, anchors, bad, sha(encode(bad)),
                             frozen["expected_anchors_sha256"], runtime, review_profile=NEW)
    with pytest.raises(ReviewError, match="not explicitly permitted"):
        local._authorize("save", nonpaper[0], review, anchors, reg, sha(encode(reg)),
                         frozen["expected_anchors_sha256"], runtime, review_profile=NEW)

