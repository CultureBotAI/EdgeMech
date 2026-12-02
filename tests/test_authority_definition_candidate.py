"""Synthetic195 definition/registration contrasts; issues220/228/267, 2026-11-30.

No real authority replay, acquisition, native validation, canonical save or ledger.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy

import pytest

from edgemech import authority_definition_candidate as definition
from edgemech import authority_fact_candidate as fact
from edgemech import authority_proof_candidate as binding

OBO = b'''format-version: 1.2
data-version: fixture/1
[Term]
id: TEST:2
name: parent process
def: "Parent fixture process." []

[Term]
id: TEST:42
name: selected process
def: "A synthetic process constrained to the named scope." [REF:1 "fixture origin"] {IAO:0000119="REF:2"}
comment: A restrictive synthetic condition remains in the selected stanza.
synonym: "fixture alias" EXACT []
is_a: TEST:2 ! parent process
'''
BIOLINK = b'''version: fixture/1
default_prefix: biolink
prefixes:
  biolink: https://w3id.org/biolink/vocab/
classes:
  named thing:
    description: A fixture entity.
  occurrent:
    description: A fixture process.
slots:
  related to:
    description: A fixture parent relation with a restricted scope.
  capable of:
    is_a: related to
    description: >-
      A synthetic capability limited to its explicitly stated conditions.
    domain: named thing
    range: occurrent
    exact_mappings:
      - RO:0000001
    narrow_mappings:
      - TEST:9
  inverse capability:
    inverse: capable of
    description: The fixture inverse.
enums:
  fixture:
    permissible_values:
      1:
        description: A valid integer enum label.
'''
EXPLANATION = "The independently authored fixture explanation preserves the selected scope limits."


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def prefix210_definition_inputs():
    raw = BIOLINK.replace(b"default_prefix:", b"default_curi_maps: [obo_context, monarch_context]\ndefault_prefix:")
    raw = raw.replace(b"slots:\n", b"slots:\n  fixture type:\n    slot_uri: rdf:type\n")
    maps = (encoded({"@context": {"rdf": "https://example.invalid/rdf/", "UCSC": "ftp://example.invalid/"}}),
            encoded({"@context": {"rdf": "https://example.invalid/later/", "": "https://example.invalid/default/"}}))
    manifest = {"profile": fact.PREFIX_CONTEXT_PROFILE, "input_sha256": sha(raw),
                "version": {"kind": "embedded", "value": "fixture/1"}, "policy": fact.PREFIX_POLICY,
                "maps": [{"name": name, "sha256": sha(payload)} for name, payload in
                         zip(("obo_context", "monarch_context"), maps, strict=True)]}
    spec = descriptor(raw, "biolink_description", "biolink:capable_of")
    spec["profile"] = definition.PREFIX_PROFILE
    return raw, spec, manifest, maps


def prefix210_definition_run(inputs, *, expected_pin=None):
    raw, spec, manifest, maps = inputs
    context = encoded(manifest)
    return definition.extract_biolink_prefix_definition(
        raw, spec, prefix_context_raw=context,
        expected_prefix_context_sha256=sha(context) if expected_pin is None else expected_pin,
        prefix_map_bytes=maps)


def test_prefix210_definition_matches_fact_context_and_preserves_extent():
    inputs = prefix210_definition_inputs()
    raw, _, manifest, maps = inputs
    result = prefix210_definition_run(inputs)
    fact_spec = {"profile": fact.PREFIX_PROFILE, "format": "biolink_model_fields", "input_sha256": sha(raw),
                 "entity": "biolink:capable_of", "version": {"kind": "embedded", "value": "fixture/1"},
                 "facts": [{"field": "is_a", "expected": "related to"}], "explanation": EXPLANATION}
    fact_result = fact.replay_biolink_prefix_candidate(
        raw, fact_spec, prefix_context_raw=encoded(manifest), expected_prefix_context_sha256=sha(encoded(manifest)),
        prefix_map_bytes=maps)
    assert result["prefix_context"] == fact_result["prefix_context"]
    assert {x["role"] for x in result["contexts"]} == {"selected", "direct_parent", "domain", "range", "reverse_inverse"}
    assert result["semantic_coverage"] == "REQUIRES_INDEPENDENT_REVIEW"
    assert result["original_generating_version"] == "NOT_ESTABLISHED"
    assert not result["prefix_context"]["native_admission"]


def test_prefix210_definition_cannot_use_old_profile_or_ambient_maps():
    inputs = prefix210_definition_inputs()
    with pytest.raises(definition.DefinitionReplayError, match="profile"):
        definition.extract_definition_candidate(inputs[0], inputs[1])
    inputs[1]["profile"] = definition.PROFILE
    with pytest.raises(definition.DefinitionReplayError, match="undeclared prefix"):
        definition.extract_definition_candidate(inputs[0], inputs[1])
    with pytest.raises(definition.DefinitionReplayError, match="profile"):
        prefix210_definition_run(inputs)


@pytest.mark.parametrize("change", ["context-pin", "model-pin", "map-pin", "version", "selector", "entity", "source", "tuple"])
def test_prefix210_definition_exact_context_and_selector_bindings(change):
    inputs = list(prefix210_definition_inputs())
    if change == "model-pin":
        inputs[2]["input_sha256"] = "0" * 64
    elif change == "map-pin":
        inputs[2]["maps"][0]["sha256"] = "0" * 64
    elif change == "version":
        inputs[1]["version"]["value"] = "different"
    elif change == "selector":
        inputs[1]["selector"]["key"] = "related to"
    elif change == "entity":
        inputs[1]["entity"] = "biolink:related_to"
    elif change == "source":
        inputs[0] += b"\n"
    elif change == "tuple":
        inputs[3] = inputs[3][:1]
    with pytest.raises(definition.DefinitionReplayError):
        prefix210_definition_run(inputs, expected_pin="0" * 64 if change == "context-pin" else None)


@pytest.mark.parametrize("change", ["unknown", "ftp", "alias", "missing-parent", "numeric-key"])
def test_prefix210_definition_inherits_all_record_and_context_guards(change):
    inputs = list(prefix210_definition_inputs())
    raw = inputs[0]
    if change == "unknown":
        raw = raw.replace(b"rdf:type", b"missing:type")
    elif change == "ftp":
        raw = raw.replace(b"rdf:type", b"UCSC:type")
    elif change == "alias":
        raw = raw.replace(b"description: A fixture parent relation with a restricted scope.", b"description: &definition A fixture parent relation with a restricted scope.")
        raw = raw.replace(b"description: The fixture inverse.", b"description: *definition")
    elif change == "missing-parent":
        raw = raw.replace(b"is_a: related to", b"is_a: absent parent")
    else:
        raw = raw.replace(b"  related to:\n", b"  1:\n")
    inputs[0] = raw
    inputs[1]["input_sha256"] = inputs[2]["input_sha256"] = sha(raw)
    with pytest.raises(definition.DefinitionReplayError):
        prefix210_definition_run(inputs)


@pytest.mark.parametrize("old,new", [(b"A fixture parent relation", b"A changed parent relation"),
                                    (b"A synthetic capability", b"A changed capability"),
                                    (b"https://example.invalid/rdf/", b"https://example.invalid/new/")])
def test_prefix210_definition_actual_context_changes_are_distinct(old, new):
    inputs = list(prefix210_definition_inputs())
    before = prefix210_definition_run(inputs)
    if old.startswith(b"https:"):
        inputs[3] = (inputs[3][0].replace(old, new), inputs[3][1])
        inputs[2]["maps"][0]["sha256"] = sha(inputs[3][0])
    else:
        inputs[0] = inputs[0].replace(old, new)
        inputs[1]["input_sha256"] = inputs[2]["input_sha256"] = sha(inputs[0])
    after = prefix210_definition_run(inputs)
    assert before != after
    assert before["prefix_context"] != after["prefix_context"]


def descriptor(raw=OBO, kind="obo_definition", entity="TEST:42"):
    return {"profile": definition.PROFILE, "format": kind, "input_sha256": sha(raw), "entity": entity,
            "version": {"kind": "embedded", "value": "fixture/1"},
            "selector": ({"collection": "Term", "key": entity, "field": "def"}
                         if kind == "obo_definition" else
                         {"collection": "slots", "key": "capable of", "field": "description"})}


def example(kind="obo_definition"):
    raw = OBO if kind == "obo_definition" else BIOLINK
    entity = "TEST:42" if kind == "obo_definition" else "biolink:capable_of"
    field, role = ("object", "object") if kind == "obo_definition" else ("predicate", "predicate")
    packet = {"occurrence_id": "urn:fixture:195", "original_fields": {
        "subject": "NCBITaxon:7", "predicate": "biolink:capable_of", "relation": "RO:0000001",
        "object": "TEST:42"}, "source_instances": [
            {"role": "packet", "locator": "packet.json", "sha256": sha(b"packet")},
            {"role": "packet_input", "locator": "input.json", "sha256": sha(b"original input")},
            {"role": "embedded_source_text", "locator": "packet.json#/source_records/0/text",
             "sha256": sha(b"original embedded text")},
        ]}
    desc = descriptor(raw, kind, entity)
    selected_facts = ([{"field": "id", "expected": entity}] if kind == "obo_definition"
                      else [{"field": "is_a", "expected": "related to"}])
    source = {"identity": "fixture:authority", "reference": "https://example.invalid/authority",
              "sha256": sha(raw), "format": definition.FORMATS[kind], "version": desc["version"]}
    registration = {
        "profile": binding.REGISTRATION_PROFILE, "registration_id": "fixture194",
        "status": "PROPOSED_UNREGISTERED", "packet_binding": deepcopy(packet), "source": source,
        "entity": entity, "original_field": field, "original_role": role,
        "witness_role": "entity_statement", "allowed_facts": selected_facts,
        "version_role": "inspected_retained_release", "original_generating_version": "NOT_ESTABLISHED",
        "definition_coverage": "UNSUPPORTED",
        "independence": {"role": "independent_authority_declared", "basis": "Separate fixture source.",
                         "origin_witness_locator": "fixture/origin"},
        "explanation": {"author_id": "fixture-author", "authorship": "independently_authored_declared",
                        "text_sha256": sha(EXPLANATION.encode())},
    }
    sidecar = {
        "profile": binding.PROFILE, "kind": "authority_facts", "evidence_kind": "authority",
        "evidence_id": "fixture195-evidence", "occurrence_id": packet["occurrence_id"],
        "registration_id": registration["registration_id"], "registration_sha256": sha(encoded(registration)),
        "source_identity": source["identity"], "reference": source["reference"],
        "original_field": field, "original_role": role, "witness_role": "entity_statement",
        "version_role": "inspected_retained_release", "definition_coverage": "UNSUPPORTED",
        "scope": "partial", "scope_rationale": "Candidate field and direct context only.",
        "support": "partial", "axes": ["object_node" if field == "object" else "relation"],
        "locator": "fixture selected entity", "inspected_extent": "Complete synthetic direct context.",
        "explanation": {"author_id": "fixture-author", "authorship": "independently_authored_declared",
                        "text": EXPLANATION},
        "descriptor": {"profile": fact.PROFILE, "format": source["format"], "input_sha256": sha(raw),
                       "entity": entity, "version": desc["version"], "facts": selected_facts,
                       "explanation": EXPLANATION},
    }
    new_registration = {
        "profile": definition.REGISTRATION_PROFILE, "registration_id": "fixture195",
        "status": "PROPOSED_UNREGISTERED", "binding_registration_sha256": sha(encoded(registration)),
        "binding_sidecar_sha256": sha(encoded(sidecar)), "descriptor": desc,
        "expected_replay": definition.extract_definition_candidate(raw, desc),
        "semantic_coverage": "REQUIRES_INDEPENDENT_REVIEW",
    }
    return raw, registration, packet, sidecar, new_registration


def run(raw, registration, packet, sidecar, new_registration):
    sidecar = deepcopy(sidecar)
    sidecar["registration_sha256"] = sha(encoded(registration))
    new_registration = deepcopy(new_registration)
    new_registration["binding_registration_sha256"] = sha(encoded(registration))
    new_registration["binding_sidecar_sha256"] = sha(encoded(sidecar))
    return definition.bind_definition_candidate(raw, encoded(registration), sha(encoded(registration)),
                                               packet, sidecar, encoded(new_registration),
                                               sha(encoded(new_registration)))


@pytest.mark.parametrize("kind", ["obo_definition", "biolink_description"])
def test_valid_role_bound_definition_keeps_all_admission_limits(kind):
    args = example(kind)
    before = deepcopy(args)
    result = run(*args)
    assert args == before
    assert result["verified_definition_fields"] == 1 and result["verified_quotes"] == 0
    assert result["explanation"]["text"] == EXPLANATION
    assert result["definition_replay"]["definition_field"]["characters"] > 20
    assert result["semantic_coverage"] == "REQUIRES_INDEPENDENT_REVIEW"
    for key in ("complete_identity_coverage", "complete_definition_coverage", "source_origin_authenticated",
                "independent_authorship_verified", "registration_authority_authenticated",
                "native_profile_admitted", "scientific_approval"):
        assert result[key] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    assert result["original_generating_version"] == "NOT_ESTABLISHED"
    result_text = encoded(result).decode()
    assert "A synthetic process constrained" not in result_text
    assert "A synthetic capability limited" not in result_text


def test_obo_replays_literal_and_preserves_xrefs_modifiers_and_entire_stanza():
    replay = definition.extract_definition_candidate(OBO, descriptor())
    field = replay["definition_field"]
    assert field["value_sha256"] == sha(b"A synthetic process constrained to the named scope.")
    assert field["xrefs"][0]["identifier"] == "REF:1" and field["xrefs"][0]["inspected"] is False
    assert field["modifiers"][0]["reference"] == "REF:2"
    assert field["modifiers"][0]["key"] == "IAO:0000119"
    assert [c["role"] for c in replay["contexts"]] == ["selected", "direct_parent"]
    assert {f["field"] for f in replay["contexts"][0]["field_facts"]} == {
        "id", "name", "def", "comment", "synonym", "is_a"}


def test_biolink_reuses_integer_enum_guard_and_derives_inverse_parent_and_mapping_context():
    replay = definition.extract_definition_candidate(
        BIOLINK, descriptor(BIOLINK, "biolink_description", "biolink:capable_of"))
    assert {c["role"] for c in replay["contexts"]} == {
        "selected", "direct_parent", "reverse_inverse", "domain", "range"}
    assert replay["mapping_context"] == {
        "exact_mappings": [{"identifier": "RO:0000001", "inspected": False}],
        "narrow_mappings": [{"identifier": "TEST:9", "inspected": False}],
    }


@pytest.mark.parametrize("kind", ["obo_definition", "biolink_description"])
def test_required_context_omission_is_refused(kind):
    args = list(example(kind))
    args[4]["expected_replay"]["contexts"] = args[4]["expected_replay"]["contexts"][:1]
    with pytest.raises(definition.DefinitionReplayError, match="independently derived required context differs"):
        run(*args)


def test_modifier_omission_is_not_an_equivalent_definition():
    args = list(example())
    args[4]["expected_replay"]["definition_field"]["modifiers"] = []
    with pytest.raises(definition.DefinitionReplayError, match="required context differs"):
        run(*args)


@pytest.mark.parametrize("kind", ["obo_definition", "biolink_description"])
def test_changed_restrictive_context_cannot_be_rebound_to_old_definition_expectation(kind):
    raw, registration, packet, sidecar, new_registration = example(kind)
    raw = raw.replace(b"restrictive synthetic condition", b"different synthetic condition") if kind == "obo_definition" else raw.replace(b"restricted scope", b"expanded scope")
    registration["source"]["sha256"] = sidecar["descriptor"]["input_sha256"] = sha(raw)
    new_registration["descriptor"]["input_sha256"] = sha(raw)
    # Advance only the full-source pin in the expected result: context must still be checked.
    new_registration["expected_replay"]["source_sha256"] = sha(raw)
    with pytest.raises(definition.DefinitionReplayError, match="required context differs"):
        run(raw, registration, packet, sidecar, new_registration)


def test_altered_modifier_with_same_literal_still_changes_definition_facts():
    raw, registration, packet, sidecar, new_registration = example()
    raw = raw.replace(b'IAO:0000119="REF:2"', b'IAO:0000119="REF:3"')
    registration["source"]["sha256"] = sidecar["descriptor"]["input_sha256"] = sha(raw)
    new_registration["descriptor"]["input_sha256"] = sha(raw)
    new_registration["expected_replay"]["source_sha256"] = sha(raw)
    with pytest.raises(definition.DefinitionReplayError, match="required context differs"):
        run(raw, registration, packet, sidecar, new_registration)


@pytest.mark.parametrize("change,match", [
    (lambda raw: raw.replace(b'"A synthetic process', b'"A changed process'), None),
    (lambda raw: raw.replace(b'data-version: fixture/1', b'data-version: fixture/2'), "version changed"),
    (lambda raw: raw.replace(b'id: TEST:42', b'id: TEST:43'), "Expected exactly one OBO term"),
    (lambda raw: raw.replace(b'comment:', b'def: "Second definition." []\ncomment:'), "one selected OBO definition"),
    (lambda raw: raw + b'\n[Term]\nid: TEST:42\ndef: "Ambiguous definition." []\n', "exactly one OBO term"),
    (lambda raw: raw.replace(b' [REF:1 "fixture origin"]', b' [REF:1, REF:1]'), "Duplicate OBO definition xref"),
    # Repeated modifier keys retain order/multiplicity (covered in the dedicated tests).
    (lambda raw: raw + b'\n[Term]\nid: TEST:2\nname: ambiguous parent context\n', "Duplicate OBO context term"),
    (lambda raw: raw.replace(b' [REF:1 "fixture origin"] {IAO:0000119="REF:2"}', b' [] junk'), "complete OBO xref/modifier suffix"),
])
def test_obo_drift_and_ambiguity(change, match):
    raw = change(OBO)
    desc = descriptor()
    if match is None:
        with pytest.raises(definition.DefinitionReplayError, match="source bytes changed"):
            definition.extract_definition_candidate(raw, desc)
    else:
        desc["input_sha256"] = sha(raw)
        with pytest.raises(definition.DefinitionReplayError, match=match):
            definition.extract_definition_candidate(raw, desc)


def test_parent_definition_does_not_fill_missing_selected_definition():
    raw = b'\n'.join(line for line in OBO.split(b'\n') if not line.startswith(b'def: "A synthetic'))
    desc = descriptor(raw)
    with pytest.raises(definition.DefinitionReplayError, match="one selected OBO definition"):
        definition.extract_definition_candidate(raw, desc)


@pytest.mark.parametrize("selector", [
    {"collection": "Term", "key": "TEST:2", "field": "def"},
    {"collection": "Term", "key": "TEST:42", "field": "is_a"},
])
def test_parent_or_identifier_selection_cannot_be_relabeled_definition(selector):
    desc = descriptor()
    desc["selector"] = selector
    with pytest.raises(definition.DefinitionReplayError, match="original term"):
        definition.extract_definition_candidate(OBO, desc)


@pytest.mark.parametrize("change,match", [
    (lambda raw: raw.replace(b'    description: >-', b'    description: second\n    description: >-'), "Duplicate mapping key"),
    (lambda raw: raw.replace(b'    description: >-\n      A synthetic capability limited to its explicitly stated conditions.', b'    description: [not, scalar]'), "definition string"),
    (lambda raw: raw.replace(b'is_a: related to', b'is_a: missing parent'), "Missing required Biolink context"),
    (lambda raw: raw.replace(b'    description: The fixture inverse.', b'    description: The fixture inverse.\n    inverse: capable of'), "Duplicate mapping key"),
    (lambda raw: raw.replace(b'    narrow_mappings:\n      - TEST:9', b'    narrow_mappings: TEST:9'), "mapping reference list"),
    (lambda raw: raw.replace(b'  capable of:\n', b'  capable of:\n    1: hidden\n'), "Integer mapping keys"),
    (lambda raw: raw.replace(b'      1:\n', b'      "1": {}\n      1:\n'), "Duplicate model key label"),
])
def test_biolink_preserves_parser_and_context_guards(change, match):
    raw = change(BIOLINK)
    desc = descriptor(raw, "biolink_description", "biolink:capable_of")
    with pytest.raises(definition.DefinitionReplayError, match=match):
        definition.extract_definition_candidate(raw, desc)


@pytest.mark.parametrize("role", ["packet", "packet_input", "embedded_source_text"])
def test_source_instance_copy_is_refused_by_unchanged194(role):
    args = list(example())
    for item in args[2]["source_instances"]:
        if item["role"] == role:
            item["sha256"] = sha(args[0])
    args[1]["packet_binding"] = deepcopy(args[2])
    with pytest.raises(binding.AuthorityBindingError, match="Copied source-instance"):
        run(*args)


def test_category_cannot_replace_original_exact_taxon_identity():
    args = list(example("biolink_description"))
    args[1]["original_field"] = args[3]["original_field"] = "subject"
    args[1]["original_role"] = args[3]["original_role"] = "subject"
    with pytest.raises(binding.AuthorityBindingError, match="exact original role identifier"):
        run(*args)


@pytest.mark.parametrize("kind", ["jats", "europepmc_abstract", "rdfxml_named_axioms", "ncbi_taxonomy_xml"])
def test_no_paper_or_xml_relabel(kind):
    desc = descriptor()
    desc["format"] = kind
    with pytest.raises(definition.DefinitionReplayError, match="no paper or XML relabel"):
        definition.extract_definition_candidate(OBO, desc)


def test_wrong_definition_entity_cannot_bypass194_binding():
    args = list(example())
    args[4]["descriptor"]["entity"] = "TEST:2"
    with pytest.raises(definition.DefinitionReplayError, match="exact original entity/source binding"):
        run(*args)


@pytest.mark.parametrize("field,value", [("status", "ADMITTED"), ("semantic_coverage", "COMPLETE")])
def test_definition_registration_cannot_claim_admission_or_semantic_completeness(field, value):
    args = list(example())
    args[4][field] = value
    with pytest.raises(definition.DefinitionReplayError, match="not an admission"):
        run(*args)


def test_independently_supplied_definition_registration_pin_required():
    raw, registration, packet, sidecar, new_registration = example()
    original = encoded(new_registration)
    new_registration["registration_id"] = "changed"
    with pytest.raises(definition.DefinitionReplayError, match="registration bytes changed"):
        definition.bind_definition_candidate(raw, encoded(registration), sha(encoded(registration)),
                                             packet, sidecar, encoded(new_registration), sha(original))


def test_duplicate_definition_registration_key_refused():
    raw, registration, packet, sidecar, new_registration = example()
    data = b'{"status":"PROPOSED_UNREGISTERED",' + encoded(new_registration)[1:]
    with pytest.raises(definition.DefinitionReplayError, match="Malformed definition registration"):
        definition.bind_definition_candidate(raw, encoded(registration), sha(encoded(registration)),
                                             packet, sidecar, data, sha(data))


def test_authored_explanation_remains_bound_by194():
    args = list(example())
    args[3]["explanation"]["text"] = "Unreviewed replacement explanation."
    with pytest.raises(binding.AuthorityBindingError, match="explanation text changed"):
        run(*args)


@pytest.mark.parametrize("raw", [
    b'''version: fixture/1
slots:
  template: &node
    description: An anchored fixture definition.
  capable of: *node
''',
    b'''version: fixture/1
shared: &definition An anchored fixture definition.
slots:
  capable of:
    description: *definition
''',
    b'''version: fixture/1
classes:
  parent: &parent
    description: An anchored fixture parent.
  domain: *parent
slots:
  capable of:
    description: A literal selected fixture definition.
    domain: domain
''',
])
def test_alias_mapping_description_or_required_context_needs_explicit_provenance(raw):
    desc = descriptor(raw, "biolink_description", "biolink:capable_of")
    with pytest.raises(definition.DefinitionReplayError, match="aliases require separate anchor/site provenance"):
        definition.extract_definition_candidate(raw, desc)


@pytest.mark.parametrize("field", ["collection", "key", "field"])
@pytest.mark.parametrize("value", [None, [], {}, True, 1])
def test_invalid_selector_types_refused_without_typeerror(field, value):
    desc = descriptor(BIOLINK, "biolink_description", "biolink:capable_of")
    desc["selector"][field] = value
    with pytest.raises(definition.DefinitionReplayError, match="selector strings"):
        definition.extract_definition_candidate(BIOLINK, desc)


@pytest.mark.parametrize("field,value", [("entity", None), ("entity", []), ("format", {}),
                                         ("format", True), ("version", [])])
def test_invalid_descriptor_types_refused_without_typeerror(field, value):
    desc = descriptor()
    desc[field] = value
    with pytest.raises(definition.DefinitionReplayError):
        definition.extract_definition_candidate(OBO, desc)


def class_model209():
    return {
        "id": "https://example.invalid/schema", "version": "fixture/1",
        "default_prefix": "biolink",
        "prefixes": {"biolink": "https://w3id.org/biolink/vocab/"},
        "classes": {
            "biological process": {"is_a": "named thing",
                                   "description": "Synthetic process with explicit limits."},
            "named thing": {"description": "Synthetic parent with its own restrictive condition."},
        },
    }


def class_descriptor209(raw):
    desc = descriptor(raw, "biolink_description", "biolink:BiologicalProcess")
    desc["selector"] = {"collection": "classes", "key": "biological process",
                        "field": "description"}
    return desc


def test_canonical_class_definition_uses_original_identity_and_full_parent_context():
    raw = encoded(class_model209())
    result = definition.extract_definition_candidate(raw, class_descriptor209(raw))
    assert result["entity"] == "biolink:BiologicalProcess"
    assert result["definition_field"]["value_sha256"] == sha(b"Synthetic process with explicit limits.")
    assert [x["role"] for x in result["contexts"]] == ["selected", "direct_parent"]
    assert result["semantic_coverage"] == "REQUIRES_INDEPENDENT_REVIEW"
    assert result["original_generating_version"] == "NOT_ESTABLISHED"


def test_canonical_class_bound_definition_end_to_end_is_not_admission():
    _, registration, packet, sidecar, new_registration = example("biolink_description")
    raw = encoded(class_model209())
    entity = "biolink:BiologicalProcess"
    packet["original_fields"]["object"] = entity
    registration.update(packet_binding=deepcopy(packet), entity=entity,
                        original_field="object", original_role="object",
                        allowed_facts=[{"field": "is_a", "expected": "named thing"}])
    registration["source"]["sha256"] = sha(raw)
    sidecar.update(original_field="object", original_role="object", axes=["object_node"])
    sidecar["descriptor"].update(input_sha256=sha(raw), entity=entity,
                                 facts=registration["allowed_facts"])
    desc = class_descriptor209(raw)
    new_registration.update(descriptor=desc,
                            expected_replay=definition.extract_definition_candidate(raw, desc))
    result = run(raw, registration, packet, sidecar, new_registration)
    assert result["entity"] == entity
    assert result["verified_definition_fields"] == 1 and result["verified_quotes"] == 0
    assert not result["native_profile_admitted"] and not result["scientific_approval"]


@pytest.mark.parametrize("collection,key", [("classes", "unrelated process"),
                                           ("slots", "biological process")])
def test_definition_selector_must_equal_resolved_pair_even_when_description_identical(collection, key):
    model = class_model209()
    model.setdefault(collection, {})[key] = {
        "description": model["classes"]["biological process"]["description"]}
    raw = encoded(model)
    desc = class_descriptor209(raw)
    desc["selector"].update(collection=collection, key=key)
    with pytest.raises(definition.DefinitionReplayError, match="uniquely resolved entity"):
        definition.extract_definition_candidate(raw, desc)


@pytest.mark.parametrize("uri", ["biolink:Explicit", "https://w3id.org/biolink/vocab/Explicit"])
def test_definition_explicit_class_uri_controls_selection(uri):
    model = class_model209()
    model["classes"]["biological process"]["class_uri"] = uri
    raw = encoded(model)
    desc = class_descriptor209(raw)
    with pytest.raises(definition.DefinitionReplayError, match="exactly one"):
        definition.extract_definition_candidate(raw, desc)
    desc["entity"] = "biolink:Explicit"
    assert definition.extract_definition_candidate(raw, desc)["entity"] == "biolink:Explicit"


def test_definition_canonical_alias_collision_does_not_choose_first():
    model = class_model209()
    model["slots"] = {"shadow": {
        "slot_uri": "https://w3id.org/biolink/vocab/BiologicalProcess",
        "description": model["classes"]["biological process"]["description"]}}
    raw = encoded(model)
    with pytest.raises(definition.DefinitionReplayError, match="exactly one"):
        definition.extract_definition_candidate(raw, class_descriptor209(raw))


def test_class_source_version_and_context_drift_remain_bound():
    model = class_model209()
    raw = encoded(model)
    desc = class_descriptor209(raw)
    before = definition.extract_definition_candidate(raw, desc)
    model["classes"]["named thing"]["description"] += " Further restriction."
    changed = encoded(model)
    with pytest.raises(definition.DefinitionReplayError, match="source bytes changed"):
        definition.extract_definition_candidate(changed, desc)
    after = definition.extract_definition_candidate(changed, class_descriptor209(changed))
    assert before["definition_field"] == after["definition_field"]
    assert before["contexts"][1]["node_sha256"] != after["contexts"][1]["node_sha256"]
    model["version"] = "fixture/2"
    changed = encoded(model)
    with pytest.raises(definition.DefinitionReplayError, match="version changed"):
        definition.extract_definition_candidate(changed, class_descriptor209(changed))

