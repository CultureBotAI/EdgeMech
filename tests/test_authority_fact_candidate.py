"""Synthetic controls for the unregistered authority-fact candidate (issues220/228/267)."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy

import pytest
import yaml

from edgemech import authority_fact_candidate as fact_module
from edgemech.authority_fact_candidate import PROFILE, FactReplayError, replay_candidate

TAXON = b"""<TaxaSet><Taxon><TaxId>42</TaxId><ParentTaxId>2</ParentTaxId>
<Rank>species</Rank><LineageEx><Taxon><TaxId>2</TaxId></Taxon></LineageEx>
</Taxon></TaxaSet>"""
RDF = b"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
xmlns:owl="http://www.w3.org/2002/07/owl#" xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#">
<owl:Ontology rdf:about="https://example.invalid/ontology">
<owl:versionIRI rdf:resource="https://example.invalid/release/1"/></owl:Ontology>
<owl:ObjectProperty rdf:about="https://example.invalid/P">
<rdfs:subPropertyOf rdf:resource="https://example.invalid/Q"/>
<rdfs:label>Unselected fixture prose is not a fact proof.</rdfs:label>
</owl:ObjectProperty></rdf:RDF>"""
OBO = b"""format-version: 1.2
data-version: fixture/1
[Term]
id: TEST:42
name: Fixture label
def: "Unselected fixture definition." []
is_a: TEST:2 ! Parent
is_obsolete: false
"""
BIOLINK = b"""version: fixture-1
default_prefix: biolink
prefixes:
  biolink: https://w3id.org/biolink/vocab/
slots:
  capable of:
    domain: biological entity
    range: biological process
    exact_mappings:
      - RO:0002215
    symmetric: false
    description: Unselected fixture prose is not a fact proof.
classes: {}
"""


def descriptor(raw, fmt, entity, field, expected, version):
    return {"profile": PROFILE, "format": fmt, "input_sha256": hashlib.sha256(raw).hexdigest(),
            "entity": entity, "version": version, "facts": [{"field": field, "expected": expected}],
            "explanation": "Synthetic independent explanation; no scientific conclusion."}


def example(fmt):
    if fmt == "ncbi_taxonomy_xml":
        return TAXON, descriptor(TAXON, fmt, "NCBITaxon:42", "parent_tax_id", "NCBITaxon:2",
                                 {"kind": "content_snapshot", "value": hashlib.sha256(TAXON).hexdigest()})
    if fmt == "rdfxml_named_axioms":
        return RDF, descriptor(RDF, fmt, "https://example.invalid/P", "sub_property_of",
                               ["https://example.invalid/Q"],
                               {"kind": "embedded", "value": "https://example.invalid/release/1"})
    if fmt == "obo_term_links":
        return OBO, descriptor(OBO, fmt, "TEST:42", "is_a", ["TEST:2"],
                               {"kind": "embedded", "value": "fixture/1"})
    return BIOLINK, descriptor(BIOLINK, fmt, "biolink:capable_of", "exact_mappings",
                               ["RO:0002215"], {"kind": "embedded", "value": "fixture-1"})


FORMATS = ["ncbi_taxonomy_xml", "rdfxml_named_axioms", "obo_term_links", "biolink_model_fields"]


def prefix210_example():
    model = {
        "version": "fixture-210", "default_prefix": "biolink",
        "prefixes": {"biolink": "https://w3id.org/biolink/vocab/"},
        "default_curi_maps": ["obo_context", "monarch_context"],
        "classes": {"biological process": {"is_a": "process", "description": "Fixture process."},
                    "process": {"description": "Fixture parent."}},
        "slots": {"type": {"slot_uri": "rdf:type"}},
        "enums": {"example": {"permissible_values": {1: {"description": "Fixture value."}}}},
    }
    maps = [
        {"@context": {"rdf": "https://example.invalid/first/", "BAD:KEY": "ignored-invalid",
                      "": "https://example.invalid/default/", "UCSC": "ftp://example.invalid/"}},
        {"@context": {"RDF": "https://example.invalid/later/", "alias": "https://w3id.org/biolink/vocab/"}},
    ]
    return model, maps


def prefix210_inputs(model=None, maps=None):
    if model is None:
        model, maps = prefix210_example()
    raw = yaml.safe_dump(model, sort_keys=False).encode()
    payloads = tuple(json.dumps(value, separators=(",", ":")).encode() for value in maps)
    manifest = {"profile": fact_module.PREFIX_CONTEXT_PROFILE,
                "input_sha256": hashlib.sha256(raw).hexdigest(),
                "version": {"kind": "embedded", "value": "fixture-210"},
                "policy": fact_module.PREFIX_POLICY,
                "maps": [{"name": name, "sha256": hashlib.sha256(payload).hexdigest()}
                         for name, payload in zip(model["default_curi_maps"], payloads, strict=True)]}
    spec = descriptor(raw, "biolink_model_fields", "biolink:BiologicalProcess", "is_a", "process",
                      {"kind": "embedded", "value": "fixture-210"})
    spec["profile"] = fact_module.PREFIX_PROFILE
    return raw, spec, manifest, payloads


def prefix210_run(inputs, *, manifest_raw=None, expected_pin=None, payloads=None):
    raw, spec, manifest, original_payloads = inputs
    context_raw = (json.dumps(manifest, separators=(",", ":")).encode()
                   if manifest_raw is None else manifest_raw)
    return fact_module.replay_biolink_prefix_candidate(
        raw, spec, prefix_context_raw=context_raw,
        expected_prefix_context_sha256=(hashlib.sha256(context_raw).hexdigest()
                                       if expected_pin is None else expected_pin),
        prefix_map_bytes=original_payloads if payloads is None else payloads)


def test_prefix210_positive_full_accounting_and_first_map_wins():
    result = prefix210_run(prefix210_inputs())
    context = result["prefix_context"]
    assert result["entity"] == "biolink:BiologicalProcess"
    assert result["facts"] == [{"field": "is_a", "value": "process"}]
    assert not result["native_profile_admitted"] and not result["scientific_approval"]
    assert not context["historical_generating_runtime_established"]
    assert [item["name"] for item in context["manifest"]["maps"]] == ["obo_context", "monarch_context"]
    assert next(x for x in context["used_namespaces"] if x["prefix"].lower() == "rdf")["namespace"] == "https://example.invalid/first/"
    assert len(context["entry_accounting"]) == 7  # Six raw entries plus the local declaration.
    assert {x["status"] for x in context["entry_accounting"]} >= {
        "DEFAULT_NOT_INCLUDED", "INVALID_ASCII_NCNAME_NOT_RESOLVABLE", "EARLIER_MAP_RETAINED"}
    assert context["unused_unsupported_namespaces"] == [
        {"prefix": "UCSC", "namespace": "ftp://example.invalid/", "origin": "obo_context"}]


def test_prefix210_old_profile_does_not_adopt_context():
    inputs = prefix210_inputs()
    with pytest.raises(FactReplayError, match="profile"):
        replay_candidate(inputs[0], inputs[1])
    original = deepcopy(inputs[1])
    original["profile"] = PROFILE
    with pytest.raises(FactReplayError, match="undeclared prefix"):
        replay_candidate(inputs[0], original)
    with pytest.raises(TypeError):
        replay_candidate(inputs[0], original, prefix_context_raw=b"{}")
    with pytest.raises(FactReplayError, match="profile"):
        prefix210_run((inputs[0], original, inputs[2], inputs[3]))


def test_prefix210_independent_context_hash_required():
    with pytest.raises(FactReplayError, match="Independent prefix-context pin"):
        prefix210_run(prefix210_inputs(), expected_pin="0" * 64)


@pytest.mark.parametrize("change", ["extra", "missing", "profile", "policy", "source", "version", "kind"])
def test_prefix210_closed_manifest_and_source_version(change):
    inputs = prefix210_inputs()
    manifest = inputs[2]
    if change == "extra":
        manifest["extra"] = True
    elif change == "missing":
        del manifest["policy"]
    elif change == "source":
        manifest["input_sha256"] = "0" * 64
    elif change in {"version", "kind"}:
        manifest["version"]["value" if change == "version" else "kind"] = "different"
    else:
        manifest[change] = "different"
    with pytest.raises(FactReplayError):
        prefix210_run(inputs)


@pytest.mark.parametrize("raw", [b'{"profile":1,"profile":2}', b'{"value":NaN}', b'{"value":Infinity}', b'[]'])
def test_prefix210_strict_manifest_json(raw):
    with pytest.raises(FactReplayError):
        prefix210_run(prefix210_inputs(), manifest_raw=raw)


@pytest.mark.parametrize("change", ["reverse", "repeat", "unknown", "extra-key", "missing-key", "wrong-hash"])
def test_prefix210_ordered_complete_map_pins(change):
    inputs = prefix210_inputs()
    items = inputs[2]["maps"]
    payloads = inputs[3]
    if change == "reverse":
        items.reverse()
        payloads = payloads[::-1]
    elif change == "repeat":
        items[1]["name"] = items[0]["name"]
    elif change == "unknown":
        items[0]["name"] = "ambient-default"
    elif change == "extra-key":
        items[0]["path"] = "arbitrary.json"
    elif change == "missing-key":
        del items[0]["sha256"]
    else:
        items[0]["sha256"] = "0" * 64
    with pytest.raises(FactReplayError):
        prefix210_run(inputs, payloads=payloads)


@pytest.mark.parametrize("change", ["short", "long", "list", "bytes", "changed"])
def test_prefix210_exact_tuple_and_raw_payloads(change):
    inputs = prefix210_inputs()
    payloads = inputs[3]
    replacements = {"short": payloads[:1], "long": payloads + (payloads[0],),
                    "list": list(payloads), "bytes": payloads[0],
                    "changed": (payloads[0] + b" ", payloads[1])}
    with pytest.raises(FactReplayError):
        prefix210_run(inputs, payloads=replacements[change])


@pytest.mark.parametrize("payload", [b'{"@context":{"x":"https://x/","x":"https://y/"}}',
                                    b'{"@context":{"x":NaN}}', b'{"@context":[]}',
                                    b'{"@context":{"x":{"@id":"https://x/"}}}',
                                    b'{"@context":{"_":"https://x/"}}',
                                    b'{"@context":{"x":"https://x/"},"extra":true}'])
def test_prefix210_unsupported_raw_map_shapes(payload):
    inputs = prefix210_inputs()
    inputs[2]["maps"][0]["sha256"] = hashlib.sha256(payload).hexdigest()
    with pytest.raises(FactReplayError):
        prefix210_run(inputs, payloads=(payload, inputs[3][1]))


def test_prefix210_local_override_is_explicit_and_case_insensitive():
    model, maps = prefix210_example()
    model["prefixes"]["RDF"] = "https://example.invalid/local/"
    result = prefix210_run(prefix210_inputs(model, maps))
    context = result["prefix_context"]
    assert next(x for x in context["used_namespaces"] if x["prefix"].lower() == "rdf")["namespace"] == "https://example.invalid/local/"
    local = next(x for x in context["entry_accounting"] if x["prefix"] == "RDF" and x["status"] == "LOCAL_ASSIGNED_AFTER_MAPS")
    assert local["previous"]["origin"] == "obo_context"


@pytest.mark.parametrize("change", ["rebound", "local-ftp", "local-case", "missing-default", "wrong-version"])
def test_prefix210_local_and_embedded_source_guards(change):
    model, maps = prefix210_example()
    if change == "rebound":
        model["prefixes"]["biolink"] = "https://example.invalid/fake/"
    elif change == "local-ftp":
        model["prefixes"]["unused"] = "ftp://example.invalid/"
    elif change == "local-case":
        model["prefixes"]["BIOLINK"] = model["prefixes"]["biolink"]
    elif change == "missing-default":
        del model["default_prefix"]
    else:
        model["version"] = "different"
    with pytest.raises(FactReplayError):
        prefix210_run(prefix210_inputs(model, maps))


@pytest.mark.parametrize("reference", ["unknown:type", "UCSC:type", "BAD:KEY:type"])
def test_prefix210_unrelated_record_unknown_or_unsupported_namespace_refused(reference):
    model, maps = prefix210_example()
    model["slots"]["type"]["slot_uri"] = reference
    with pytest.raises(FactReplayError):
        prefix210_run(prefix210_inputs(model, maps))


def test_prefix210_requested_alias_collision_still_refused():
    model, maps = prefix210_example()
    model["slots"]["alias"] = {"slot_uri": "alias:BiologicalProcess", "is_a": "process"}
    with pytest.raises(FactReplayError, match="exactly one"):
        prefix210_run(prefix210_inputs(model, maps))


def test_prefix210_known_unrelated_duplicates_remain_valid():
    model, maps = prefix210_example()
    model["slots"]["another type"] = {"slot_uri": "rdf:type"}
    result = prefix210_run(prefix210_inputs(model, maps))
    assert result["entity"] == "biolink:BiologicalProcess"


def test_prefix210_generated_default_namespace_is_recorded_as_used():
    model, maps = prefix210_example()
    model["default_prefix"] = "fixture"
    model["prefixes"]["fixture"] = "https://example.invalid/generated/"
    model["classes"]["biological process"]["class_uri"] = "biolink:BiologicalProcess"
    result = prefix210_run(prefix210_inputs(model, maps))
    assert {x["prefix"] for x in result["prefix_context"]["used_namespaces"]} == {"biolink", "fixture", "rdf"}


@pytest.mark.parametrize("change", ["entity", "descriptor-version", "fact", "enum-key", "collision-enum"])
def test_prefix210_original_entity_selected_fields_and_enum_guards(change):
    model, maps = prefix210_example()
    if change == "enum-key":
        model["classes"][1] = {"description": "Not an enum key."}
    elif change == "collision-enum":
        model["enums"]["example"]["permissible_values"]["1"] = {"description": "Ambiguous label."}
    inputs = prefix210_inputs(model, maps)
    if change == "entity":
        inputs[1]["entity"] = "biolink:biological_process"
    elif change == "descriptor-version":
        inputs[1]["version"]["value"] = "different"
    elif change == "fact":
        inputs[1]["facts"][0]["expected"] = "different"
    with pytest.raises(FactReplayError):
        prefix210_run(inputs)


@pytest.mark.parametrize("fmt", FORMATS)
def test_actual_named_fact_replayed_without_admission(fmt):
    raw, spec = example(fmt)
    before = deepcopy(spec)
    result = replay_candidate(raw, spec)
    assert result["facts"][0]["value"] == spec["facts"][0]["expected"]
    assert not result["native_profile_admitted"]
    assert not result["scientific_approval"]
    assert not result["source_origin_authenticated"]
    assert not result["complete_definition_coverage"]
    assert result["quotation_or_license_disposition"] == "UNCHANGED_REQUIRES_REGISTERED_PROTOCOL_REVIEW"
    assert spec == before


@pytest.mark.parametrize("fmt", FORMATS)
def test_changed_source_bytes_refused_even_when_fact_unchanged(fmt):
    raw, spec = example(fmt)
    with pytest.raises(FactReplayError, match="bytes changed"):
        replay_candidate(raw + b"\n", spec)


@pytest.mark.parametrize("fmt", FORMATS)
def test_wrong_version_cannot_be_rebound(fmt):
    raw, spec = example(fmt)
    spec["version"]["value"] = "different"
    with pytest.raises(FactReplayError, match="snapshot|version changed"):
        replay_candidate(raw, spec)


@pytest.mark.parametrize("fmt,entity", [
    ("ncbi_taxonomy_xml", "NCBITaxon:43"),
    ("rdfxml_named_axioms", "https://example.invalid/absent"),
    ("obo_term_links", "TEST:43"), ("biolink_model_fields", "biolink:unrelated")])
def test_unrelated_entity_is_not_selected(fmt, entity):
    raw, spec = example(fmt)
    spec["entity"] = entity
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_candidate(raw, spec)


@pytest.mark.parametrize("fmt,field", [
    ("ncbi_taxonomy_xml", "ScientificName"),
    ("rdfxml_named_axioms", "definition"),
    ("obo_term_links", "def"), ("biolink_model_fields", "description")])
def test_text_definition_or_arbitrary_selector_is_not_a_typed_fact(fmt, field):
    raw, spec = example(fmt)
    spec["facts"] = [{"field": field, "expected": "Synthetic prose"}]
    with pytest.raises(FactReplayError, match="prose-only"):
        replay_candidate(raw, spec)


@pytest.mark.parametrize("fmt", FORMATS)
def test_wrong_factual_value_refused(fmt):
    raw, spec = example(fmt)
    spec["facts"][0]["expected"] = ["UNRELATED:1"]
    with pytest.raises(FactReplayError, match="fact differs"):
        replay_candidate(raw, spec)


def repin(raw, spec):
    spec["input_sha256"] = hashlib.sha256(raw).hexdigest()
    if spec["version"]["kind"] == "content_snapshot":
        spec["version"]["value"] = spec["input_sha256"]
    return raw, spec


@pytest.mark.parametrize("fmt", FORMATS)
def test_duplicate_selected_entity_is_ambiguous(fmt):
    raw, spec = example(fmt)
    if fmt == "ncbi_taxonomy_xml":
        raw = raw.replace(b"</TaxaSet>", raw.split(b"<TaxaSet>")[1])
    elif fmt == "rdfxml_named_axioms":
        entity = raw[raw.index(b"<owl:ObjectProperty"):raw.index(b"</owl:ObjectProperty>") + 21]
        raw = raw.replace(b"</rdf:RDF>", entity + b"</rdf:RDF>")
    elif fmt == "obo_term_links":
        raw += b"\n[Term]\nid: TEST:42\n"
    else:
        raw = raw.replace(b"classes: {}", b"classes:\n  capable of:\n    class_uri: biolink:capable_of")
    raw, spec = repin(raw, spec)
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_candidate(raw, spec)


def test_xml_external_or_internal_entities_refused():
    raw, spec = example("ncbi_taxonomy_xml")
    raw = b'<!DOCTYPE TaxaSet [<!ENTITY x SYSTEM "file:///unread">]>' + raw
    raw, spec = repin(raw, spec)
    with pytest.raises(FactReplayError, match="DTD/entity"):
        replay_candidate(raw, spec)


def test_duplicate_taxid_inside_selected_record_is_ambiguous():
    raw, spec = example("ncbi_taxonomy_xml")
    raw = raw.replace(b"<TaxId>42</TaxId>", b"<TaxId>42</TaxId><TaxId>43</TaxId>")
    raw, spec = repin(raw, spec)
    with pytest.raises(FactReplayError, match="exactly one TaxId"):
        replay_candidate(raw, spec)


@pytest.mark.parametrize("original,replacement", [
    (b"<Rank>species</Rank>",
     b"<Rank>species<Extra>not-scalar</Extra>ignored-tail</Rank>"),
    (b"<TaxId>42</TaxId>", b"<TaxId>42<Extra>43</Extra></TaxId>"),
    (b"<ParentTaxId>2</ParentTaxId>",
     b"<ParentTaxId>2<Extra>3</Extra></ParentTaxId>"),
    (b"<LineageEx><Taxon><TaxId>2</TaxId>",
     b"<LineageEx><Taxon><TaxId>2<Extra>3</Extra></TaxId>"),
])
def test_taxonomy_nested_scalar_refused(original, replacement):
    raw, spec = example("ncbi_taxonomy_xml")
    raw, spec = repin(raw.replace(original, replacement), spec)
    with pytest.raises(FactReplayError, match="scalar"):
        replay_candidate(raw, spec)


def test_taxonomy_hidden_matching_id_refused_before_filtering():
    raw, spec = example("ncbi_taxonomy_xml")
    raw = raw.replace(b"</TaxaSet>",
                      b"<Taxon><TaxId>43</TaxId><TaxId>42</TaxId>"
                      b"<ParentTaxId>3</ParentTaxId><Rank>genus</Rank></Taxon></TaxaSet>")
    raw, spec = repin(raw, spec)
    with pytest.raises(FactReplayError, match="exactly one TaxId"):
        replay_candidate(raw, spec)


def test_taxonomy_valid_scalars_with_distinct_unselected_record():
    raw, spec = example("ncbi_taxonomy_xml")
    raw = raw.replace(b"</TaxaSet>",
                      b"<Taxon><TaxId>43</TaxId><ParentTaxId>3</ParentTaxId>"
                      b"<Rank>genus</Rank></Taxon></TaxaSet>")
    raw, spec = repin(raw, spec)
    spec["facts"] = [{"field": "tax_id", "expected": "NCBITaxon:42"},
                     {"field": "rank", "expected": "species"},
                     {"field": "parent_tax_id", "expected": "NCBITaxon:2"},
                     {"field": "lineage_taxids", "expected": ["NCBITaxon:2"]}]
    result = replay_candidate(raw, spec)
    assert [x["value"] for x in result["facts"]] == [
        "NCBITaxon:42", "species", "NCBITaxon:2", ["NCBITaxon:2"]]
    assert not result["native_profile_admitted"]


def test_utf16_is_not_an_alternative_entity_expansion_route():
    raw, spec = example("ncbi_taxonomy_xml")
    raw, spec = repin(raw.decode().encode("utf-16"), spec)
    with pytest.raises(FactReplayError, match="Malformed|UTF-8"):
        replay_candidate(raw, spec)


def test_rdf_blank_node_is_not_silently_dropped():
    raw, spec = example("rdfxml_named_axioms")
    raw = raw.replace(b'<rdfs:subPropertyOf rdf:resource="https://example.invalid/Q"/>',
                      b"<rdfs:subPropertyOf><owl:Restriction/></rdfs:subPropertyOf>")
    raw, spec = repin(raw, spec)
    with pytest.raises(FactReplayError, match="Blank-node"):
        replay_candidate(raw, spec)


def test_duplicate_yaml_key_is_not_last_value_wins():
    raw, spec = example("biolink_model_fields")
    raw += b"version: fixture-1\n"
    raw, spec = repin(raw, spec)
    with pytest.raises(FactReplayError, match="Duplicate mapping key"):
        replay_candidate(raw, spec)


def test_biolink_numeric_enum_labels_preserve_selected_facts():
    raw, spec = example("biolink_model_fields")
    raw += b"enums:\n  PhaseEnum:\n    permissible_values:\n      0:\n      1:\n      2:\n"
    raw, spec = repin(raw, spec)
    before = bytes(raw)
    result = replay_candidate(raw, spec)
    assert result["facts"] == [{"field": "exact_mappings", "value": ["RO:0002215"]}]
    assert raw == before
    assert not result["native_profile_admitted"]


@pytest.mark.parametrize("extra", [
    b"0: invalid-root-key\n",
    b"enums:\n  0:\n    permissible_values:\n      1:\n",
    b"enums:\n  PhaseEnum:\n    0: invalid-enum-field\n",
    b"enums:\n  PhaseEnum:\n    permissible_values:\n      0:\n        1: invalid-value-field\n",
    b"enums:\n  PhaseEnum:\n    permissible_values: &values\n      0:\nother: *values\n",
])
def test_biolink_integer_keys_only_in_named_enum_values(extra):
    raw, spec = example("biolink_model_fields")
    raw, spec = repin(raw + extra, spec)
    with pytest.raises(FactReplayError, match="mapping keys|Integer"):
        replay_candidate(raw, spec)


@pytest.mark.parametrize("values", [
    b"      0:\n      0:\n",
    b"      0:\n      '0':\n",
    b"      <<: {0: null}\n      0: null\n",
])
def test_biolink_duplicate_numeric_enum_labels_refused(values):
    raw, spec = example("biolink_model_fields")
    raw, spec = repin(raw + b"enums:\n  PhaseEnum:\n    permissible_values:\n" + values, spec)
    with pytest.raises(FactReplayError, match="Duplicate"):
        replay_candidate(raw, spec)


def test_biolink_recursive_alias_refused():
    raw, spec = example("biolink_model_fields")
    raw, spec = repin(raw + b"annotations: &loop {next: *loop}\n", spec)
    with pytest.raises(FactReplayError, match="Malformed|Cyclic"):
        replay_candidate(raw, spec)


def test_yaml_boolean_is_not_numeric_zero():
    raw, spec = example("biolink_model_fields")
    spec["facts"] = [{"field": "symmetric", "expected": 0}]
    with pytest.raises(FactReplayError, match="fact differs"):
        replay_candidate(raw, spec)
    spec["facts"][0]["expected"] = False
    assert replay_candidate(raw, spec)["facts"] == [{"field": "symmetric", "value": False}]


def test_obo_false_is_an_actual_fact_not_an_empty_field():
    raw, spec = example("obo_term_links")
    spec["facts"] = [{"field": "is_obsolete", "expected": False}]
    assert replay_candidate(raw, spec)["facts"][0]["value"] is False


def test_missing_release_does_not_become_a_snapshot_without_review():
    raw, spec = example("obo_term_links")
    raw, spec = repin(raw.replace(b"data-version: fixture/1\n", b""), spec)
    with pytest.raises(FactReplayError, match="data-version"):
        replay_candidate(raw, spec)


def test_taxonomy_update_date_does_not_establish_a_release():
    raw, spec = example("ncbi_taxonomy_xml")
    spec["version"] = {"kind": "embedded", "value": "2000-01-01"}
    with pytest.raises(FactReplayError, match="content snapshot"):
        replay_candidate(raw, spec)


@pytest.mark.parametrize("change", ["duplicate", "empty", "extra", "profile", "paper"])
def test_candidate_contract_is_not_an_admission_escape(change):
    raw, spec = example("obo_term_links")
    if change == "duplicate":
        spec["facts"] *= 2
    elif change == "empty":
        spec["facts"] = []
    elif change == "extra":
        spec["native_profile_admitted"] = True
    elif change == "profile":
        spec["profile"] = "edgemech-occurrence-review/v1"
    else:
        spec["format"] = "jats"
    with pytest.raises(FactReplayError):
        replay_candidate(raw, spec)


def test_hash_only_descriptor_cannot_replace_facts():
    raw, spec = example("obo_term_links")
    spec["facts"] = [{"field": "input_sha256", "expected": spec["input_sha256"]}]
    with pytest.raises(FactReplayError, match="prose-only"):
        replay_candidate(raw, spec)


def test_unhashable_format_is_an_explicit_candidate_refusal():
    raw, spec = example("obo_term_links")
    spec["format"] = []
    with pytest.raises(FactReplayError, match="explicit source format"):
        replay_candidate(raw, spec)


# Successor209 uses synthetic local schemas with explicit namespace declarations.
def identity_model(key="biological process", kind="classes"):
    return {
        "id": "https://example.invalid/schema", "version": "fixture-209",
        "default_prefix": "biolink",
        "prefixes": {"biolink": "https://w3id.org/biolink/vocab/"},
        kind: {key: {"is_a": "named thing", "description": "Synthetic selected meaning."}},
    }


def replay_identity(model, entity="biolink:BiologicalProcess"):
    raw = json.dumps(model).encode()
    spec = descriptor(raw, "biolink_model_fields", entity, "is_a", "named thing",
                      {"kind": "embedded", "value": "fixture-209"})
    return replay_candidate(raw, spec)


def test_canonical_class_identity_preserves_original_pascalcase():
    result = replay_identity(identity_model())
    assert result["entity"] == "biolink:BiologicalProcess"
    assert result["facts"] == [{"field": "is_a", "value": "named thing"}]
    assert result["native_profile_admitted"] is result["scientific_approval"] is False


def test_canonical_slot_identity_valid_control():
    assert replay_identity(identity_model("capable of", "slots"),
                           "biolink:capable_of")["entity"] == "biolink:capable_of"


def test_slot_comma_boundary_retains_two_underscores():
    result = replay_identity(identity_model("capable , of", "slots"), "biolink:capable__of")
    assert result["entity"] == "biolink:capable__of"


def test_slot_comma_boundary_refuses_wrong_single_underscore():
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(identity_model("capable , of", "slots"), "biolink:capable_of")


def test_slot_comma_boundary_entries_remain_distinct():
    model = identity_model("capable , of", "slots")
    model["slots"]["capable of"] = {"is_a": "named thing"}
    assert replay_identity(model, "biolink:capable__of")["entity"] == "biolink:capable__of"
    assert replay_identity(model, "biolink:capable_of")["entity"] == "biolink:capable_of"


@pytest.mark.parametrize("key,kind,entity", [
    ("RNA process", "classes", "biolink:RNAProcess"),
    ("  biological__process,  ", "classes", "biolink:BiologicalProcess"),
    ("capable-of", "slots", "biolink:capable_of"),
    ("capable,   of", "slots", "biolink:capable_of"),
])
def test_canonical_identity_uses_distinct_exact_formatting(key, kind, entity):
    assert replay_identity(identity_model(key, kind), entity)["entity"] == entity


@pytest.mark.parametrize("key,entity", [
    ("biological-process", "biolink:BiologicalProcess"),
    ("biological-process", "biolink:Biological_process"),
    ("biological process", "biolink:biological_process"),
    ("RNA process", "biolink:RnaProcess"),
])
def test_class_identity_does_not_rewrite_case_or_hyphens(key, entity):
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(identity_model(key), entity)


@pytest.mark.parametrize("kind,field,key,generated", [
    ("classes", "class_uri", "biological process", "biolink:BiologicalProcess"),
    ("slots", "slot_uri", "capable of", "biolink:capable_of"),
])
@pytest.mark.parametrize("declared", ["biolink:Explicit", "https://w3id.org/biolink/vocab/Explicit"])
def test_explicit_uri_suppresses_generated_fallback(kind, field, key, generated, declared):
    model = identity_model(key, kind)
    model[kind][key][field] = declared
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(model, generated)
    assert replay_identity(model, "biolink:Explicit")["entity"] == "biolink:Explicit"


@pytest.mark.parametrize("second", ["biological_process", "biological, process",
                                    " biological  process ", "BiologicalProcess"])
def test_normalized_class_identity_collision_refuses(second):
    model = identity_model()
    model["classes"][second] = {"is_a": "named thing"}
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(model)


@pytest.mark.parametrize("second", ["capable_of", "capable-of", "capable, of", " capable  of "])
def test_normalized_slot_identity_collision_refuses(second):
    model = identity_model("capable of", "slots")
    model["slots"][second] = {"is_a": "named thing"}
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(model, "biolink:capable_of")


@pytest.mark.parametrize("kind,field,uri", [
    ("classes", "class_uri", "biolink:BiologicalProcess"),
    ("classes", "class_uri", "https://w3id.org/biolink/vocab/BiologicalProcess"),
    ("slots", "slot_uri", "alias:BiologicalProcess"),
])
def test_canonical_uri_alias_collision_refuses(kind, field, uri):
    model = identity_model()
    model["prefixes"]["alias"] = "https://w3id.org/biolink/vocab/"
    model.setdefault(kind, {})["other"] = {field: uri, "is_a": "named thing"}
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(model)


@pytest.mark.parametrize("declared", [
    "http://w3id.org/biolink/vocab/BiologicalProcess",
    "https://w3id.org/biolink/vocab//BiologicalProcess",
    "https://w3id.org/biolink/vocab/BiologicalProcess/",
])
def test_no_http_or_slash_uri_equivalence_is_invented(declared):
    model = identity_model()
    model["classes"]["biological process"]["class_uri"] = declared
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(model)


@pytest.mark.parametrize("value", [None, True, 1, [], {}, "other name"])
def test_explicit_name_disagreement_refuses(value):
    model = identity_model()
    model["classes"]["biological process"]["name"] = value
    with pytest.raises(FactReplayError, match="name differs"):
        replay_identity(model)


def test_same_name_and_local_defining_schema_are_supported():
    model = identity_model()
    model["classes"]["biological process"].update(
        name="biological process", from_schema=model["id"])
    assert replay_identity(model)["entity"] == "biolink:BiologicalProcess"


@pytest.mark.parametrize("value", [None, True, 1, [], {}, "https://example.invalid/import"])
def test_nonlocal_or_malformed_defining_schema_refuses(value):
    model = identity_model()
    model["classes"]["biological process"]["from_schema"] = value
    with pytest.raises(FactReplayError, match="defining schema"):
        replay_identity(model)


@pytest.mark.parametrize("field,value", [
    ("prefixes", None), ("prefixes", {}), ("prefixes", {"biolink": {"prefix_reference": "https://x/"}}),
    ("prefixes", {"biolink": "relative/"}), ("prefixes", {"biolink": True}),
    ("default_prefix", None), ("default_prefix", "absent"),
    ("default_prefix", ["biolink"]),
])
def test_missing_or_unsupported_namespace_refuses(field, value):
    model = identity_model()
    model[field] = value
    with pytest.raises(FactReplayError, match="prefix"):
        replay_identity(model)


def test_declared_default_prefix_alias_and_wrong_namespace():
    model = identity_model()
    model["default_prefix"] = "alias"
    model["prefixes"]["alias"] = model["prefixes"]["biolink"]
    assert replay_identity(model)["entity"] == "biolink:BiologicalProcess"
    model["prefixes"]["alias"] = "https://example.invalid/other/"
    with pytest.raises(FactReplayError, match="exactly one"):
        replay_identity(model)


@pytest.mark.parametrize("namespace", [
    "https://example.invalid/rebound/", "http://w3id.org/biolink/vocab/",
    "https://w3id.org/biolink/vocab", "https://w3id.org/biolink/vocab//",
])
def test_original_biolink_prefix_cannot_be_rebound(namespace):
    model = identity_model()
    model["prefixes"]["biolink"] = namespace
    with pytest.raises(FactReplayError, match="namespace must not be rebound"):
        replay_identity(model)


@pytest.mark.parametrize("kind,field,key,entity", [
    ("classes", "class_uri", "biological process", "biolink:BiologicalProcess"),
    ("slots", "slot_uri", "capable of", "biolink:capable_of"),
])
@pytest.mark.parametrize("value", [None, True, 1, {}, [], "", "relative", "missing:Value"])
def test_malformed_explicit_uri_never_falls_back(kind, field, key, entity, value):
    model = identity_model(key, kind)
    model[kind][key][field] = value
    with pytest.raises(FactReplayError, match="URI|prefix"):
        replay_identity(model, entity)


def test_selected_facts_remain_selected_only_after_identity_resolution():
    model = identity_model()
    raw = json.dumps(model).encode()
    spec = descriptor(raw, "biolink_model_fields", "biolink:BiologicalProcess",
                      "description", "Synthetic selected meaning.",
                      {"kind": "embedded", "value": "fixture-209"})
    with pytest.raises(FactReplayError, match="prose-only"):
        replay_candidate(raw, spec)

