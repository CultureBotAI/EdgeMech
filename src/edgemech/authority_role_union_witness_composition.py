"""Prospective explicit union role witness composition; issues220/228/267,2026-12-01.

Replays the explicit typed-union binder against actual original/source/bridge bytes, then
compares separately pinned evidence-use and shared qualification records.
No source acquisition, caller-directed imports, canonical writes or admission.
"""
from __future__ import annotations

from copy import deepcopy
from importlib.resources import files
from pathlib import Path

from kg_microbe_governance.artifacts.scripts import (
    authority_role_union_witness_qualification as qualification,
)

from . import authority_role_union_definition_candidate as role
from . import authority_witness_composition as original

PROFILE = "edgemech-authority-role-union-composition/v1-candidate"
USE_PROFILE = "edgemech-authority-role-union-evidence-use/v1-candidate"
RUNTIME_PROFILE = "edgemech-authority-role-union-implementation/v1-candidate"
CONTEXT_PROFILE = "edgemech-authority-role-union-context/v1-candidate"
FORMAT = "rdfxml_role_definition_union_context/v1-candidate"
SCHEMA_RESOURCE = "artifacts/schema/authority_role_union_witness_qualification.yaml"
USE_FIELDS = {"profile", "evidence_id", "role_binding_sha256", "role_replay_sha256", "original_field",
              "original_id", "source_entity", "definition_source_sha256", "bridge_source_sha256",
              "reference", "locator", "axes", "scope", "scope_rationale", "inspected_extent", "support",
              "explanation_sha256"}


class RoleCompositionError(original.CompositionError):
    """Exact actual role replay, evidence use or separately trusted policy differs."""


def require(value, message):
    if not value:
        raise RoleCompositionError(message)


def canonical(value):
    return original._canonical(value)


def digest(raw):
    return original._digest(raw)


def runtime_manifest():
    """Fixed disk/resource hashes and version observations, not process attestation.

The shared role implementation must actually be available. No old-schema
fallback or local qualification substitute is used. Expected pins come from an
independent caller; this observation never approves its own current source.
"""
    prior = original.runtime_manifest()
    components = dict(prior["components"])
    modules = {"role_composition": Path(__file__), "role_definition_replay": Path(role.__file__),
               "role_union_definition_parser": Path(role.legacy.__file__),
               "shared_role_qualification": Path(qualification.__file__)}
    schema = files("kg_microbe_governance").joinpath(SCHEMA_RESOURCE)
    require(isinstance(schema, Path), "Role schema needs separately qualified filesystem resource reader")
    modules["shared_role_qualification_schema"] = schema
    for name, path in modules.items():
        components[name] = digest(original._implementation_bytes(path))
    return {"profile": RUNTIME_PROFILE, "components": components,
            "dependencies": deepcopy(prior["dependencies"]), "interpreter": deepcopy(prior["interpreter"])}


def check_runtime_binding(expected_runtime, expected_runtime_sha256):
    original._hash(expected_runtime_sha256, "role implementation manifest")
    require(type(expected_runtime) is dict, "Expected independent role runtime mapping")
    expected = canonical(expected_runtime)
    require(digest(expected) == expected_runtime_sha256, "Role runtime digest differs")
    observed = runtime_manifest()
    require(canonical(observed) == expected, "Actual role implementation differs from expected pins")
    return observed


def _evidence_use(raw, expected, replay, reviewed, definition_raw, bridge_raw):
    value = role.document(raw, expected)
    role.closed(value, USE_FIELDS, "role evidence-use registration")
    require(value["profile"] == USE_PROFILE, "Wrong prospective role evidence-use profile")
    require(value["evidence_id"] == replay["evidence_id"]
            and value["role_binding_sha256"] == replay["binding_sha256"]
            and value["role_replay_sha256"] == digest(canonical(replay)),
            "Evidence use differs from actual role replay/binding")
    for key in ("original_field", "original_id", "source_entity"):
        require(value[key] == replay[key], "Evidence-use original field/entity differs")
    require(value["definition_source_sha256"] == digest(definition_raw)
            and value["bridge_source_sha256"] == digest(bridge_raw), "Evidence-use source hashes differ")
    require(value["reference"] == reviewed["source"]["reference"], "Evidence-use source reference differs")
    explanation = replay["declared_explanation"]
    require(value["explanation_sha256"] == digest(explanation["text"].encode()),
            "Evidence-use authored explanation differs")
    for key in ("locator", "scope_rationale", "inspected_extent"):
        role.text(value[key], "evidence-use " + key)
    require(type(value["axes"]) is list and value["axes"]
            and all(type(axis) is str and axis in {"relation", "claim"} for axis in value["axes"])
            and len(value["axes"]) == len(set(value["axes"])), "Role evidence has unsupported or duplicate axes")
    require(type(value["scope"]) is str and value["scope"] in {"exact", "partial", "context"}, "Invalid role evidence scope")
    require(type(value["support"]) is str and value["support"] in {"supports", "refutes", "partial", "context_only", "unknown"},
            "Invalid authored role support")
    require(value["scope"] != "context" or value["support"] in {"context_only", "unknown"},
            "Context role evidence cannot assert exact support/refutation")
    return value


def prepare_role_witness(
    *, packet_raw, packet_path, packet_sha256, input_bytes,
    definition_source_raw, bridge_raw, role_binding_raw, role_binding_sha256,
    role_policy_raw, role_policy_sha256, explanation, evidence_use_raw, evidence_use_sha256,
    expected_runtime, expected_runtime_sha256,
):
    """Derive exact shared binding; no submitted replay/closure is an actual fact."""
    runtime = check_runtime_binding(expected_runtime, expected_runtime_sha256)
    try:
        replay = role.bind_role_definition_candidate(
            packet_raw=packet_raw, packet_path=packet_path, packet_sha256=packet_sha256,
            input_bytes=dict(input_bytes), source_raw=definition_source_raw, bridge_raw=bridge_raw,
            binding_raw=role_binding_raw, binding_sha256=role_binding_sha256,
            policy_raw=role_policy_raw, policy_sha256=role_policy_sha256, explanation=deepcopy(explanation))
        reviewed = role.document(role_binding_raw, role_binding_sha256)
        use = _evidence_use(evidence_use_raw, evidence_use_sha256, replay, reviewed,
                            definition_source_raw, bridge_raw)
    except role.RoleDefinitionError as error:
        raise RoleCompositionError("Actual role replay refused: " + str(error)) from error
    definition_replay, bridge_replay = replay["definition_replay"], replay["bridge_replay"]
    require(set(replay["replayed_capabilities"]) == {"identifier_bridge", "definition_context"},
            "Role composition requires both explicit bridge and definition-context capabilities")
    # Neither the original field nor the source IRI is derived by prefix expansion.
    # Bridge/source identity metadata are already independently pinned by role201;
    # their authority and independence still need the separate shared registration.
    selected_facts = {"original_field": replay["original_field"], "original_role": replay["original_role"],
                      "original_id": replay["original_id"], "source_entity": replay["source_entity"],
                      "bridge_replay": deepcopy(bridge_replay), "ontology_iri": definition_replay["ontology_iri"],
                      "version_iri": definition_replay["version_iri"]}
    context = {"profile": CONTEXT_PROFILE, "extent": "COMPLETE_TYPED_UNION_ROLE_REPLAY_AND_EXPLICIT_EVIDENCE_USE",
               "role_replay": deepcopy(replay), "evidence_use": deepcopy(use),
               "role_binding_sha256": role_binding_sha256, "role_policy_sha256": role_policy_sha256,
               "evidence_use_sha256": evidence_use_sha256}
    bridge = {"identity": bridge_replay["identity"], "reference": reviewed["bridge"]["reference"],
              "sha256": digest(bridge_raw), "version": bridge_replay["version"], "namespace": bridge_replay["namespace"],
              "original_id": replay["original_id"], "source_entity": replay["source_entity"],
              "entry_locator": deepcopy(bridge_replay["locator"]), "replay_sha256": digest(canonical(bridge_replay))}
    binding = {
        "packet_binding": deepcopy(replay["packet_binding"]), "original_field": replay["original_field"],
        "entity": replay["original_id"],
        "source": {"identity": reviewed["source"]["identity"], "reference": reviewed["source"]["reference"],
                   "sha256": digest(definition_source_raw), "format": FORMAT,
                   "version": {"kind": "embedded", "value": definition_replay["version_iri"]},
                   "version_role": "inspected_retained_release", "original_generating_version": "NOT_ESTABLISHED"},
        "role_definition": {"source_entity": replay["source_entity"], "ontology_iri": definition_replay["ontology_iri"],
                            "definition_locator": {"property_iri": definition_replay["definition"]["property_iri"],
                                                   "field_iri": definition_replay["definition"]["field_iri"]},
                            "extent": definition_replay["extent"], "bridge": bridge,
                            "definition_profile": definition_replay["profile"],
                            "direct_restrictive_expressions": deepcopy(definition_replay["direct_restrictive_expressions"])},
        "replay": {"implementation_sha256": expected_runtime_sha256, "facts_sha256": digest(canonical(selected_facts)),
                   "definition_sha256": digest(canonical(definition_replay)), "context_sha256": digest(canonical(context))},
        "explanation": {"author_id": explanation["author_id"], "authorship": explanation["authorship"],
                        "text_sha256": digest(explanation["text"].encode())},
    }
    check_runtime_binding(runtime, expected_runtime_sha256)
    return {"profile": PROFILE, "status": "ROLE_QUALIFICATION_BINDING_PREPARED_UNREGISTERED",
            "binding": binding, "candidate_replay": replay, "evidence_use": use, "selected_facts": selected_facts,
            "context": context, "runtime": runtime, "runtime_sha256": expected_runtime_sha256,
            "verified_quotes": 0, "native_profile_admitted": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0}


def compose_role_witness(
    *, qualification_registration_raw, qualification_registration_sha256,
    policy_raw, expected_policy_sha256, **preparation_inputs,
):
    """Actual replay plus separately trusted role qualification, never admission."""
    prepared = prepare_role_witness(**preparation_inputs)
    try:
        checked = qualification.validate_role_authority_qualification(
            qualification_registration_raw, policy_raw,
            expected_registration_sha256=qualification_registration_sha256,
            expected_policy_sha256=expected_policy_sha256, binding=prepared["binding"])
    except qualification.QualificationError as error:
        raise RoleCompositionError("Scoped role qualification refused: " + str(error)) from error
    use = prepared["evidence_use"]
    rank = {"context": 0, "partial": 1, "exact": 2}
    for item in checked["eligible_coverage"] + checked["context_coverage"]:
        require(item["axis"] in use["axes"] and rank[item["scope"]] <= rank[use["scope"]],
                "Role qualification broadens authored axes/scope")
    check_runtime_binding(prepared["runtime"], prepared["runtime_sha256"])
    return {**prepared, "status": "COMPOSED_ROLE_REPLAY_AND_QUALIFICATION_ONLY", "qualification": checked,
            "complete_source_report": False, "quotation_or_license_disposition": "UNCHANGED_EXTERNAL_OBLIGATIONS",
            "native_profile_admitted": False, "scientific_approval": False, "calibration_credit": 0, "production_credit": 0}
