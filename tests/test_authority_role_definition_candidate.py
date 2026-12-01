"""Synthetic prospective role/definition controls; issues220/228/267;2026-12-01.
No real authority source, native admission, quotation allocation or campaign SAVE.
"""
from copy import deepcopy

import pytest
from test_authority_witness_composition import original_inputs

from edgemech import authority_role_definition_candidate as module
from edgemech.authority_source_binding import derive_source_binding

ENTITY = "https://example.invalid/ontology/RO_0002215"
SOURCE = b'''<?xml version="1.0" encoding="UTF-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
 xmlns:owl="http://www.w3.org/2002/07/owl#" xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
 xmlns:obo="http://purl.obolibrary.org/obo/" xmlns:ex="https://example.invalid/annotation/">
 <owl:Ontology rdf:about="https://example.invalid/ontology/ro.owl">
  <owl:versionIRI rdf:resource="https://example.invalid/ontology/fixture-1/ro.owl"/>
  <rdfs:comment>Fixture ontology scope.</rdfs:comment>
 </owl:Ontology>
 <owl:ObjectProperty rdf:about="https://example.invalid/ontology/RO_0002215">
  <rdfs:label xml:lang="en">Synthetic capability</rdfs:label>
  <rdfs:subPropertyOf rdf:resource="https://example.invalid/ontology/parent"/>
  <rdfs:domain rdf:resource="https://example.invalid/ontology/domain"/>
  <rdfs:range rdf:resource="https://example.invalid/ontology/range"/>
  <obo:IAO_0000115 xml:lang="en">A synthetic relation limited to the declared situation.</obo:IAO_0000115>
  <rdfs:comment>Capability does not assert actual realization.</rdfs:comment>
  <!-- Keep exact restrictive comment context. -->
  <ex:example>A hypothetical organism in a measured context.</ex:example>
  <ex:provenance rdf:resource="https://example.invalid/uninspected-source"/>
 </owl:ObjectProperty>
 <owl:ObjectProperty rdf:about="https://example.invalid/ontology/parent">
  <rdfs:label>Parent property</rdfs:label><rdfs:comment>Parent scope is restrictive.</rdfs:comment>
 </owl:ObjectProperty>
 <owl:Class rdf:about="https://example.invalid/ontology/domain"><rdfs:label>Domain type</rdfs:label></owl:Class>
 <owl:Class rdf:about="https://example.invalid/ontology/range"><rdfs:label>Range process</rdfs:label></owl:Class>
 <owl:Axiom><owl:annotatedSource rdf:resource="https://example.invalid/ontology/RO_0002215"/>
  <owl:annotatedProperty rdf:resource="http://purl.obolibrary.org/obo/IAO_0000115"/>
  <owl:annotatedTarget>A synthetic relation limited to the declared situation.</owl:annotatedTarget>
  <ex:editorial>Retain annotated definition limitations.</ex:editorial>
 </owl:Axiom>
</rdf:RDF>'''


def encode(value):
    return module.canonical(value)


def sha(raw):
    return module.digest(raw)


def repin(case):
    case["binding_sha256"] = sha(encode(case["binding"]))
    case["policy"]["binding_sha256"] = case["binding_sha256"]
    case["policy_sha256"] = sha(encode(case["policy"]))


@pytest.fixture
def case():
    original = original_inputs(field="relation", entity="RO:0002215")
    bridge = {"profile": module.BRIDGE_PROFILE, "kind": "explicit_identifier_binding",
              "identity": "fixture:namespace-authority", "version": "fixture-registry/1", "namespace": "RO",
              "entries": [{"original_id": "RO:0002215", "source_entity": ENTITY}]}
    bridge_raw = encode(bridge)
    explanation = {"author_id": "fixture-author", "authorship": "independently_authored_declared",
                   "text": "The original relation remains distinct from the document entity; scope is not qualified."}
    replay = module.replay_definition_context(SOURCE, ENTITY)
    bridge_pin = {"identity": bridge["identity"], "reference": "https://example.invalid/namespace-registry",
                  "sha256": sha(bridge_raw), "version": bridge["version"], "namespace": "RO"}
    binding = {"profile": module.BINDING_PROFILE, "status": "PROPOSED_UNREGISTERED", "binding_id": "fixture-role-binding",
               "evidence_id": "fixture-ro", "packet_binding": derive_source_binding(**original),
               "original_field": "relation", "original_role": "predicate", "original_id": "RO:0002215", "source_entity": ENTITY,
               "source": {"identity": "fixture:ro", "reference": "https://example.invalid/ro.owl", "sha256": sha(SOURCE),
                          "ontology_iri": replay["ontology_iri"], "version_iri": replay["version_iri"]},
               "bridge": bridge_pin, "definition_replay": replay,
               "capabilities": ["identifier_bridge", "definition_context"],
               "explanation": {"author_id": explanation["author_id"], "authorship": explanation["authorship"],
                               "text_sha256": sha(explanation["text"].encode())},
               "version_role": "inspected_retained_release", "original_generating_version": "NOT_ESTABLISHED"}
    policy = {"profile": module.POLICY_PROFILE, "status": "PROPOSED_UNREGISTERED", "binding_sha256": None,
              "original_field": "relation", "original_role": "predicate", "bridge": deepcopy(bridge_pin),
              "source_identity": "fixture:ro", "ontology_iri": replay["ontology_iri"],
              "capabilities": list(binding["capabilities"])}
    result = {"original": original, "source_raw": SOURCE, "bridge_raw": bridge_raw, "bridge": bridge,
              "binding": binding, "policy": policy, "explanation": explanation}
    repin(result)
    return result


def run(case):
    return module.bind_role_definition_candidate(
        **case["original"], source_raw=case["source_raw"], bridge_raw=case["bridge_raw"],
        binding_raw=encode(case["binding"]), binding_sha256=case["binding_sha256"],
        policy_raw=encode(case["policy"]), policy_sha256=case["policy_sha256"], explanation=case["explanation"])


def change_bridge(case, change):
    change(case["bridge"])
    case["bridge_raw"] = encode(case["bridge"])
    case["binding"]["bridge"]["sha256"] = sha(case["bridge_raw"])
    case["policy"]["bridge"]["sha256"] = sha(case["bridge_raw"])
    repin(case)


def change_source_with_old_replay(case, before, after):
    case["source_raw"] = case["source_raw"].replace(before, after)
    case["binding"]["source"]["sha256"] = sha(case["source_raw"])
    # Preserve old actual fields/context while updating only the whole-source pin.
    # The inner replay equality must detect more than a stale outer source digest.
    case["binding"]["definition_replay"]["source_sha256"] = sha(case["source_raw"])
    repin(case)


def test_positive_actual_dual_identifier_replay_preserves_original_and_false_flags(case):
    before = deepcopy(case["original"])
    result = run(case)
    assert result["original_field"] == "relation" and result["original_role"] == "predicate"
    assert result["original_id"] == "RO:0002215" and result["source_entity"] == ENTITY
    assert result["packet_binding"]["original_fields"]["predicate"] == "biolink:capable_of"
    assert case["original"] == before and result["literal_quote_credit"] == 0
    assert result["qualified_capabilities"] == []
    assert result["binding_id"] == "fixture-role-binding" and result["evidence_id"] == "fixture-ro"
    for key in ("bridge_authority_authenticated", "complete_definition_coverage", "registered_protocol", "runtime_admitted",
                "native_capability_enabled", "native_admission", "scientific_approval"):
        assert result[key] is False
    assert result["independent_origin"] == result["original_generating_version"] == "NOT_ESTABLISHED"
    assert result["calibration_credit"] == result["production_credit"] == 0


def test_positive_complete_context_contains_comments_annotations_and_named_restrictions(case):
    result = run(case)["definition_replay"]
    assert [item["role"] for item in result["context"]] == ["selected", "subPropertyOf", "domain", "range", "selected_axiom"]
    assert result["definition"]["property_iri"] == ENTITY
    assert result["definition"]["field_iri"] == module.DEFINITION
    assert any(item["kind"] == "comment" for item in result["context"][0]["node"]["children"])
    assert result["external_references"] == [{"iri": module.DEFINITION, "inspected": False},
                                              {"iri": "https://example.invalid/uninspected-source", "inspected": False}]
    assert b"A synthetic relation limited" not in encode(result)


@pytest.mark.parametrize("field,value", [("original_field", "predicate"), ("original_role", "object"),
                                          ("original_id", "biolink:capable_of"), ("source_entity", "https://example.invalid/wrong")])
def test_wrong_original_field_role_identifier_or_source_entity_refuses(case, field, value):
    case["binding"][field] = value
    if field in {"original_field", "original_role"}:
        case["policy"][field] = value
    repin(case)
    with pytest.raises(module.RoleDefinitionError):
        run(case)


@pytest.mark.parametrize("change", ["wrong_prefix", "wrong_iri", "duplicate_original", "duplicate_entity", "wrong_version", "wrong_identity", "mapping_only", "expansion_only", "missing_entries"])
def test_explicit_bridge_guards_refuse(case, change):
    def modify(bridge):
        if change == "wrong_prefix":
            bridge["entries"][0]["original_id"] = "OTHER:0002215"
        elif change == "wrong_iri":
            bridge["entries"][0]["source_entity"] = "https://example.invalid/wrong"
        elif change == "duplicate_original":
            bridge["entries"].append({"original_id": "RO:0002215", "source_entity": "https://example.invalid/other"})
        elif change == "duplicate_entity":
            bridge["entries"].append({"original_id": "RO:2", "source_entity": ENTITY})
        elif change in {"wrong_version", "wrong_identity"}:
            bridge[change.removeprefix("wrong_")] = "fixture:changed"
        elif change == "mapping_only":
            bridge["exact_mappings"] = bridge.pop("entries")
        elif change == "expansion_only":
            bridge["kind"] = "asserted_prefix_expansion"
        else:
            del bridge["entries"]
    change_bridge(case, modify)
    with pytest.raises(module.RoleDefinitionError):
        run(case)


@pytest.mark.parametrize("target", ["binding", "policy"])
def test_changed_reviewed_document_not_adopted_as_own_expected_pin(case, target):
    case[target]["status"] = "REGISTERED"
    with pytest.raises(module.RoleDefinitionError, match="Pinned document bytes changed"):
        run(case)


def test_policy_binding_hash_must_match_independent_reviewed_binding(case):
    case["policy"]["binding_sha256"] = sha(b"unrelated binding")
    case["policy_sha256"] = sha(encode(case["policy"]))
    with pytest.raises(module.RoleDefinitionError, match="does not bind"):
        run(case)


@pytest.mark.parametrize("field", ["source_identity", "ontology_iri", "original_field", "original_role", "bridge", "capabilities"])
def test_caller_policy_drift_refuses(case, field):
    case["policy"][field] = "wrong"
    case["policy_sha256"] = sha(encode(case["policy"]))
    with pytest.raises(module.RoleDefinitionError):
        run(case)


@pytest.mark.parametrize("capability", ["identity", "biological_entailment", "literature", "source_fidelity", "definition_context_and_approval"])
def test_unsupported_capability_is_never_granted(case, capability):
    case["binding"]["capabilities"] = case["policy"]["capabilities"] = [capability]
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="Unsupported or unreviewed capability"):
        run(case)


@pytest.mark.parametrize("before,after", [
    (b"limited to the declared situation", b"expanded beyond the declared situation"),
    (b"Capability does not assert actual realization", b"Capability asserts actual realization"),
    (b"Parent scope is restrictive", b"Parent scope has changed"),
    (b"Retain annotated definition limitations", b"Alter annotated definition limitations"),
])
def test_changed_definition_or_restrictive_context_cannot_rebind_old_review(case, before, after):
    change_source_with_old_replay(case, before, after)
    with pytest.raises(module.RoleDefinitionError, match="Reviewed definition/context replay differs"):
        run(case)


@pytest.mark.parametrize("key", ["definition", "context", "context_sha256", "external_references", "ontology_context", "direct_restrictive_links", "extent"])
def test_reviewed_context_cannot_be_omitted_or_replaced(case, key):
    case["binding"]["definition_replay"].pop(key)
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="Reviewed definition/context replay differs"):
        run(case)


@pytest.mark.parametrize("field,value", [("version_iri", "https://example.invalid/wrong-version"),
                                          ("ontology_iri", "https://example.invalid/wrong-ontology")])
def test_exact_authority_version_identity_refuses_drift(case, field, value):
    case["binding"]["source"][field] = value
    if field == "ontology_iri":
        case["policy"][field] = value
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="ontology/version differs"):
        run(case)


@pytest.mark.parametrize("key,value", [("version_role", "original_generating_release"), ("original_generating_version", "fixture/1")])
def test_retained_version_cannot_be_promoted_to_generating_version(case, key, value):
    case["binding"][key] = value
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="Generating version"):
        run(case)


@pytest.mark.parametrize("name", ["author_id", "authorship", "text"])
def test_authored_explanation_binding_is_exact(case, name):
    case["explanation"][name] = "changed"
    with pytest.raises(module.RoleDefinitionError, match="explanation differs"):
        run(case)


@pytest.mark.parametrize("which", ["packet", "occurrence", "source"])
def test_source_instance_copy_refusal_precedes_xml_parse(case, which):
    raw = case["original"]["packet_raw"] if which == "packet" else case["original"]["input_bytes"][which + ".json"]
    case["source_raw"] = raw
    case["binding"]["source"]["sha256"] = sha(raw)
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="original-source copy"):
        run(case)


def test_explicit_bridge_embedded_source_body_is_not_independent(case):
    case["original"] = original_inputs(field="relation", entity="RO:0002215", body=case["bridge_raw"])
    case["binding"]["packet_binding"] = derive_source_binding(**case["original"])
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="original-source copy"):
        run(case)


def test_submitted_source_closure_is_not_adopted(case):
    case["binding"]["packet_binding"]["source_instances"] = []
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="Actual original packet closure differs"):
        run(case)


def test_original_input_drift_rejected(case):
    case["original"]["input_bytes"]["occurrence.json"] += b" "
    with pytest.raises(module.RoleDefinitionError, match="input bytes differ"):
        run(case)


@pytest.mark.parametrize("change", ["dtd", "entity", "pi", "pi_inside", "pi_after", "nested_definition", "mixed_definition", "duplicate_definition", "parent_only",
                                    "duplicate_entity", "nested_version", "duplicate_version", "nested_restriction", "duplicate_restriction",
                                    "missing_domain", "wrong_domain_kind", "literal_version", "non_utf8"])
def test_strict_xml_refuses_unsupported_or_ambiguous_forms(change):
    raw = SOURCE
    definition = b'<obo:IAO_0000115 xml:lang="en">A synthetic relation limited to the declared situation.</obo:IAO_0000115>'
    version = b'<owl:versionIRI rdf:resource="https://example.invalid/ontology/fixture-1/ro.owl"/>'
    domain = b'<rdfs:domain rdf:resource="https://example.invalid/ontology/domain"/>'
    if change == "dtd":
        raw = raw.replace(b'<rdf:RDF', b'<!DOCTYPE rdf:RDF SYSTEM "https://example.invalid/x.dtd"><rdf:RDF')
    elif change == "entity":
        raw = raw.replace(b'<rdf:RDF', b'<!ENTITY bad "text"><rdf:RDF')
    elif change == "pi":
        raw = raw.replace(b'<rdf:RDF', b'<?instruction value?><rdf:RDF')
    elif change == "pi_inside":
        raw = raw.replace(b'</rdf:RDF>', b'<?instruction value?></rdf:RDF>')
    elif change == "pi_after":
        raw += b'<?instruction value?>'
    elif change in {"nested_definition", "mixed_definition"}:
        raw = raw.replace(b'A synthetic relation limited to the declared situation.</obo:IAO_0000115>',
                          b'<ex:nested>nested text</ex:nested>tail</obo:IAO_0000115>')
        if change == "mixed_definition":
            raw = raw.replace(b'<ex:nested>', b'prefix<ex:nested>')
    elif change == "duplicate_definition":
        raw = raw.replace(definition, definition + definition)
    elif change == "parent_only":
        raw = raw.replace(definition, b'')
    elif change == "duplicate_entity":
        raw = raw.replace(b'</rdf:RDF>', ('<rdf:Description rdf:about="' + ENTITY + '"/></rdf:RDF>').encode())
    elif change == "nested_version":
        raw = raw.replace(version, b'<ex:nested>' + version + b'</ex:nested>')
    elif change == "duplicate_version":
        raw = raw.replace(version, version + version)
    elif change == "nested_restriction":
        raw = raw.replace(domain, b'<rdfs:domain><owl:Restriction/></rdfs:domain>')
    elif change == "duplicate_restriction":
        raw = raw.replace(domain, domain + domain)
    elif change == "missing_domain":
        raw = raw.replace(b'<owl:Class rdf:about="https://example.invalid/ontology/domain"><rdfs:label>Domain type</rdfs:label></owl:Class>', b'')
    elif change == "wrong_domain_kind":
        raw = raw.replace(b'<owl:Class rdf:about="https://example.invalid/ontology/domain"><rdfs:label>Domain type</rdfs:label></owl:Class>',
                          b'<owl:ObjectProperty rdf:about="https://example.invalid/ontology/domain"/>')
    elif change == "literal_version":
        raw = raw.replace(version, b'<owl:versionIRI>https://example.invalid/v</owl:versionIRI>')
    else:
        raw = raw.replace(b'encoding="UTF-8"', b'encoding="UTF-16"')
    with pytest.raises(module.RoleDefinitionError):
        module.replay_definition_context(raw, ENTITY)


@pytest.mark.parametrize("target", ["bridge", "binding", "policy"])
def test_duplicate_json_keys_refused_even_with_matching_outer_hash(case, target):
    raw = encode(case[target]).replace(b'{', b'{"profile":"duplicate",', 1)
    if target == "bridge":
        with pytest.raises(module.RoleDefinitionError, match="Duplicate JSON key"):
            module.replay_bridge(raw, sha(raw), "RO:0002215", ENTITY)
    else:
        with pytest.raises(module.RoleDefinitionError, match="Duplicate JSON key"):
            module.document(raw, sha(raw))


def hidden_record(target, *, bare=False, wrong_kind=False):
    kinds = {"selected": "ObjectProperty", "parent": "ObjectProperty", "domain": "Class",
             "range": "Class", "ontology": "Ontology", "alias": "ObjectProperty"}
    values = {"selected": ENTITY, "alias": ENTITY,
              "parent": "https://example.invalid/ontology/parent", "domain": "https://example.invalid/ontology/domain",
              "range": "https://example.invalid/ontology/range", "ontology": "https://example.invalid/ontology/ro.owl"}
    kind, value = kinds[target], values[target]
    if wrong_kind:
        kind = "Class" if kind == "ObjectProperty" else "ObjectProperty"
    if target == "alias":
        start = '<alias:Description xmlns:alias="' + module.RDF + '" alias:about="' + value + '"'
        end = '</alias:Description>'
    else:
        start = '<owl:' + kind + ' rdf:about="' + value + '"'
        end = '</owl:' + kind + '>'
    if bare:
        named = start + '/>'
    else:
        field = ('<owl:versionIRI rdf:resource="https://example.invalid/hidden-version"/>' if target == "ontology"
                 else '<rdfs:comment>A hidden substantive restriction.</rdfs:comment>')
        named = start + '>' + field + end
    return ('<owl:Class rdf:about="https://example.invalid/unrelated"><ex:nested>'
            + named + '</ex:nested></owl:Class>').encode()


@pytest.mark.parametrize("target", ["selected", "parent", "domain", "range", "ontology", "alias"])
def test_hidden_named_redefinition_refuses_incomplete_context(case, target):
    raw = SOURCE.replace(b'</rdf:RDF>', hidden_record(target) + b'</rdf:RDF>')
    with pytest.raises(module.RoleDefinitionError, match="out-of-extent"):
        module.replay_definition_context(raw, ENTITY)


@pytest.mark.parametrize("target", ["selected", "parent", "domain", "range", "ontology", "alias"])
def test_bare_named_reference_has_no_new_hidden_assertion(case, target):
    raw = SOURCE.replace(b'</rdf:RDF>', hidden_record(target, bare=True) + b'</rdf:RDF>')
    replay = module.replay_definition_context(raw, ENTITY)
    baseline = case["binding"]["definition_replay"]
    assert replay["source_sha256"] != baseline["source_sha256"]
    for key in ("definition", "context", "ontology_context", "direct_restrictive_links", "external_references", "extent"):
        assert replay[key] == baseline[key]


@pytest.mark.parametrize("target", ["selected", "domain"])
def test_conflicting_typed_bare_reference_is_a_hidden_assertion(case, target):
    raw = SOURCE.replace(b'</rdf:RDF>', hidden_record(target, bare=True, wrong_kind=True) + b'</rdf:RDF>')
    with pytest.raises(module.RoleDefinitionError, match="out-of-extent"):
        module.replay_definition_context(raw, ENTITY)


@pytest.mark.parametrize("change", ["integer_to_float", "boolean_to_integer"])
def test_typed_replay_substitution_refuses(case, change):
    replay = case["binding"]["definition_replay"]
    before = encode(replay)
    if change == "integer_to_float":
        value = replay["definition"]["value"]
        value["characters"] = float(value["characters"])
    else:
        replay["external_references"][0]["inspected"] = 0
    assert encode(replay) != before
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="Reviewed definition/context replay differs"):
        run(case)


def added_axiom(*, nested=False, alias=False, target=ENTITY, bare=False):
    if bare:
        axiom = '<owl:Axiom rdf:about="https://example.invalid/bare-axiom"/>'
    else:
        axiom = ('<owl:Axiom><owl:annotatedSource rdf:resource="' + target + '"/>'
                 '<owl:annotatedProperty rdf:resource="' + module.DEFINITION + '"/>'
                 '<owl:annotatedTarget>Additional scoped limit.</owl:annotatedTarget>'
                 '<ex:editorial>Do not omit this selected definition limitation.</ex:editorial></owl:Axiom>')
    if alias:
        axiom = axiom.replace('owl:', 'alias:').replace('<alias:Axiom>', '<alias:Axiom xmlns:alias="' + module.OWL + '">')
    if nested:
        axiom = ('<owl:Class rdf:about="https://example.invalid/unrelated"><ex:nested>'
                 + axiom + '</ex:nested></owl:Class>')
    return axiom.encode()


@pytest.mark.parametrize("alias", [False, True])
def test_nested_selected_axiom_refuses_stale_context(case, alias):
    change_source_with_old_replay(case, b'</rdf:RDF>', added_axiom(nested=True, alias=alias) + b'</rdf:RDF>')
    with pytest.raises(module.RoleDefinitionError, match="out-of-extent selected axiom"):
        run(case)


def test_added_direct_selected_axiom_refuses_old_context(case):
    change_source_with_old_replay(case, b'</rdf:RDF>', added_axiom() + b'</rdf:RDF>')
    with pytest.raises(module.RoleDefinitionError, match="Reviewed definition/context replay differs"):
        run(case)


def test_positive_added_direct_selected_axiom_has_exact_reviewed_context(case):
    change_source_with_old_replay(case, b'</rdf:RDF>', added_axiom() + b'</rdf:RDF>')
    case["binding"]["definition_replay"] = module.replay_definition_context(case["source_raw"], ENTITY)
    repin(case)
    replay = run(case)["definition_replay"]
    assert [item["role"] for item in replay["context"]].count("selected_axiom") == 2
    assert encode(replay) == encode(case["binding"]["definition_replay"])


@pytest.mark.parametrize("bare", [False, True])
def test_unrelated_nested_or_bare_axiom_does_not_select_entity(case, bare):
    extra = added_axiom(nested=True, target="https://example.invalid/other-property", bare=bare)
    change_source_with_old_replay(case, b'</rdf:RDF>', extra + b'</rdf:RDF>')
    replay = run(case)["definition_replay"]
    assert encode(replay) == encode(case["binding"]["definition_replay"])
    assert [item["role"] for item in replay["context"]].count("selected_axiom") == 1
