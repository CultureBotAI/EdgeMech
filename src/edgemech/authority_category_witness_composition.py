"""Prospective Biolink category composition; issues220/228/267,2026-12-01.

Reconstruct the original packet, replay explicit prefix-bound category sources,
then check independently pinned qualification. A category is never an endpoint
identifier or definition. No acquisition, canonical write or native admission.
"""
from __future__ import annotations

import json
from copy import deepcopy
from importlib.resources import files
from pathlib import Path

from kg_microbe_governance.artifacts.scripts import (
    authority_category_witness_qualification as qualification,
)

from . import authority_definition_candidate as definition
from . import authority_fact_candidate as fact
from . import authority_source_binding as closure
from . import authority_witness_composition as original

PROFILE = "edgemech-biolink-category-composition/v0-candidate"
REGISTRATION_PROFILE = "edgemech-biolink-category-binding/v0-candidate"
REPLAY_PROFILE = "edgemech-biolink-category-replay/v0-candidate"
USE_PROFILE = "edgemech-biolink-category-evidence-use/v0-candidate"
RUNTIME_PROFILE = "edgemech-biolink-category-implementation/v0-candidate"
CONTEXT_PROFILE = "edgemech-biolink-category-context/v0-candidate"
FORMAT = "biolink_prefix_category_definition"
POINTER = "/original_assertion/object_category"
RELATIONSHIP = "DECLARED_CATEGORY_NOT_ENDPOINT_IDENTITY"
SCHEMA_RESOURCE = "artifacts/schema/authority_category_witness_qualification.yaml"
REGISTRATION_FIELDS = {
    "profile", "registration_id", "status", "evidence_id", "packet_binding",
    "original_field", "entity", "category_reference", "source", "fact_descriptor",
    "definition_descriptor", "prefix_context_sha256", "prefix_maps",
    "expected_fact_replay", "expected_definition_replay", "explanation_sha256",
}
USE_FIELDS = {
    "profile", "evidence_id", "binding_registration_sha256", "category_replay_sha256",
    "original_field", "original_id", "category_reference", "prefix_context_sha256",
    "source_sha256", "reference", "locator", "axes", "scope", "scope_rationale",
    "inspected_extent", "support", "explanation_sha256",
}


class CategoryCompositionError(original.CompositionError):
    """Actual category replay, original binding or independent qualification differs."""


def require(value, message):
    if not value:
        raise CategoryCompositionError(message)


def canonical(value):
    return original._canonical(value)


def digest(raw):
    return original._digest(raw)


def closed(value, names, label):
    require(type(value) is dict and set(value) == set(names), "Invalid closed " + label)


def text(value, label):
    require(type(value) is str and 0 < len(value) <= 65536 and bool(value.strip()),
            "Expected explicit " + label)
    return value


def document(raw, expected, label):
    original._hash(expected, label)
    require(type(raw) is bytes and 0 < len(raw) <= fact.MAX_BYTES
            and digest(raw) == expected, label + " bytes differ")
    try:
        result = json.loads(raw, object_pairs_hook=original.predecessor._unique,
                            parse_constant=original.predecessor._nonfinite)
        canonical(result)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise CategoryCompositionError("Malformed " + label) from error
    return result


def runtime_manifest():
    """Fixed disk/resource/version observation, never process attestation or trust."""
    prior = original.runtime_manifest()
    components = dict(prior["components"])
    modules = {"category_composition": Path(__file__),
               "shared_category_qualification": Path(qualification.__file__)}
    schema = files("kg_microbe_governance").joinpath(SCHEMA_RESOURCE)
    require(isinstance(schema, Path), "Category schema requires qualified filesystem reader")
    modules["shared_category_qualification_schema"] = schema
    for name, path in modules.items():
        components[name] = digest(original._implementation_bytes(path))
    return {"profile": RUNTIME_PROFILE, "components": components,
            "dependencies": deepcopy(prior["dependencies"]),
            "interpreter": deepcopy(prior["interpreter"])}


def check_runtime_binding(expected_runtime, expected_runtime_sha256):
    original._hash(expected_runtime_sha256, "category runtime")
    require(type(expected_runtime) is dict
            and digest(canonical(expected_runtime)) == expected_runtime_sha256,
            "Expected category runtime digest differs")
    actual = runtime_manifest()
    require(canonical(actual) == canonical(expected_runtime),
            "Actual category implementation differs from independent pins")
    return actual


def _category(packet_raw, packet_binding):
    # Caller must first reconstruct the entire exact packet from original inputs.
    packet = json.loads(packet_raw, object_pairs_hook=original.predecessor._unique,
                        parse_constant=original.predecessor._nonfinite)
    value = packet["original_assertion"].get("object_category")
    text(value, "original object category")
    require(value != packet_binding["original_fields"]["object"],
            "Category reference cannot replace the original object")
    return {"packet_pointer": POINTER, "original_category": value,
            "source_entity": value, "relationship": RELATIONSHIP}


def _explanation(explanation):
    closed(explanation, {"author_id", "authorship", "text"}, "authored explanation")
    text(explanation["author_id"], "explanation author")
    text(explanation["text"], "explanation text")
    require(explanation["authorship"] == "independently_authored_declared",
            "Explanation requires independently authored declaration")
    return deepcopy(explanation)


def _use(raw, expected, replay, source_raw):
    use = document(raw, expected, "category evidence-use")
    closed(use, USE_FIELDS, "category evidence-use")
    require(use["profile"] == USE_PROFILE
            and use["evidence_id"] == replay["evidence_id"]
            and use["binding_registration_sha256"] == replay["binding_registration_sha256"]
            and use["category_replay_sha256"] == digest(canonical(replay)),
            "Evidence use differs from actual category replay")
    require(use["original_field"] == "object" and use["original_id"] == replay["entity"]
            and canonical(use["category_reference"]) == canonical(replay["category_reference"]),
            "Evidence use substitutes original object or category")
    require(use["source_sha256"] == digest(source_raw)
            and use["prefix_context_sha256"] == replay["prefix_context"]["manifest_sha256"],
            "Evidence-use source/context differs")
    require(use["reference"] == replay["source"]["reference"]
            and use["explanation_sha256"] == digest(replay["explanation"]["text"].encode()),
            "Evidence-use source reference or explanation differs")
    require(use["axes"] == ["object_node"], "Category use is object-node only")
    for key in ("locator", "scope_rationale", "inspected_extent"):
        text(use[key], key)
    require(type(use["scope"]) is str and use["scope"] in {"exact", "partial", "context"},
            "Invalid category scope")
    require(type(use["support"]) is str and use["support"] in {
        "supports", "refutes", "partial", "context_only", "unknown"}, "Invalid category support")
    require(use["scope"] != "context" or use["support"] in {"context_only", "unknown"},
            "Context category cannot claim exact support/refutation")
    return use


def prepare_biolink_category_witness(
    *, packet_raw, packet_path, packet_sha256, input_bytes, authority_raw,
    fact_descriptor, definition_descriptor, prefix_context_raw,
    expected_prefix_context_sha256, prefix_map_bytes,
    binding_registration_raw, expected_binding_registration_sha256,
    evidence_use_raw, expected_evidence_use_sha256, explanation,
    expected_runtime, expected_runtime_sha256,
):
    """Derive the actual separate category binding; submitted replays are comparisons."""
    runtime = check_runtime_binding(expected_runtime, expected_runtime_sha256)
    require(type(input_bytes) is dict and type(prefix_map_bytes) is tuple,
            "Explicit original input mapping and ordered map tuple required")
    try:
        original_inputs = dict(input_bytes)
        packet_binding = closure.derive_source_binding(
            packet_raw, packet_path=packet_path, packet_sha256=packet_sha256,
            input_bytes=original_inputs)
        category = _category(packet_raw, packet_binding)
        for payload in (authority_raw, *prefix_map_bytes):
            closure.reject_original_source_copy(
                payload, packet_raw=packet_raw, packet_path=packet_path,
                packet_sha256=packet_sha256, input_bytes=original_inputs)
        reviewed = document(binding_registration_raw, expected_binding_registration_sha256,
                            "category binding registration")
        closed(reviewed, REGISTRATION_FIELDS, "category binding registration")
        require(reviewed["profile"] == REGISTRATION_PROFILE
                and reviewed["status"] == "PROPOSED_UNREGISTERED",
                "Wrong prospective category binding profile/status")
        text(reviewed["registration_id"], "category registration ID")
        text(reviewed["evidence_id"], "category evidence ID")
        require(canonical(reviewed["packet_binding"]) == canonical(packet_binding)
                and reviewed["original_field"] == "object"
                and reviewed["entity"] == packet_binding["original_fields"]["object"]
                and canonical(reviewed["category_reference"]) == canonical(category),
                "Registration changes original object/category binding")
        for actual, key in ((fact_descriptor, "fact_descriptor"),
                            (definition_descriptor, "definition_descriptor")):
            require(canonical(actual) == canonical(reviewed[key]),
                    "Caller descriptor differs from reviewed registration")
            require(actual.get("entity") == category["source_entity"],
                    "Category descriptor selects another entity")
        require(definition_descriptor.get("selector", {}).get("collection") == "classes",
                "Category definition must select a class, not a slot")
        kwargs = {"prefix_context_raw": prefix_context_raw,
                  "expected_prefix_context_sha256": expected_prefix_context_sha256,
                  "prefix_map_bytes": prefix_map_bytes}
        fact_replay = fact.replay_biolink_prefix_candidate(authority_raw, fact_descriptor, **kwargs)
        definition_replay = definition.extract_biolink_prefix_definition(
            authority_raw, definition_descriptor, **kwargs)
        require(canonical(fact_replay["prefix_context"]) == canonical(definition_replay["prefix_context"]),
                "Fact and definition prefix contexts differ")
        require(canonical(fact_replay) == canonical(reviewed["expected_fact_replay"])
                and canonical(definition_replay) == canonical(reviewed["expected_definition_replay"]),
                "Actual complete category replay differs from reviewed expectation")
        prefix = fact_replay["prefix_context"]
        require(reviewed["prefix_context_sha256"] == expected_prefix_context_sha256
                and canonical(reviewed["prefix_maps"]) == canonical(prefix["manifest"]["maps"]),
                "Reviewed prefix manifest/order differs")
        explanation = _explanation(explanation)
        require(reviewed["explanation_sha256"] == digest(explanation["text"].encode()),
                "Reviewed explanation differs")
        source = reviewed["source"]
        closed(source, {"identity", "reference", "sha256", "format", "version",
                        "version_role", "original_generating_version"}, "category source")
        text(source["identity"], "source identity")
        text(source["reference"], "source reference")
        require(source["sha256"] == digest(authority_raw) and source["format"] == FORMAT
                and canonical(source["version"]) == canonical(fact_replay["version"])
                and canonical(source["version"]) == canonical(definition_replay["version"])
                and source["version_role"] == "inspected_retained_release"
                and source["original_generating_version"] == "NOT_ESTABLISHED",
                "Category source/version role differs")
    except (closure.CurationError, fact.FactReplayError, definition.DefinitionReplayError,
            KeyError, TypeError, UnicodeError, RecursionError) as error:
        raise CategoryCompositionError("Actual category preparation refused: " + str(error)) from error
    replay = {
        "profile": REPLAY_PROFILE, "binding_registration_sha256": expected_binding_registration_sha256,
        "evidence_id": reviewed["evidence_id"], "packet_binding": packet_binding,
        "original_field": "object", "entity": reviewed["entity"], "category_reference": category,
        "source": deepcopy(source), "fact_descriptor": deepcopy(fact_descriptor),
        "definition_descriptor": deepcopy(definition_descriptor), "fact_replay": fact_replay,
        "category_definition_replay": definition_replay, "prefix_context": prefix,
        "explanation": explanation,
    }
    use = _use(evidence_use_raw, expected_evidence_use_sha256, replay, authority_raw)
    context = {"profile": CONTEXT_PROFILE, "extent": "COMPLETE_CATEGORY_REPLAY_AND_EVIDENCE_USE",
               "category_replay": replay, "evidence_use": use,
               "evidence_use_sha256": expected_evidence_use_sha256}
    binding = {
        "packet_binding": deepcopy(packet_binding), "original_field": "object", "entity": reviewed["entity"],
        "source": deepcopy(source), "category_reference": deepcopy(category),
        "prefix_context": {"manifest_sha256": expected_prefix_context_sha256,
                           "manifest_profile": prefix["manifest"]["profile"],
                           "prefix_policy": prefix["manifest"]["policy"],
                           "maps": deepcopy(prefix["manifest"]["maps"]),
                           "result_sha256": digest(canonical(prefix))},
        "replay": {"implementation_sha256": expected_runtime_sha256,
                   "category_facts_sha256": digest(canonical(fact_replay)),
                   "category_definition_sha256": digest(canonical(definition_replay)),
                   "context_sha256": digest(canonical(context))},
        "explanation": {"author_id": explanation["author_id"], "authorship": explanation["authorship"],
                        "text_sha256": digest(explanation["text"].encode())},
    }
    check_runtime_binding(runtime, expected_runtime_sha256)
    return {"profile": PROFILE, "status": "CATEGORY_BINDING_PREPARED_UNREGISTERED",
            "binding": binding, "candidate_replay": replay, "evidence_use": use, "context": context,
            "runtime": runtime, "runtime_sha256": expected_runtime_sha256,
            "verified_quotes": 0, "endpoint_identity_capability": False,
            "endpoint_definition_capability": False, "complete_source_report": False,
            "native_profile_admitted": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0}


def compose_biolink_category_witness(
    *, qualification_registration_raw, qualification_registration_sha256,
    policy_raw, expected_policy_sha256, endpoint_composition_inputs=None, **preparation_inputs,
):
    """Prepare actual category and optional actual endpoint; check separate qualification."""
    prepared = prepare_biolink_category_witness(**preparation_inputs)
    endpoint = None
    if endpoint_composition_inputs is not None:
        require(type(endpoint_composition_inputs) is dict, "Expected explicit endpoint composition inputs")
        endpoint = original.compose_authority_witness(**endpoint_composition_inputs)
        require(canonical(endpoint["binding"]["packet_binding"])
                == canonical(prepared["binding"]["packet_binding"])
                and endpoint["binding"]["original_field"] == "object"
                and endpoint["binding"]["entity"] == prepared["binding"]["entity"],
                "Endpoint witness differs from actual original object/closure")
    try:
        checked = qualification.validate_category_authority_qualification(
            qualification_registration_raw, policy_raw,
            expected_registration_sha256=qualification_registration_sha256,
            expected_policy_sha256=expected_policy_sha256, binding=prepared["binding"],
            endpoint_binding=None if endpoint is None else endpoint["binding"],
            endpoint_qualification=None if endpoint is None else endpoint["qualification"])
    except qualification.QualificationError as error:
        raise CategoryCompositionError("Category qualification refused: " + str(error)) from error
    use = prepared["evidence_use"]
    rank = {"context": 0, "partial": 1, "exact": 2}
    for item in checked["eligible_coverage"] + checked["context_coverage"]:
        require(item["axis"] == "object_node" and item["purpose"] == "modeling"
                and item["dimension"] == "category_fit" and item["original_field"] == "object",
                "Category qualification broadens capability")
        require(item["axis"] in use["axes"] and rank[item["scope"]] <= rank[use["scope"]],
                "Category qualification broadens authored scope")
        require(item["support"] == use["support"],
                "Category qualification changes authored support")
    check_runtime_binding(prepared["runtime"], prepared["runtime_sha256"])
    return {**prepared, "status": "COMPOSED_CATEGORY_QUALIFICATION_ONLY", "qualification": checked,
            "endpoint_witness": endpoint, "quotation_or_license_disposition": "UNCHANGED_EXTERNAL_OBLIGATIONS"}

