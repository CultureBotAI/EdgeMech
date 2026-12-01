"""Synthetic category/endpoint boundary controls; issues220/228/267,2026-12-01.

No retained scientific inputs, acquisition or native admission. Fixture records
declare synthetic review receipts; they are not real scientific qualifications.
"""
from __future__ import annotations

import json
from copy import deepcopy

import pytest
import test_authority_witness_composition as endpoint_factory

from edgemech import authority_category_witness_composition as module
from edgemech import authority_definition_candidate as definition
from edgemech import authority_fact_candidate as fact
from edgemech import authority_source_binding as closure
from edgemech import authority_witness_composition as original

encode, sha = module.canonical, module.digest
SCOPE = "Original assertion in fixture context"
EXPLANATION = "The synthetic category describes processes; endpoint meaning requires a separate comparison."


def category_inputs(original_inputs=None, *, scope="exact", support="supports", evidence_id="category"):
    originals = deepcopy(original_inputs or endpoint_factory.original_inputs())
    packet_binding = closure.derive_source_binding(**originals)
    model = {"version": "fixture-category/1", "default_prefix": "biolink",
             "default_curi_maps": ["obo_context", "monarch_context"],
             "prefixes": {"biolink": "https://w3id.org/biolink/vocab/"},
             "classes": {
                 "biological process": {"is_a": "process", "mixins": ["taxon scoped"],
                                        "description": "A synthetic biological process.",
                                        "comments": ["A selected condition must remain."]},
                 "process": {"description": "A synthetic process parent."},
                 "taxon scoped": {"mixin": True, "description": "A synthetic taxon restriction."}},
             "slots": {"type": {"slot_uri": "rdf:type"}}}
    raw = encode(model)
    maps = (encode({"@context": {"rdf": "https://example.invalid/rdf/", "unused": "ftp://example.invalid/"}}),
            encode({"@context": {"rdf": "https://example.invalid/later/", "": "https://example.invalid/default/"}}))
    version = {"kind": "embedded", "value": model["version"]}
    manifest = {"profile": fact.PREFIX_CONTEXT_PROFILE, "input_sha256": sha(raw), "version": version,
                "policy": fact.PREFIX_POLICY,
                "maps": [{"name": name, "sha256": sha(value)} for name, value in
                         zip(model["default_curi_maps"], maps, strict=True)]}
    context_raw = encode(manifest)
    descriptor = {"profile": fact.PREFIX_PROFILE, "format": "biolink_model_fields", "input_sha256": sha(raw),
                  "entity": "biolink:BiologicalProcess", "version": version,
                  "facts": [{"field": "is_a", "expected": "process"}], "explanation": EXPLANATION}
    definition_descriptor = {"profile": definition.PREFIX_PROFILE, "format": "biolink_description",
                             "input_sha256": sha(raw), "entity": descriptor["entity"], "version": version,
                             "selector": {"collection": "classes", "key": "biological process", "field": "description"}}
    context_args = {"prefix_context_raw": context_raw, "expected_prefix_context_sha256": sha(context_raw),
                    "prefix_map_bytes": maps}
    facts = fact.replay_biolink_prefix_candidate(raw, descriptor, **context_args)
    meanings = definition.extract_biolink_prefix_definition(raw, definition_descriptor, **context_args)
    category = {"packet_pointer": module.POINTER, "original_category": descriptor["entity"],
                "source_entity": descriptor["entity"], "relationship": module.RELATIONSHIP}
    explanation = {"author_id": "synthetic-category-author", "authorship": "independently_authored_declared",
                   "text": EXPLANATION}
    source = {"identity": "fixture:category", "reference": "https://example.invalid/category",
              "sha256": sha(raw), "format": module.FORMAT, "version": version,
              "version_role": "inspected_retained_release", "original_generating_version": "NOT_ESTABLISHED"}
    record = {"profile": module.REGISTRATION_PROFILE, "registration_id": "binding-" + evidence_id,
              "status": "PROPOSED_UNREGISTERED", "evidence_id": evidence_id, "packet_binding": packet_binding,
              "original_field": "object", "entity": packet_binding["original_fields"]["object"],
              "category_reference": category, "source": source, "fact_descriptor": descriptor,
              "definition_descriptor": definition_descriptor, "prefix_context_sha256": sha(context_raw),
              "prefix_maps": manifest["maps"], "expected_fact_replay": facts, "expected_definition_replay": meanings,
              "explanation_sha256": sha(EXPLANATION.encode())}
    record_raw = encode(record)
    replay = {"profile": module.REPLAY_PROFILE, "binding_registration_sha256": sha(record_raw),
              "evidence_id": evidence_id, "packet_binding": packet_binding, "original_field": "object",
              "entity": record["entity"], "category_reference": category, "source": source,
              "fact_descriptor": descriptor, "definition_descriptor": definition_descriptor,
              "fact_replay": facts, "category_definition_replay": meanings, "prefix_context": facts["prefix_context"],
              "explanation": explanation}
    use = {"profile": module.USE_PROFILE, "evidence_id": evidence_id,
           "binding_registration_sha256": sha(record_raw), "category_replay_sha256": sha(encode(replay)),
           "original_field": "object", "original_id": record["entity"], "category_reference": category,
           "prefix_context_sha256": sha(context_raw), "source_sha256": sha(raw), "reference": source["reference"],
           "locator": "classes/biological process; selected, direct parent and mixin",
           "axes": ["object_node"], "scope": scope, "scope_rationale": "Synthetic whole-case category scope.",
           "inspected_extent": "Selected class and complete declared direct context.", "support": support,
           "explanation_sha256": sha(EXPLANATION.encode())}
    runtime = module.runtime_manifest()
    return {**originals, "authority_raw": raw, "fact_descriptor": descriptor,
            "definition_descriptor": definition_descriptor, **context_args,
            "binding_registration_raw": record_raw, "expected_binding_registration_sha256": sha(record_raw),
            "evidence_use_raw": encode(use), "expected_evidence_use_sha256": sha(encode(use)),
            "explanation": explanation, "expected_runtime": runtime, "expected_runtime_sha256": sha(encode(runtime))}


def endpoint_inputs(original_inputs=None):
    case = endpoint_factory.example()
    if original_inputs is not None:
        case["original"] = deepcopy(original_inputs)
        packet = closure.derive_source_binding(**original_inputs)
        entity = packet["original_fields"]["object"]
        raw = case["authority_raw"].replace(b"TEST:42", entity.encode())
        case["authority_raw"] = raw
        case["registration"].update(packet_binding=packet, entity=entity)
        case["registration"]["source"]["sha256"] = sha(raw)
        case["registration"]["allowed_facts"] = [{"field": "id", "expected": entity}]
        case["sidecar"].update(occurrence_id=packet["occurrence_id"])
        case["sidecar"]["descriptor"].update(entity=entity, input_sha256=sha(raw),
                                              facts=deepcopy(case["registration"]["allowed_facts"]))
        descriptor = case["definition"]["descriptor"]
        descriptor.update(entity=entity, input_sha256=sha(raw),
                          selector={"collection": "Term", "key": entity, "field": "def"})
        case["definition"]["expected_replay"] = definition.extract_definition_candidate(raw, descriptor)
    args = endpoint_factory.preparation(case)
    prepared = original.prepare_authority_witness(**args)
    registration, policy = endpoint_factory.qualification_records(prepared)
    policy["protocol_id"] = "synthetic-198-unregistered"
    base = registration["coverage"][0]
    registration["coverage"] = [{**deepcopy(base), "coverage_id": purpose, "purpose": purpose,
                                  "dimension": purpose, "assertion_scope": SCOPE}
                                 for purpose in ("identity", "definition")]
    return endpoint_factory.qualify_arguments(args, registration, policy)


def records(prepared, endpoint=None, *, disposition="QUALIFIED_EXACT", support="supports", scope=SCOPE):
    binding = prepared["binding"]
    review = {"status": "INDEPENDENTLY_REVIEWED", "basis": "Synthetic independently scoped review.",
              "review_receipt_sha256": sha(b"category-origin")}
    coverage = {"coverage_id": "category-fit", "purpose": "modeling", "original_field": "object",
                "original_id": binding["entity"], "semantic_role": "object", "axis": "object_node",
                "dimension": "category_fit", "assertion_scope": scope, "support": support,
                "scope": {"QUALIFIED_EXACT": "exact", "CONTEXT_ONLY": "context", "PARTIAL": "partial"}[disposition],
                "disposition": disposition,
                "review_receipt_sha256": sha(b"category-semantic") if disposition == "QUALIFIED_EXACT" else None}
    registration = {"profile": module.qualification.PROFILE, "registration_id": "qualified-category",
                    "status": "SCOPED_REVIEW_RECORD_NOT_NATIVE_ADMISSION", "binding": deepcopy(binding),
                    **{name: deepcopy(review) for name in module.qualification.REVIEW_FIELDS},
                    "coverage": [coverage], "endpoint": None, "semantic_comparisons": []}
    if endpoint is not None:
        eb, eq = endpoint["binding"], endpoint["qualification"]
        registration["endpoint"] = {"binding_sha256": sha(encode(eb)), "qualification_sha256": sha(encode(eq))}
        registration["semantic_comparisons"] = [{
            "coverage_id": "category-fit", "status": "INDEPENDENTLY_REVIEWED",
            "review_receipt_sha256": sha(b"category-semantic"), "basis": "Synthetic endpoint/category content comparison.",
            "category_binding_sha256": sha(encode(binding)), **registration["endpoint"],
            "category_context_sha256": binding["replay"]["context_sha256"],
            "endpoint_context_sha256": eb["replay"]["context_sha256"],
            "category_version": binding["source"]["version"], "endpoint_version": eb["source"]["version"],
            "assertion_scope": scope, "support": support,
            "interpretation": "Synthetic endpoint meaning fits only the explicitly reviewed class constraints.",
            "limitations": "No biological capability, historical generating version or whole-edge truth."}]
        comparison = registration["semantic_comparisons"][0]
        comparison["endpoint_binding_sha256"] = comparison.pop("binding_sha256")
        comparison["endpoint_qualification_sha256"] = comparison.pop("qualification_sha256")
    policy = {"profile": module.qualification.POLICY_PROFILE, "policy_id": "category-policy",
              "scope": "QUALIFICATION_CONTRACT_ONLY_NOT_NATIVE_ADMISSION", "protocol_id": "synthetic-198-unregistered",
              "registrations": [], "review_receipt_sha256s": [sha(b"category-origin"), sha(b"category-semantic")],
              "replay_implementation_sha256s": [binding["replay"]["implementation_sha256"]]}
    return registration, policy


def qualify(args, registration, policy):
    return endpoint_factory.qualify_arguments(args, registration, policy)


def example(*, scope="exact", support="supports", disposition="QUALIFIED_EXACT"):
    args = category_inputs(scope=scope, support=support)
    prepared = module.prepare_biolink_category_witness(**args)
    endpoint_args = endpoint_inputs() if disposition == "QUALIFIED_EXACT" else None
    endpoint = original.compose_authority_witness(**endpoint_args) if endpoint_args else None
    registration, policy = records(prepared, endpoint, disposition=disposition, support=support)
    args["endpoint_composition_inputs"] = endpoint_args
    return qualify(args, registration, policy), prepared, registration, policy


def test_exact_actual_category_and_endpoint_remain_distinct():
    args, prepared, _, _ = example()
    before = deepcopy(args)
    result = module.compose_biolink_category_witness(**args)
    assert args == before
    assert result["binding"]["entity"] == "TEST:42"
    assert result["binding"]["category_reference"]["source_entity"] == "biolink:BiologicalProcess"
    assert result["binding"] == prepared["binding"]
    assert result["qualification"]["eligible_coverage"][0]["dimension"] == "category_fit"
    assert {x["purpose"] for x in result["endpoint_witness"]["qualification"]["eligible_coverage"]} == {"identity", "definition"}
    assert result["context"]["category_replay"]["category_definition_replay"]["contexts"]
    for key in ("native_profile_admitted", "scientific_approval", "endpoint_identity_capability", "endpoint_definition_capability"):
        assert result[key] is False
    assert result["verified_quotes"] == result["calibration_credit"] == result["production_credit"] == 0


@pytest.mark.parametrize("scope,support,disposition", [("context", "context_only", "CONTEXT_ONLY"),
                                                     ("partial", "partial", "PARTIAL")])
def test_context_without_endpoint_is_not_eligible(scope, support, disposition):
    args, _, _, _ = example(scope=scope, support=support, disposition=disposition)
    result = module.compose_biolink_category_witness(**args)
    assert result["qualification"]["eligible_coverage"] == []
    assert result["endpoint_witness"] is None and result["qualification"]["context_coverage"]


@pytest.mark.parametrize("part", ["authority_raw", "packet_raw", "map", "source", "explanation"])
def test_actual_source_and_explanation_drift_refuse(part):
    args, _, _, _ = example()
    if part == "map":
        args["prefix_map_bytes"] = (args["prefix_map_bytes"][0] + b" ", *args["prefix_map_bytes"][1:])
    elif part == "source":
        key = next(iter(args["input_bytes"]))
        args["input_bytes"][key] += b" "
    elif part == "explanation":
        args["explanation"]["text"] += " Changed."
    else:
        args[part] += b" "
    with pytest.raises(module.CategoryCompositionError):
        module.compose_biolink_category_witness(**args)


@pytest.mark.parametrize("change", ["object", "category", "pointer", "predicate", "relation", "source-version", "expected-definition"])
def test_repinned_registration_cannot_override_actual_binding(change):
    args = category_inputs()
    record = json.loads(args["binding_registration_raw"])
    if change == "object":
        record["entity"] = "biolink:BiologicalProcess"
    elif change in {"category", "pointer"}:
        record["category_reference"]["source_entity" if change == "category" else "packet_pointer"] = "other"
    elif change in {"predicate", "relation"}:
        record["packet_binding"]["original_fields"][change] = "OTHER:1"
    elif change == "source-version":
        record["source"]["version"]["value"] = "historical-invention"
    else:
        record["expected_definition_replay"]["contexts"] = []
    args.update(binding_registration_raw=encode(record), expected_binding_registration_sha256=sha(encode(record)))
    with pytest.raises(module.CategoryCompositionError):
        module.prepare_biolink_category_witness(**args)


@pytest.mark.parametrize("part", ["packet", "source", "body"])
def test_original_source_copy_is_not_category_or_prefix_evidence(part):
    args = category_inputs()
    raw = (args["packet_raw"] if part == "packet" else next(iter(args["input_bytes"].values()))
           if part == "source" else encode({"source_observation": "synthetic"}))
    args["prefix_map_bytes"] = (raw, args["prefix_map_bytes"][1])
    with pytest.raises(module.CategoryCompositionError, match="copy"):
        module.prepare_biolink_category_witness(**args)


@pytest.mark.parametrize("part", ["category", "map"])
def test_valid_parsable_original_copy_still_refuses(part):
    preliminary = category_inputs()
    payload = preliminary["authority_raw"] if part == "category" else preliminary["prefix_map_bytes"][0]
    args = category_inputs(endpoint_factory.original_inputs(body=payload))
    with pytest.raises(module.CategoryCompositionError, match="copy"):
        module.prepare_biolink_category_witness(**args)


def test_repinned_packet_projection_cannot_change_original_category():
    args = category_inputs()
    packet = json.loads(args["packet_raw"])
    packet["original_assertion"]["object_category"] = "biolink:Process"
    args.update(packet_raw=encode(packet), packet_sha256=sha(encode(packet)))
    with pytest.raises(module.CategoryCompositionError, match="differs from replayed"):
        module.prepare_biolink_category_witness(**args)


@pytest.mark.parametrize("change", ["slot", "category-case", "prefix-order", "version"])
def test_selected_fact_and_definition_must_replay_same_exact_category(change):
    args = category_inputs()
    if change == "slot":
        args["definition_descriptor"]["selector"]["collection"] = "slots"
    elif change == "category-case":
        args["fact_descriptor"]["entity"] = "biolink:biological_process"
    elif change == "prefix-order":
        args["prefix_map_bytes"] = tuple(reversed(args["prefix_map_bytes"]))
    else:
        args["definition_descriptor"]["version"]["value"] = "not-the-retained-release"
    with pytest.raises(module.CategoryCompositionError):
        module.prepare_biolink_category_witness(**args)


@pytest.mark.parametrize("change", ["missing-endpoint", "wrong-endpoint", "no-identity", "no-definition", "semantic-context",
                                  "semantic-version", "semantic-support", "semantic-scope", "semantic-receipt", "no-review"])
def test_exact_requires_actual_endpoint_and_independent_content_comparison(change):
    args, _, registration, policy = example()
    if change == "missing-endpoint":
        args["endpoint_composition_inputs"] = None
    elif change == "wrong-endpoint":
        args["endpoint_composition_inputs"]["authority_raw"] += b" "
    elif change in {"no-identity", "no-definition"}:
        ep = args["endpoint_composition_inputs"]
        er = json.loads(ep["qualification_registration_raw"])
        er["coverage"] = [x for x in er["coverage"] if x["purpose"] != change[3:]]
        epolicy = json.loads(ep["policy_raw"])
        args["endpoint_composition_inputs"] = endpoint_factory.qualify_arguments(ep, er, epolicy)
        actual = original.compose_authority_witness(**args["endpoint_composition_inputs"])
        registration["endpoint"]["qualification_sha256"] = sha(encode(actual["qualification"]))
        registration["semantic_comparisons"][0]["endpoint_qualification_sha256"] = registration["endpoint"]["qualification_sha256"]
    elif change == "no-review":
        registration["prefix_independence"].update(status="UNESTABLISHED", review_receipt_sha256=None)
    else:
        key = {"semantic-context": "category_context_sha256", "semantic-version": "endpoint_version",
               "semantic-support": "support", "semantic-scope": "assertion_scope", "semantic-receipt": "review_receipt_sha256"}[change]
        registration["semantic_comparisons"][0][key] = ({"kind": "embedded", "value": "wrong"}
            if key == "endpoint_version" else "refutes" if key == "support" else "0" * 64)
    with pytest.raises((module.CategoryCompositionError, original.CompositionError)):
        module.compose_biolink_category_witness(**qualify(args, registration, policy))


@pytest.mark.parametrize("key", ["expected_runtime_sha256", "expected_binding_registration_sha256",
                                 "expected_evidence_use_sha256", "expected_prefix_context_sha256", "expected_policy_sha256"])
def test_independently_expected_pins_are_required(key):
    args, _, _, _ = example()
    args[key] = "0" * 64
    with pytest.raises(module.CategoryCompositionError):
        module.compose_biolink_category_witness(**args)


@pytest.mark.parametrize("field,value", [("axis", "relation"), ("dimension", "identity"),
                                       ("purpose", "source_report"), ("original_field", "predicate")])
def test_category_cannot_widen_to_an_endpoint_or_report_capability(field, value):
    args, _, registration, policy = example()
    registration["coverage"][0][field] = value
    with pytest.raises(module.CategoryCompositionError):
        module.compose_biolink_category_witness(**qualify(args, registration, policy))


def test_exact_cannot_broaden_context_use_even_with_a_new_qualification_pin():
    args, _, _, _ = example(scope="context", support="context_only", disposition="CONTEXT_ONLY")
    prepared = module.prepare_biolink_category_witness(**{k: v for k, v in args.items()
        if k not in {"qualification_registration_raw", "qualification_registration_sha256", "policy_raw",
                     "expected_policy_sha256", "endpoint_composition_inputs"}})
    endpoint_args = endpoint_inputs()
    endpoint = original.compose_authority_witness(**endpoint_args)
    registration, policy = records(prepared, endpoint)
    args["endpoint_composition_inputs"] = endpoint_args
    with pytest.raises(module.CategoryCompositionError, match="broadens authored scope"):
        module.compose_biolink_category_witness(**qualify(args, registration, policy))
