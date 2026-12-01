"""Synthetic, offline contract contrasts; issues220/228/267, 2026-11-30.

No real scientific sources, native validation, canonical writes or registrations.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy

import pytest

from edgemech.authority_fact_candidate import PROFILE as FACT_PROFILE
from edgemech.authority_proof_candidate import (
    PROFILE,
    REGISTRATION_PROFILE,
    AuthorityBindingError,
    bind_authority_proof_candidate,
)

OBO = b"format-version: 1.2\ndata-version: fixture/1\n[Term]\nid: TEST:42\nis_a: TEST:2\n"
EXPLANATION = "The selected fixture statement is bound to the original role, not a scientific verdict."


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def example():
    packet = {
        "occurrence_id": "urn:fixture:occurrence:1",
        "original_fields": {"subject": "TEST:42", "predicate": "biolink:fixture_relation",
                            "relation": "RO:0000001", "object": "TEST:99"},
        "source_instances": [
            {"role": "packet", "locator": "packet.json", "sha256": sha(b"packet wrapper")},
            {"role": "packet_input", "locator": "original.json", "sha256": sha(b"original wrapper")},
            {"role": "embedded_source_text", "locator": "packet.json#/source_records/0/text",
             "sha256": sha(b"original embedded body")},
        ],
    }
    source = {"identity": "fixture:ontology", "reference": "https://example.invalid/fixture",
              "sha256": sha(OBO), "format": "obo_term_links",
              "version": {"kind": "embedded", "value": "fixture/1"}}
    facts = [{"field": "id", "expected": "TEST:42"}, {"field": "is_a", "expected": ["TEST:2"]}]
    registration = {
        "profile": REGISTRATION_PROFILE, "registration_id": "fixture-registration-1",
        "status": "PROPOSED_UNREGISTERED", "packet_binding": deepcopy(packet),
        "source": source, "entity": "TEST:42", "original_field": "subject", "original_role": "subject",
        "witness_role": "entity_statement", "allowed_facts": facts,
        "version_role": "inspected_retained_release", "original_generating_version": "NOT_ESTABLISHED",
        "definition_coverage": "UNSUPPORTED",
        "independence": {"role": "independent_authority_declared",
                         "basis": "Fixture authority is separate from original source wrappers and text.",
                         "origin_witness_locator": "fixture-registration/origin"},
        "explanation": {"author_id": "fixture-author", "authorship": "independently_authored_declared",
                        "text_sha256": sha(EXPLANATION.encode())},
    }
    sidecar = {
        "profile": PROFILE, "kind": "authority_facts", "evidence_kind": "authority",
        "evidence_id": "fixture-evidence", "occurrence_id": packet["occurrence_id"],
        "registration_id": registration["registration_id"], "registration_sha256": None,
        "source_identity": source["identity"], "reference": source["reference"],
        "original_field": "subject", "original_role": "subject", "witness_role": "entity_statement",
        "version_role": "inspected_retained_release", "definition_coverage": "UNSUPPORTED",
        "scope": "partial", "scope_rationale": "Selected fixture facts only.",
        "support": "partial", "axes": ["subject_node"],
        "locator": "[Term] id=TEST:42; fields=id,is_a", "inspected_extent": "Named fixture term.",
        "explanation": {"author_id": "fixture-author", "authorship": "independently_authored_declared",
                        "text": EXPLANATION},
        "descriptor": {"profile": FACT_PROFILE, "format": source["format"],
                       "input_sha256": source["sha256"], "entity": registration["entity"],
                       "version": deepcopy(source["version"]), "facts": deepcopy(facts),
                       "explanation": EXPLANATION},
    }
    return OBO, registration, packet, sidecar


def run(raw, registration, packet, sidecar):
    registration_raw = encoded(registration)
    proof = deepcopy(sidecar)
    proof["registration_sha256"] = sha(registration_raw)
    return bind_authority_proof_candidate(raw, registration_raw, sha(registration_raw), packet, proof)


def test_role_bound_candidate_preserves_scope_and_never_admits_proof():
    args = example()
    before = deepcopy(args)
    result = run(*args)
    assert result["facts"] == [{"field": "id", "value": "TEST:42"},
                               {"field": "is_a", "value": ["TEST:2"]}]
    assert result["original_role"] == "subject"
    assert result["original_field"] == "subject"
    assert result["original_fields"] == args[2]["original_fields"]
    assert result["scope"] == result["support"] == "partial"
    assert result["explanation"]["text"] == EXPLANATION
    assert result["evidence_kind"] == "authority"
    assert result["verified_structural_facts"] == 2 and result["verified_quotes"] == 0
    for field in ("complete_identity_coverage", "complete_definition_coverage",
                  "source_origin_authenticated", "independent_authorship_verified",
                  "registration_authority_authenticated", "native_profile_admitted",
                  "scientific_approval"):
        assert result[field] is False
    assert result["original_generating_version"] == "NOT_ESTABLISHED"
    assert result["calibration_credit"] == result["production_credit"] == 0
    assert args == before


def test_content_snapshot_role_is_distinct_from_embedded_release():
    raw, registration, packet, sidecar = example()
    raw = b"<TaxaSet><Taxon><TaxId>42</TaxId><Rank>species</Rank><ParentTaxId>2</ParentTaxId></Taxon></TaxaSet>"
    packet["original_fields"]["subject"] = "NCBITaxon:42"
    registration["packet_binding"] = deepcopy(packet)
    registration["entity"] = sidecar["descriptor"]["entity"] = "NCBITaxon:42"
    registration["source"]["sha256"] = sidecar["descriptor"]["input_sha256"] = sha(raw)
    registration["source"]["format"] = sidecar["descriptor"]["format"] = "ncbi_taxonomy_xml"
    version = {"kind": "content_snapshot", "value": sha(raw)}
    registration["source"]["version"] = sidecar["descriptor"]["version"] = version
    registration["version_role"] = sidecar["version_role"] = "inspected_content_snapshot"
    registration["allowed_facts"] = sidecar["descriptor"]["facts"] = [{"field": "tax_id", "expected": "NCBITaxon:42"}]
    assert run(raw, registration, packet, sidecar)["version"] == version


def test_registration_digest_is_supplied_independently_not_taken_from_sidecar():
    raw, registration, packet, sidecar = example()
    original = encoded(registration)
    registration["source"]["reference"] = "https://example.invalid/changed"
    changed = encoded(registration)
    sidecar["registration_sha256"] = sha(changed)
    with pytest.raises(AuthorityBindingError, match="Registration bytes changed"):
        bind_authority_proof_candidate(raw, changed, sha(original), packet, sidecar)


def test_duplicate_registration_key_refused_even_with_matching_raw_hash():
    raw, registration, packet, sidecar = example()
    data = encoded(registration)
    data = b'{"status":"PROPOSED_UNREGISTERED",' + data[1:]
    sidecar["registration_sha256"] = sha(data)
    with pytest.raises(AuthorityBindingError, match="Duplicate registration key"):
        bind_authority_proof_candidate(raw, data, sha(data), packet, sidecar)


def test_source_drift_refused_even_when_selected_facts_unchanged():
    raw, registration, packet, sidecar = example()
    with pytest.raises(AuthorityBindingError, match="source bytes changed"):
        run(raw + b"\n", registration, packet, sidecar)


@pytest.mark.parametrize("source_role", ["packet", "packet_input", "embedded_source_text"])
def test_original_source_copy_cannot_become_authority_under_new_wrapper(source_role):
    raw, registration, packet, sidecar = example()
    for item in packet["source_instances"]:
        if item["role"] == source_role:
            item["sha256"] = sha(raw)
        else:
            item["sha256"] = sha(("distinct wrapper " + item["role"]).encode())
    registration["packet_binding"] = deepcopy(packet)
    with pytest.raises(AuthorityBindingError, match="Copied source-instance"):
        run(raw, registration, packet, sidecar)


def test_equal_content_copies_keep_distinct_locators():
    raw, registration, packet, sidecar = example()
    copy = deepcopy(packet["source_instances"][1])
    copy["locator"] = "second-original-copy.json"
    packet["source_instances"].append(copy)
    registration["packet_binding"] = deepcopy(packet)
    assert run(raw, registration, packet, sidecar)["status"] == "CANDIDATE_BINDING_REPLAY_ONLY"
    assert len(packet["source_instances"]) == 4


@pytest.mark.parametrize("role", ["packet", "packet_input", "embedded_source_text"])
def test_missing_source_instance_closure_role_refused(role):
    raw, registration, packet, sidecar = example()
    packet["source_instances"] = [p for p in packet["source_instances"] if p["role"] != role]
    registration["packet_binding"] = deepcopy(packet)
    with pytest.raises(AuthorityBindingError, match="source-instance closure"):
        run(raw, registration, packet, sidecar)


def test_caller_derived_closure_cannot_be_overridden_by_registration():
    raw, registration, packet, sidecar = example()
    registration["packet_binding"]["source_instances"][2]["sha256"] = sha(b"different body")
    with pytest.raises(AuthorityBindingError, match="Packet role/source-instance"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("role", ["source_instance", "same_source", True])
def test_independence_cannot_be_claimed_by_boolean_or_wrong_role(role):
    raw, registration, packet, sidecar = example()
    registration["independence"]["role"] = role
    with pytest.raises(AuthorityBindingError, match="not independent authority"):
        run(raw, registration, packet, sidecar)


def test_registered_entity_must_equal_original_role_id():
    raw, registration, packet, sidecar = example()
    registration["original_role"] = sidecar["original_role"] = "object"
    registration["original_field"] = sidecar["original_field"] = "object"
    with pytest.raises(AuthorityBindingError, match="exact original role"):
        run(raw, registration, packet, sidecar)


def test_descriptor_entity_cannot_select_other_record_than_registration():
    raw, registration, packet, sidecar = example()
    sidecar["descriptor"]["entity"] = "TEST:99"
    with pytest.raises(AuthorityBindingError, match="descriptor differs"):
        run(raw, registration, packet, sidecar)


def test_wrong_embedded_version_refused_after_registration_consistency_checks():
    raw, registration, packet, sidecar = example()
    registration["source"]["version"]["value"] = "fixture/2"
    sidecar["descriptor"]["version"]["value"] = "fixture/2"
    with pytest.raises(AuthorityBindingError, match="version changed"):
        run(raw, registration, packet, sidecar)


def test_original_generating_version_is_never_inferred():
    raw, registration, packet, sidecar = example()
    registration["original_generating_version"] = "fixture/1"
    with pytest.raises(AuthorityBindingError, match="cannot establish original"):
        run(raw, registration, packet, sidecar)


def test_snapshot_cannot_be_relabeled_release():
    raw, registration, packet, sidecar = example()
    registration["version_role"] = sidecar["version_role"] = "inspected_content_snapshot"
    with pytest.raises(AuthorityBindingError, match="version role"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("coverage", [True, "COMPLETE", "PARENT_IS_DEFINITION"])
def test_id_and_parent_matches_cannot_establish_definition_coverage(coverage):
    raw, registration, packet, sidecar = example()
    registration["definition_coverage"] = sidecar["definition_coverage"] = coverage
    with pytest.raises(AuthorityBindingError, match="Definition coverage is unsupported"):
        run(raw, registration, packet, sidecar)


def test_definition_witness_role_requires_another_registered_representation():
    raw, registration, packet, sidecar = example()
    registration["witness_role"] = sidecar["witness_role"] = "definition"
    with pytest.raises(AuthorityBindingError, match="Unsupported witness role"):
        run(raw, registration, packet, sidecar)


def test_relation_statement_cannot_bind_subject_slot():
    raw, registration, packet, sidecar = example()
    registration["witness_role"] = sidecar["witness_role"] = "relation_statement"
    with pytest.raises(AuthorityBindingError, match="original predicate"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("field,value", [
    ("profile", "edgemech-occurrence-review/v1"),
    ("kind", "jats"), ("kind", "europepmc_abstract"),
    ("evidence_kind", "primary_source"),
])
def test_no_old_profile_conversion_or_paper_relabel(field, value):
    raw, registration, packet, sidecar = example()
    sidecar[field] = value
    with pytest.raises(AuthorityBindingError, match="no paper or v1 conversion"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("axes", [["literature"], ["source_fidelity"], [], ["claim", "claim"], [True]])
def test_authority_axis_boundary(axes):
    raw, registration, packet, sidecar = example()
    sidecar["axes"] = axes
    with pytest.raises(AuthorityBindingError, match="cannot establish literature"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("field,value", [("scope", "complete"), ("support", "APPROVED"), ("scope", [])])
def test_support_scope_enums_are_not_scientific_approval(field, value):
    raw, registration, packet, sidecar = example()
    sidecar[field] = value
    with pytest.raises(AuthorityBindingError, match="scope/support"):
        run(raw, registration, packet, sidecar)


def test_exact_registered_facts_required_not_an_unreviewed_extra():
    raw, registration, packet, sidecar = example()
    sidecar["descriptor"]["facts"].append({"field": "is_obsolete", "expected": False})
    with pytest.raises(AuthorityBindingError, match="descriptor differs"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("field,value", [("author_id", "other"), ("authorship", "copied"),
                                         ("text", "Changed explanation.")])
def test_authored_explanation_is_bound_without_claiming_authorship_authentication(field, value):
    raw, registration, packet, sidecar = example()
    sidecar["explanation"][field] = value
    with pytest.raises(AuthorityBindingError, match="explanation"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("field", ["source_identity", "reference", "registration_id", "occurrence_id"])
def test_identity_envelope_cannot_drift(field):
    raw, registration, packet, sidecar = example()
    sidecar[field] = "different"
    with pytest.raises(AuthorityBindingError, match="binding mismatch|identity/reference mismatch"):
        run(raw, registration, packet, sidecar)


def test_unrecognized_extension_cannot_smuggle_native_admission():
    raw, registration, packet, sidecar = example()
    sidecar["native_profile_admitted"] = True
    with pytest.raises(AuthorityBindingError, match="sidecar fields"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("original_field", ["predicate", "relation"])
def test_predicate_and_relation_keep_distinct_exact_ids_and_shared_semantic_role(original_field):
    raw, registration, packet, sidecar = example()
    entity = packet["original_fields"][original_field]
    raw = f"format-version: 1.2\ndata-version: fixture/1\n[Term]\nid: {entity}\n".encode()
    registration["source"]["sha256"] = sidecar["descriptor"]["input_sha256"] = sha(raw)
    registration["original_field"] = sidecar["original_field"] = original_field
    registration["original_role"] = sidecar["original_role"] = "predicate"
    registration["witness_role"] = sidecar["witness_role"] = "relation_statement"
    registration["entity"] = sidecar["descriptor"]["entity"] = entity
    registration["allowed_facts"] = sidecar["descriptor"]["facts"] = [{"field": "id", "expected": entity}]
    result = run(raw, registration, packet, sidecar)
    assert result["entity"] == entity
    assert result["original_field"] == original_field and result["original_role"] == "predicate"
    assert result["original_fields"] == packet["original_fields"]
    assert result["original_fields"]["predicate"] != result["original_fields"]["relation"]


@pytest.mark.parametrize("selected_field,wrong_field", [("predicate", "relation"), ("relation", "predicate")])
def test_swapped_predicate_relation_id_refused(selected_field, wrong_field):
    raw, registration, packet, sidecar = example()
    registration["original_field"] = sidecar["original_field"] = selected_field
    registration["original_role"] = sidecar["original_role"] = "predicate"
    registration["entity"] = sidecar["descriptor"]["entity"] = packet["original_fields"][wrong_field]
    with pytest.raises(AuthorityBindingError, match="exact original role identifier"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("field", ["relation_or_predicate", "curated_predicate", True])
def test_unsupported_original_field_refused(field):
    raw, registration, packet, sidecar = example()
    registration["original_field"] = sidecar["original_field"] = field
    with pytest.raises(AuthorityBindingError, match="Unsupported original assertion field"):
        run(raw, registration, packet, sidecar)


@pytest.mark.parametrize("field,role", [("subject", "predicate"), ("relation", "object"), ("object", "subject")])
def test_original_field_and_semantic_role_must_agree(field, role):
    raw, registration, packet, sidecar = example()
    registration["original_field"] = sidecar["original_field"] = field
    registration["original_role"] = sidecar["original_role"] = role
    with pytest.raises(AuthorityBindingError, match="field does not match its semantic role"):
        run(raw, registration, packet, sidecar)


def test_whole_original_field_map_remains_pinned_even_when_another_field_is_selected():
    raw, registration, packet, sidecar = example()
    packet["original_fields"]["relation"] = "RO:0000002"
    with pytest.raises(AuthorityBindingError, match="Packet role/source-instance binding differs"):
        run(raw, registration, packet, sidecar)
