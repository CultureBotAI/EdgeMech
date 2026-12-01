"""Synthetic RDF-context successor controls; issues220/228/267,2026-12-01.
No retained RO body, native admission, scientific verdict or campaign SAVE.
"""
from copy import deepcopy

import pytest
from test_authority_role_definition_candidate import ENTITY, SOURCE, repin, run
from test_authority_role_definition_candidate import case as original_case

from edgemech import authority_role_definition_candidate as module

URN = "urn:swrl:var#synthetic"
VARIABLE = ('<rdf:Description rdf:about="' + URN + '">'
            '<rdf:type rdf:resource="http://www.w3.org/2003/11/swrl#Variable"/>'
            '</rdf:Description>')
EXTERNAL = "https://example.invalid/ontology/uninspected-chain-member"
MEMBER = '<rdf:Description rdf:about="{entity}"/>'
CHAIN = ('<owl:propertyChainAxiom rdf:parseType="Collection">'
         + MEMBER.format(entity=ENTITY) + MEMBER.format(entity=EXTERNAL)
         + '</owl:propertyChainAxiom>')


@pytest.fixture
def case():
    return original_case.__wrapped__()


def add_variable(raw=SOURCE, declaration=VARIABLE):
    return raw.replace(b"</rdf:RDF>", declaration.encode() + b"</rdf:RDF>")


def add_chain(raw=SOURCE, chain=CHAIN):
    old = b"<rdfs:label>Parent property</rdfs:label>"
    assert raw.count(old) == 1
    return raw.replace(old, chain.encode() + old)


def bind_source(case, raw):
    case["source_raw"] = raw
    case["binding"]["source"]["sha256"] = module.digest(raw)
    case["binding"]["definition_replay"] = module.replay_definition_context(raw, ENTITY)
    repin(case)


def test_original_http_control_is_unchanged(case):
    result = run(case)
    assert result["source_entity"] == ENTITY
    assert not result["native_admission"] and not result["scientific_approval"]


def test_valid_unrelated_typed_swrl_variable_end_to_end(case):
    bind_source(case, add_variable())
    result = run(case)
    assert result["original_id"] == "RO:0002215"
    assert result["qualified_capabilities"] == []
    assert result["literal_quote_credit"] == result["production_credit"] == 0


def test_valid_ordered_collection_end_to_end(case):
    bind_source(case, add_chain())
    result = run(case)
    replay = result["definition_replay"]
    parent = next(item["node"] for item in replay["context"] if item["role"] == "subPropertyOf")
    chain = next(item for item in parent["children"] if item["kind"] == module.tag(module.OWL, "propertyChainAxiom"))
    assert chain["attributes"] == {module.tag(module.RDF, "parseType"): "Collection"}
    assert [child["attributes"][module.tag(module.RDF, "about")] for child in chain["children"]] == [ENTITY, EXTERNAL]
    assert {"iri": EXTERNAL, "inspected": False} in replay["external_references"]
    assert not result["native_admission"] and not result["registered_protocol"]


def test_combined_constructs_preserve_exact_source_and_unqualified_flags(case):
    raw = add_variable(add_chain())
    bind_source(case, raw)
    result = run(case)
    assert result["definition_replay"]["source_sha256"] == module.digest(raw)
    assert result["original_field"] == "relation" and result["original_role"] == "predicate"
    assert result["independent_origin"] == "NOT_ESTABLISHED"
    assert result["original_generating_version"] == "NOT_ESTABLISHED"


def test_collection_preserves_repeated_member_multiplicity():
    chain = CHAIN.replace(EXTERNAL, ENTITY)
    replay = module.replay_definition_context(add_chain(chain=chain), ENTITY)
    parent = next(item["node"] for item in replay["context"] if item["role"] == "subPropertyOf")
    members = parent["children"][0]["children"]
    assert len(members) == 2 and members[0] == members[1]


def test_duplicate_unrelated_urn_refuses():
    with pytest.raises(module.RoleDefinitionError, match="Duplicate named"):
        module.replay_definition_context(add_variable(declaration=VARIABLE * 2), ENTITY)


@pytest.mark.parametrize("declaration", [
    VARIABLE.replace(URN, "urn:unknown:synthetic"),
    VARIABLE.replace(URN, "urn:swrl:var#"),
    VARIABLE.replace(URN, "urn:swrl:var#has space"),
    VARIABLE.replace("rdf:Description", "owl:ObjectProperty"),
    VARIABLE.replace("swrl#Variable", "swrl#Other"),
    VARIABLE.replace("</rdf:Description>", "<rdfs:label>Extra</rdfs:label></rdf:Description>"),
    VARIABLE.replace("<rdf:type", "unexpected text<rdf:type"),
    VARIABLE.replace("/></rdf:Description>", "/>unexpected tail</rdf:Description>"),
    VARIABLE.replace('rdf:about="' + URN + '"', 'rdf:about="' + URN + '" xml:lang="en"'),
    VARIABLE.replace('rdf:resource="http://www.w3.org/2003/11/swrl#Variable"', 'rdf:resource="urn:swrl:var#Type"'),
])
def test_unrelated_variable_shape_is_closed(declaration):
    with pytest.raises(module.RoleDefinitionError):
        module.replay_definition_context(add_variable(declaration=declaration), ENTITY)


@pytest.mark.parametrize("identity", [
    ENTITY,
    "https://example.invalid/ontology/ro.owl",
    "https://example.invalid/ontology/fixture-1/ro.owl",
    "https://example.invalid/ontology/parent",
    "https://example.invalid/ontology/domain",
    "https://example.invalid/ontology/range",
])
def test_qualified_identities_remain_http_only(identity):
    raw = add_variable().replace(identity.encode(), URN.encode())
    selected = URN if identity == ENTITY else ENTITY
    with pytest.raises(module.RoleDefinitionError):
        module.replay_definition_context(raw, selected)


def test_bridge_source_entity_remains_http_only(case):
    case["bridge"]["entries"][0]["source_entity"] = URN
    raw = module.canonical(case["bridge"])
    with pytest.raises(module.RoleDefinitionError, match="absolute IRI"):
        module.replay_bridge(raw, module.digest(raw), "RO:0002215", URN)


@pytest.mark.parametrize("change", [
    lambda value: value.replace('parseType="Collection"', 'parseType="Resource"'),
    lambda value: value.replace("owl:propertyChainAxiom", "owl:equivalentProperty"),
    lambda value: value.replace('parseType="Collection"', 'parseType="Collection" xml:lang="en"'),
    lambda value: value.replace(MEMBER.format(entity=EXTERNAL), ""),
    lambda value: value.replace(MEMBER.format(entity=ENTITY) + MEMBER.format(entity=EXTERNAL), ""),
    lambda value: value.replace(MEMBER.format(entity=ENTITY), "mixed" + MEMBER.format(entity=ENTITY)),
    lambda value: value.replace("rdf:Description", "owl:ObjectProperty"),
    lambda value: value.replace('rdf:about="' + EXTERNAL + '"', 'rdf:resource="' + EXTERNAL + '"'),
    lambda value: value.replace('rdf:about="' + EXTERNAL + '"', 'rdf:about="' + URN + '"'),
    lambda value: value.replace(MEMBER.format(entity=EXTERNAL),
                               '<rdf:Description rdf:about="' + EXTERNAL + '"><rdfs:label>Hidden</rdfs:label></rdf:Description>'),
    lambda value: value.replace(MEMBER.format(entity=EXTERNAL), MEMBER.format(entity=EXTERNAL) + "tail"),
    lambda value: value.replace(MEMBER.format(entity=EXTERNAL), MEMBER.format(entity=EXTERNAL) * 128),
])
def test_collection_shape_is_closed(change):
    with pytest.raises(module.RoleDefinitionError):
        module.replay_definition_context(add_chain(chain=change(CHAIN)), ENTITY)


@pytest.mark.parametrize("changed", [
    CHAIN.replace(EXTERNAL, "https://example.invalid/ontology/another-member"),
    CHAIN.replace(MEMBER.format(entity=ENTITY) + MEMBER.format(entity=EXTERNAL),
                  MEMBER.format(entity=EXTERNAL) + MEMBER.format(entity=ENTITY)),
    CHAIN.replace("</owl:propertyChainAxiom>", MEMBER.format(entity=EXTERNAL) + "</owl:propertyChainAxiom>"),
])
def test_collection_drift_cannot_reuse_reviewed_binding(case, changed):
    bind_source(case, add_chain())
    prior = deepcopy(case["binding"]["definition_replay"])
    case["source_raw"] = add_chain(chain=changed)
    case["binding"]["source"]["sha256"] = module.digest(case["source_raw"])
    repin(case)
    assert module.replay_definition_context(case["source_raw"], ENTITY) != prior
    with pytest.raises(module.RoleDefinitionError, match="Reviewed definition/context replay differs"):
        run(case)


def test_collection_omission_cannot_reuse_reviewed_binding(case):
    bind_source(case, add_chain())
    case["source_raw"] = SOURCE
    case["binding"]["source"]["sha256"] = module.digest(SOURCE)
    repin(case)
    with pytest.raises(module.RoleDefinitionError, match="Reviewed definition/context replay differs"):
        run(case)


def test_hidden_selected_assertion_still_refuses_with_urn_and_collection():
    hidden = ('<rdfs:comment><alias:ObjectProperty xmlns:alias="' + module.OWL + '" rdf:about="' + ENTITY + '">'
              '<rdfs:label>Hidden</rdfs:label></alias:ObjectProperty></rdfs:comment>')
    raw = add_variable(add_chain()).replace(b"</rdf:RDF>", hidden.encode() + b"</rdf:RDF>")
    with pytest.raises(module.RoleDefinitionError, match="out-of-extent"):
        module.replay_definition_context(raw, ENTITY)


def test_collection_bare_selected_reference_remains_distinct():
    replay = module.replay_definition_context(add_chain(), ENTITY)
    assert replay["source_entity"] == ENTITY
    assert replay["extent"] == "full_selected_property_and_direct_named_parent_domain_range_nodes_and_selected_axioms"

