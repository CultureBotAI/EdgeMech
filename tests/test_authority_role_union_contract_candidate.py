"""Synthetic-only prospective union contract controls; no real registrations.
2026-12-02; issues220/228/267. Existing v0/default route remains unchanged.
"""
from copy import deepcopy

import pytest
import test_authority_role_definition_candidate as fixture
import test_authority_role_union_context_candidate as union_fixture
import test_authority_role_witness_composition as legacy_fixture

from edgemech import authority_role_union_definition_candidate as binder
from edgemech import authority_role_union_witness_composition as new
from edgemech import authority_role_witness_composition as old


def encode(value):
    return new.canonical(value)


def sha(raw):
    return new.digest(raw)


@pytest.fixture
def case():
    value = fixture.case.__wrapped__()
    value["source_raw"] = union_fixture.fixture(domain=union_fixture.union())
    value["bridge"]["entries"][0]["source_entity"] = union_fixture.E
    value["bridge_raw"] = encode(value["bridge"])
    value["binding"]["source_entity"] = union_fixture.E
    value["binding"]["bridge"]["sha256"] = sha(value["bridge_raw"])
    value["policy"]["bridge"]["sha256"] = sha(value["bridge_raw"])
    replay = binder.legacy.replay_definition_context_union_candidate(value["source_raw"], union_fixture.E)
    value["binding"]["source"].update(sha256=sha(value["source_raw"]),
        ontology_iri=replay["ontology_iri"], version_iri=replay["version_iri"])
    value["policy"]["ontology_iri"] = replay["ontology_iri"]
    value["binding"]["definition_replay"] = replay
    value["binding"]["profile"] = binder.BINDING_PROFILE
    value["policy"]["profile"] = binder.POLICY_PROFILE
    fixture.repin(value)
    return value


def bound(value):
    return binder.bind_role_definition_candidate(**value["original"],
        source_raw=value["source_raw"], bridge_raw=value["bridge_raw"],
        binding_raw=encode(value["binding"]), binding_sha256=value["binding_sha256"],
        policy_raw=encode(value["policy"]), policy_sha256=value["policy_sha256"],
        explanation=value["explanation"])


def preparation(value, scope="exact", support="supports"):
    replay = bound(value)
    use = {
        "profile": new.USE_PROFILE, "evidence_id": replay["evidence_id"],
        "role_binding_sha256": value["binding_sha256"], "role_replay_sha256": sha(encode(replay)),
        "original_field": replay["original_field"], "original_id": replay["original_id"],
        "source_entity": replay["source_entity"], "definition_source_sha256": sha(value["source_raw"]),
        "bridge_source_sha256": sha(value["bridge_raw"]), "reference": value["binding"]["source"]["reference"],
        "locator": "Synthetic direct union context", "axes": ["relation", "claim"], "scope": scope,
        "scope_rationale": "Synthetic independently declared scope.", "inspected_extent": "Ordered synthetic member contexts.",
        "support": support, "explanation_sha256": sha(value["explanation"]["text"].encode()),
    }
    runtime = new.runtime_manifest()
    return {**deepcopy(value["original"]), "definition_source_raw": value["source_raw"],
        "bridge_raw": value["bridge_raw"], "role_binding_raw": encode(value["binding"]),
        "role_binding_sha256": value["binding_sha256"], "role_policy_raw": encode(value["policy"]),
        "role_policy_sha256": value["policy_sha256"], "explanation": deepcopy(value["explanation"]),
        "evidence_use_raw": encode(use), "evidence_use_sha256": sha(encode(use)),
        "expected_runtime": runtime, "expected_runtime_sha256": sha(encode(runtime))}


def records(prepared, disposition="QUALIFIED_EXACT"):
    registration, policy = legacy_fixture.qualification_records(prepared, disposition=disposition)
    registration["profile"] = new.qualification.PROFILE
    policy["profile"] = new.qualification.POLICY_PROFILE
    return registration, policy


def combined(args, registration, policy):
    return legacy_fixture.qualification_arguments(args, registration, policy)


def test_old_named_route_and_schema_remain_exact():
    value = fixture.case.__wrapped__()
    old_result = fixture.run(value)
    assert binder.legacy.replay_definition_context_union_candidate(
        value["source_raw"], fixture.ENTITY) == old_result["definition_replay"]
    args = legacy_fixture.preparation(value)
    prepared = old.prepare_role_witness(**args)
    registration, policy = legacy_fixture.qualification_records(prepared)
    result = old.compose_role_witness(**legacy_fixture.qualification_arguments(args, registration, policy))
    assert result["profile"] == "edgemech-authority-role-composition/v0-candidate"
    assert old.qualification.PROFILE == "kg-microbe-authority-role-witness-qualification/v1"
    assert old.qualification.SCHEMA["$defs"]["role_definition"]["properties"]["extent"] == {
        "const": "full_selected_property_and_direct_named_parent_domain_range_nodes_and_selected_axioms"}
    assert not result["native_profile_admitted"]


def test_explicit_union_preparation_and_synthetic_contract(case):
    args = preparation(case)
    prepared = new.prepare_role_witness(**args)
    definition = prepared["binding"]["role_definition"]
    assert definition["definition_profile"] == binder.legacy.UNION_CONTEXT_PROFILE
    assert definition["extent"] == binder.legacy.UNION_CONTEXT_EXTENT
    assert definition["direct_restrictive_expressions"]["domain"] == [
        {"kind": "anonymous_union", "members": [union_fixture.D1, union_fixture.D2, union_fixture.D3]}]
    assert prepared["binding"]["packet_binding"]["original_fields"]["predicate"] == "biolink:capable_of"
    assert prepared["binding"]["entity"] == "RO:0002215"
    assert prepared["binding"]["entity"] != definition["source_entity"]
    registration, policy = records(prepared)
    result = new.compose_role_witness(**combined(args, registration, policy))
    assert result["qualification"]["eligible_coverage"]
    assert result["candidate_replay"]["qualified_capabilities"] == []
    assert result["candidate_replay"]["bridge_authority_authenticated"] is False
    assert result["candidate_replay"]["independent_origin"] == "NOT_ESTABLISHED"
    assert result["candidate_replay"]["definition_replay"]["shared_schema_compatibility"] == "NOT_ESTABLISHED"
    for key in ("scientific_approval", "native_profile_admitted"):
        assert result[key] is False
    assert result["verified_quotes"] == result["production_credit"] == result["calibration_credit"] == 0


def test_legacy_entry_refuses_union_and_new_entry_requires_union(case):
    with pytest.raises(binder.RoleDefinitionError):
        fixture.run(case)
    named = fixture.case.__wrapped__()
    named["binding"]["profile"] = binder.BINDING_PROFILE
    named["policy"]["profile"] = binder.POLICY_PROFILE
    fixture.repin(named)
    with pytest.raises(binder.RoleDefinitionError, match="Explicit union replay"):
        bound(named)


@pytest.mark.parametrize("location,value", [
    ("binding", binder.legacy.BINDING_PROFILE),
    ("policy", binder.legacy.POLICY_PROFILE),
    ("replay_profile", binder.legacy.PROFILE),
    ("extent", "full_selected_property_and_direct_named_parent_domain_range_nodes_and_selected_axioms"),
])
def test_profiles_and_extents_cannot_cross_dispatch(case, location, value):
    if location in {"binding", "policy"}:
        case[location]["profile"] = value
    else:
        key = "profile" if location == "replay_profile" else "extent"
        case["binding"]["definition_replay"][key] = value
    fixture.repin(case)
    with pytest.raises(binder.RoleDefinitionError):
        bound(case)


@pytest.mark.parametrize("mutation", ["order", "member", "omit_context", "member_index_bool", "context_annotation", "omit_external"])
def test_full_typed_replay_mutations_reject_after_outer_repin(case, mutation):
    replay = case["binding"]["definition_replay"]
    if mutation == "order":
        replay["direct_restrictive_expressions"]["domain"][0]["members"].reverse()
    elif mutation == "member":
        replay["direct_restrictive_expressions"]["domain"][0]["members"][0] = "https://example.invalid/substitute"
    elif mutation == "omit_context":
        replay["context"] = [x for x in replay["context"] if x["role"] != "domain_union_member"]
    elif mutation == "member_index_bool":
        next(x for x in replay["context"] if x["role"] == "domain_union_member")["member_index"] = False
    elif mutation == "context_annotation":
        next(x for x in replay["context"] if x["role"] == "domain_union_member")["node"]["children"] = []
    else:
        replay["external_references"] = []
    fixture.repin(case)
    with pytest.raises(binder.RoleDefinitionError, match="Reviewed definition/context replay differs"):
        bound(case)


@pytest.mark.parametrize("mutation", ["old_extent", "old_profile", "missing_kind", "duplicate_member", "member_number", "mixed_named_union", "union_subproperty", "no_union"])
def test_shared_schema_closed_typed_union_shape(case, mutation):
    binding = new.prepare_role_witness(**preparation(case))["binding"]
    definition = binding["role_definition"]
    expressions = definition["direct_restrictive_expressions"]
    if mutation == "old_extent":
        definition["extent"] = old.qualification.SCHEMA["$defs"]["role_definition"]["properties"]["extent"]["const"]
    elif mutation == "old_profile":
        definition["definition_profile"] = binder.legacy.PROFILE
    elif mutation == "missing_kind":
        expressions["domain"][0].pop("kind")
    elif mutation == "duplicate_member":
        expressions["domain"][0]["members"][1] = expressions["domain"][0]["members"][0]
    elif mutation == "member_number":
        expressions["domain"][0]["members"][0] = 1
    elif mutation == "mixed_named_union":
        expressions["domain"].append({"kind": "named", "entity": union_fixture.D1})
    elif mutation == "union_subproperty":
        expressions["subPropertyOf"] = deepcopy(expressions["domain"])
    else:
        expressions["domain"] = []
    with pytest.raises(new.qualification.QualificationError):
        new.qualification._validate(binding, "binding")


def test_old_shared_contract_refuses_new_binding_and_new_refuses_old(case):
    new_binding = new.prepare_role_witness(**preparation(case))["binding"]
    with pytest.raises(old.qualification.QualificationError):
        old.qualification._validate(new_binding, "binding")
    old_binding = old.prepare_role_witness(**legacy_fixture.preparation(fixture.case.__wrapped__()))["binding"]
    with pytest.raises(new.qualification.QualificationError):
        new.qualification._validate(old_binding, "binding")


@pytest.mark.parametrize("key", ["source_origin", "independence", "explanation_authorship", "bridge_origin", "bridge_independence"])
def test_all_five_independent_review_gates_remain(case, key):
    args = preparation(case)
    registration, policy = records(new.prepare_role_witness(**args))
    registration[key].update(status="UNESTABLISHED", review_receipt_sha256=None)
    with pytest.raises(new.RoleCompositionError):
        new.compose_role_witness(**combined(args, registration, policy))


def test_context_without_reviews_conveys_no_eligible_coverage(case):
    args = preparation(case, scope="context", support="context_only")
    registration, policy = records(new.prepare_role_witness(**args), disposition="CONTEXT_ONLY")
    for key in new.qualification.REVIEW_FIELDS:
        registration[key].update(status="UNESTABLISHED", review_receipt_sha256=None)
    result = new.compose_role_witness(**combined(args, registration, policy))
    assert result["qualification"]["eligible_coverage"] == []
    assert result["qualification"]["context_coverage"]


@pytest.mark.parametrize("damage", ["runtime_schema", "runtime_parser", "policy_implementation", "semantic_receipt", "registration_pin", "explanation"])
def test_independent_runtime_policy_and_authorship_anchors_remain(case, damage):
    args = preparation(case)
    registration, policy = records(new.prepare_role_witness(**args))
    if damage.startswith("runtime_"):
        key = "shared_role_qualification_schema" if damage == "runtime_schema" else "role_union_definition_parser"
        args["expected_runtime"]["components"][key] = "0" * 64
        args["expected_runtime_sha256"] = sha(encode(args["expected_runtime"]))
    elif damage == "policy_implementation":
        policy["replay_implementation_sha256s"] = ["0" * 64]
    elif damage == "semantic_receipt":
        registration["coverage"][0]["review_receipt_sha256"] = "0" * 64
    elif damage == "explanation":
        args["explanation"]["text"] += " changed"
    full = combined(args, registration, policy)
    if damage == "registration_pin":
        full["qualification_registration_raw"] += b" "
    with pytest.raises(new.RoleCompositionError):
        new.compose_role_witness(**full)


def test_exact_original_relation_cannot_be_replaced_by_predicate(case):
    case["binding"]["original_field"] = case["policy"]["original_field"] = "predicate"
    fixture.repin(case)
    with pytest.raises(binder.RoleDefinitionError, match="Original relation"):
        bound(case)


def test_original_embedded_body_cannot_be_relabelled_independent_source(case):
    raw = case["original"]["input_bytes"]["source.json"]
    case["source_raw"] = raw
    case["binding"]["source"]["sha256"] = sha(raw)
    fixture.repin(case)
    with pytest.raises(binder.RoleDefinitionError, match="retained original-source copy"):
        bound(case)

