"""Offline definition-field/context candidate; issues220/228/267, 2026-11-30.

Inputs: exact authority bytes, closed selectors and separately pinned candidate
registrations. Outputs: computed structural/field/context fingerprints and bound
authored explanation, never source definition prose or native proof admission.
No I/O, acquisition, canonical save, ledger operation or schema installation.
"""
from __future__ import annotations

import json
import re

import yaml

from . import authority_fact_candidate as fact
from . import authority_proof_candidate as binding

PROFILE = "edgemech-authority-definition-candidate/v0"
PREFIX_PROFILE = "edgemech-authority-definition-prefix-context-candidate/v0"
REGISTRATION_PROFILE = "edgemech-authority-definition-registration-candidate/v0"
FORMATS = {"obo_definition": "obo_term_links", "biolink_description": "biolink_model_fields"}
MAX_FIELD = 65536


class DefinitionReplayError(ValueError):
    """A definition selection or its required context does not replay exactly."""


def require(ok, message):
    if not ok:
        raise DefinitionReplayError(message)


def _closed(value, names, label):
    require(type(value) is dict and set(value) == set(names), f"Invalid {label} fields")


def _json(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise DefinitionReplayError("Context must contain finite JSON values") from exc


def _fingerprint(text):
    require(type(text) is str and 0 < len(text) <= MAX_FIELD and bool(text.strip()),
            "Expected a nonempty bounded definition string")
    return {"value_sha256": binding._digest(text.encode("utf-8")),
            "characters": len(text), "utf8_bytes": len(text.encode("utf-8"))}


def _one(values, label):
    require(len(values) == 1, f"Expected one {label}")
    return values[0]


def _identifier(value):
    require(type(value) is str and bool(fact.CURIE.fullmatch(value) or fact.IRI.fullmatch(value)),
            "Invalid definition-context identifier")
    return value


def _string(value):
    """The candidate deliberately accepts only JSON-compatible OBO escapes."""
    try:
        result, end = json.JSONDecoder().raw_decode(value)
    except (ValueError, RecursionError) as exc:
        raise DefinitionReplayError("Malformed quoted OBO literal") from exc
    _fingerprint(result)
    return result, value[end:]


def _comma_parts(value):
    if not value.strip():
        return []
    parts, start, quoted, escaped = [], 0, False, False
    for i, char in enumerate(value):
        if escaped:
            escaped = False
        elif quoted and char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif char == "," and not quoted:
            parts.append(value[start:i].strip())
            start = i + 1
    parts.append(value[start:].strip())
    require(not quoted and not escaped and all(parts), "Malformed OBO reference list")
    return parts


def _obo_definition(value):
    literal, tail = _string(value)
    match = re.fullmatch(r"\s*\[(.*?)\]\s*(?:\{(.*)\})?\s*", tail, re.S)
    require(match is not None, "Expected complete OBO xref/modifier suffix")
    xrefs, modifiers = [], []
    for item in _comma_parts(match[1]):
        pieces = item.split(None, 1)
        entry = {"identifier": _identifier(pieces[0]), "inspected": False}
        if len(pieces) == 2:
            description, remaining = _string(pieces[1])
            require(not remaining.strip(), "Trailing OBO xref data")
            entry["description"] = _fingerprint(description)
        xrefs.append(entry)
    require(len({x["identifier"] for x in xrefs}) == len(xrefs), "Duplicate OBO definition xref")
    for item in _comma_parts(match[2] or ""):
        key, separator, encoded = item.partition("=")
        require(separator == "=", "Malformed OBO modifier")
        key = _identifier(key.strip())
        content, remaining = _string(encoded.strip())
        require(not remaining.strip(), "Trailing OBO modifier data")
        entry = {"key": key, "value": _fingerprint(content)}
        if fact.CURIE.fullmatch(content) or fact.IRI.fullmatch(content):
            entry.update({"reference": content, "inspected": False})
        modifiers.append(entry)
    require(len({x["key"] for x in modifiers}) == len(modifiers), "Duplicate OBO definition modifier")
    return {**_fingerprint(literal), "xrefs": xrefs, "modifiers": modifiers}


def _obo_records(text):
    lines = text.splitlines(keepends=True)
    records, header, current = [], [], None
    for number, raw_line in enumerate(lines):
        line = raw_line.strip()
        if line.startswith("[") and line.endswith("]"):
            if current is not None:
                current["end"] = number
            current = {"kind": line, "start": number, "end": len(lines), "fields": {}}
            records.append(current)
        elif line and not line.startswith("!"):
            require(": " in line, "Malformed OBO context line")
            key, value = line.split(": ", 1)
            if current is None:
                header.append((key, value))
            else:
                current["fields"].setdefault(key, []).append((number, value))
    terms = {}
    for record in records:
        if record["kind"] != "[Term]":
            continue
        identifier = _identifier(_one(record["fields"].get("id", []), "OBO term ID")[1])
        require(identifier not in terms, "Duplicate OBO context term")
        terms[identifier] = record
    return lines, header, terms


def _obo_context(lines, identifier, record, role):
    fields = record["fields"]
    return {
        "role": role, "locator": {"collection": "Term", "key": identifier},
        "raw_sha256": binding._digest("".join(lines[record["start"]:record["end"]]).encode()),
        "field_facts": [{"field": name, "count": len(values),
                         "values_sha256": binding._digest(_json([v for _, v in values]))}
                        for name, values in sorted(fields.items())],
        "direct_parents": [value.split(" ! ", 1)[0] for _, value in fields.get("is_a", [])],
    }


def _extract_obo(text, descriptor):
    selector = descriptor["selector"]
    require(selector == {"collection": "Term", "key": descriptor["entity"], "field": "def"},
            "OBO definition must select the original term, not a parent/category")
    version, named = fact._obo(text, descriptor["entity"])
    lines, header, terms = _obo_records(text)
    selected = terms[descriptor["entity"]]
    number, value = _one(selected["fields"].get("def", []), "selected OBO definition")
    parsed = _obo_definition(value)
    contexts = [_obo_context(lines, descriptor["entity"], selected, "selected")]
    for parent in named["is_a"]:
        require(parent in terms and parent != descriptor["entity"], "Missing or cyclic direct parent context")
        contexts.append(_obo_context(lines, parent, terms[parent], "direct_parent"))
    return version, {
        "definition_field": {"locator": selector, "raw_field_sha256": binding._digest(lines[number].encode()),
                             **parsed},
        "contexts": contexts,
        "header_sha256": binding._digest(_json(header)),
        "mapping_context": {"xrefs": parsed["xrefs"], "modifiers": parsed["modifiers"]},
        "context_extent": "full_selected_stanza_and_all_direct_is_a_parent_stanzas",
    }


def _yaml_node(mapping, key):
    require(isinstance(mapping, yaml.MappingNode), "Expected YAML context mapping")
    return _one([(k, v) for k, v in mapping.value
                 if isinstance(k, yaml.ScalarNode) and k.value == key], "YAML context key")


def _model_context(text, model, tree, collection, key, role):
    entries = model.get(collection)
    require(type(entries) is dict and key in entries and type(entries[key]) is dict,
            "Missing required Biolink context node")
    _, collection_node = _yaml_node(tree, collection)
    key_node, value_node = _yaml_node(collection_node, key)
    record = entries[key]
    return {
        "role": role, "locator": {"collection": collection, "key": key},
        "raw_sha256": binding._digest(text[key_node.start_mark.index:value_node.end_mark.index].encode()),
        "node_sha256": binding._digest(_json(record)),
        "field_facts": [{"field": name, "value_type": type(value).__name__,
                         "value_sha256": binding._digest(_json(value))}
                        for name, value in sorted(record.items())],
    }


def _extract_biolink(text, descriptor, prefix_context=None):
    selector = descriptor["selector"]
    require(type(selector["collection"]) is str and selector["collection"] in {"slots", "classes"}
            and selector["field"] == "description"
            and type(selector["key"]) is str,
            "Biolink selector must retain exact entity without category/alias substitution")
    # Compose marks for aliases point at anchors, not the selected lexical site.
    # Alias provenance is outside this candidate: never claim an empty/misbound span.
    require(not any(isinstance(event, yaml.AliasEvent)
                    for event in yaml.parse(text, Loader=fact.UniqueLoader)),
            "YAML aliases require separate anchor/site provenance")
    # Reuse the source-bound loader, numeric-enum/key/cycle and unique URI guards.
    version, _ = fact._biolink(text, descriptor["entity"], prefix_context)
    model = yaml.load(text, Loader=fact.UniqueLoader)
    fact._biolink_mapping_keys(model)
    tree = yaml.compose(text, Loader=fact.UniqueLoader)
    collection, key = selector["collection"], selector["key"]
    resolved_collection, resolved_key, _ = fact._biolink_entity(model, descriptor["entity"], prefix_context)
    require((collection, key) == (resolved_collection, resolved_key),
            "Biolink selector must retain exact uniquely resolved entity")
    require(type(model.get(collection)) is dict and type(model[collection].get(key)) is dict,
            "Missing selected Biolink node")
    selected = model[collection][key]
    literal = selected.get("description")
    fingerprint = _fingerprint(literal)
    _, collection_node = _yaml_node(tree, collection)
    _, selected_node = _yaml_node(collection_node, key)
    description_key, description_node = _yaml_node(selected_node, "description")
    require(isinstance(description_node, yaml.ScalarNode)
            and description_node.tag == "tag:yaml.org,2002:str", "Description must be a string scalar")
    contexts = [_model_context(text, model, tree, collection, key, "selected")]
    dependencies = []
    for field, target_collection, role in (
        ("is_a", collection, "direct_parent"), ("inverse", "slots", "direct_inverse"),
        ("domain", "classes", "domain"), ("range", "classes", "range"),
    ):
        if field in selected:
            require(type(selected[field]) is str, "Invalid direct Biolink context reference")
            dependencies.append((target_collection, selected[field], role))
    if "mixins" in selected:
        require(type(selected["mixins"]) is list and all(type(x) is str for x in selected["mixins"]),
                "Invalid direct mixin context")
        dependencies.extend((collection, name, "direct_mixin") for name in selected["mixins"])
    if collection == "slots":
        for other, record in model.get("slots", {}).items():
            require(type(record) is dict, "Invalid Biolink slot context")
            if "inverse" in record:
                require(type(record["inverse"]) is str, "Invalid reverse inverse context")
                if record["inverse"] == key:
                    dependencies.append(("slots", other, "reverse_inverse"))
    require(len(set(dependencies)) == len(dependencies), "Duplicate required context")
    for target_collection, name, role in sorted(dependencies):
        require((target_collection, name) != (collection, key), "Cyclic direct Biolink context")
        contexts.append(_model_context(text, model, tree, target_collection, name, role))
    mappings = {}
    for field, values in selected.items():
        if field == "mappings" or field.endswith("_mappings"):
            require(type(values) is list, "Expected mapping reference list")
            refs = [_identifier(value) for value in values]
            require(len(set(refs)) == len(refs), "Duplicate mapping reference")
            mappings[field] = [{"identifier": value, "inspected": False} for value in refs]
    return version, {
        "definition_field": {"locator": selector, **fingerprint,
                             "raw_field_sha256": binding._digest(text[
                                 description_key.start_mark.index:description_node.end_mark.index].encode())},
        "contexts": contexts, "mapping_context": mappings,
        "context_extent": "full_selected_node_direct_parent_mixin_inverse_domain_range_and_reverse_inverse",
    }


def _extract_definition_candidate(raw: bytes, descriptor: dict, *, profile=PROFILE,
                                  prefix_context=None) -> dict:
    """Compute from actual fields; fingerprints alone never establish meaning.

    Definition prose stays in the retained source. Context digests are independently
    derived here, not accepted as evidence of semantic completeness from a caller.
    The returned facts still require a separately pinned explanation/coverage review.
    """
    _closed(descriptor, {"profile", "format", "input_sha256", "entity", "version", "selector"}, "descriptor")
    require(descriptor["profile"] == profile and type(descriptor["format"]) is str
            and descriptor["format"] in FORMATS, "Unsupported definition profile/format; no paper or XML relabel")
    binding._hash(descriptor["input_sha256"], "definition source")
    require(type(raw) is bytes and 0 < len(raw) <= fact.MAX_BYTES
            and binding._digest(raw) == descriptor["input_sha256"], "Definition source bytes changed")
    _closed(descriptor["version"], {"kind", "value"}, "version")
    require(descriptor["version"]["kind"] == "embedded", "Definition requires an inspected embedded release")
    require(type(descriptor["entity"]) is str and 0 < len(descriptor["entity"]) <= 2048,
            "Expected an explicit original entity string")
    require(type(descriptor["version"]["value"]) is str
            and 0 < len(descriptor["version"]["value"]) <= 2048
            and bool(descriptor["version"]["value"].strip()), "Expected an embedded version string")
    _closed(descriptor["selector"], {"collection", "key", "field"}, "selector")
    require(all(type(value) is str and 0 < len(value) <= 2048 and bool(value.strip())
                for value in descriptor["selector"].values()), "Expected explicit selector strings")
    try:
        text = raw.decode("utf-8")
        if prefix_context is not None:
            require(descriptor["format"] == "biolink_description", "Prefix context supports only Biolink")
            version, result = _extract_biolink(text, descriptor, prefix_context)
        else:
            extractor = _extract_obo if descriptor["format"] == "obo_definition" else _extract_biolink
            version, result = extractor(text, descriptor)
    except (fact.FactReplayError, yaml.YAMLError, UnicodeError, RecursionError) as exc:
        raise DefinitionReplayError("Definition source parser refused: " + str(exc)) from exc
    require(version == descriptor["version"]["value"], "Definition embedded version changed")
    return {"profile": profile, "source_sha256": descriptor["input_sha256"],
            "entity": descriptor["entity"], "version": dict(descriptor["version"]), **result,
            "semantic_coverage": "REQUIRES_INDEPENDENT_REVIEW",
            "external_references_inspected": False,
            "original_generating_version": "NOT_ESTABLISHED"}


def extract_definition_candidate(raw: bytes, descriptor: dict) -> dict:
    """Original local-only profile, with no ambient prefix-map adoption."""
    return _extract_definition_candidate(raw, descriptor)


def extract_biolink_prefix_definition(raw: bytes, descriptor: dict, *, prefix_context_raw: bytes,
                                      expected_prefix_context_sha256: str,
                                      prefix_map_bytes: tuple[bytes, ...]) -> dict:
    """Explicit, unregistered prefix-bound definition/context successor."""
    require(type(descriptor) is dict and descriptor.get("profile") == PREFIX_PROFILE
            and descriptor.get("format") == "biolink_description",
            "Explicit Biolink prefix definition profile required")
    try:
        context = fact._prefix_context(raw, prefix_context_raw, expected_prefix_context_sha256,
                                       prefix_map_bytes)
    except fact.FactReplayError as exc:
        raise DefinitionReplayError("Definition prefix context refused: " + str(exc)) from exc
    result = _extract_definition_candidate(raw, descriptor, profile=PREFIX_PROFILE, prefix_context=context)
    return {**result, "prefix_context": fact._prefix_report(context)}


def bind_definition_candidate(
    raw: bytes, binding_registration_raw: bytes, binding_registration_sha256: str,
    packet_binding: dict, binding_sidecar: dict,
    definition_registration_raw: bytes, definition_registration_sha256: str,
) -> dict:
    """Compose unchanged194 guards with a closed, separately pinned195 registration.

    The expected registration digests must come from an independently approved
    context. This function cannot authenticate that context, source origin,
    authorship, completeness of the caller-derived closure or semantic coverage.
    """
    binding._hash(definition_registration_sha256, "definition registration")
    require(type(definition_registration_raw) is bytes
            and 0 < len(definition_registration_raw) <= binding.MAX_REGISTRATION_BYTES
            and binding._digest(definition_registration_raw) == definition_registration_sha256,
            "Definition registration bytes changed")
    try:
        registration = json.loads(definition_registration_raw.decode("utf-8"),
                                  object_pairs_hook=binding._unique, parse_constant=binding._nonfinite)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise DefinitionReplayError("Malformed definition registration") from exc
    _closed(registration, {"profile", "registration_id", "status", "binding_registration_sha256",
                           "binding_sidecar_sha256", "descriptor", "expected_replay",
                           "semantic_coverage"}, "definition registration")
    require(registration["profile"] == REGISTRATION_PROFILE
            and registration["status"] == "PROPOSED_UNREGISTERED"
            and registration["semantic_coverage"] == "REQUIRES_INDEPENDENT_REVIEW",
            "Definition registration is not an admission or semantic approval")
    binding._text(registration["registration_id"], "definition registration ID")
    require(registration["binding_registration_sha256"] == binding_registration_sha256
            and registration["binding_sidecar_sha256"] == binding._digest(_json(binding_sidecar)),
            "Definition predecessor registration/sidecar changed")
    previous = binding.bind_authority_proof_candidate(
        raw, binding_registration_raw, binding_registration_sha256, packet_binding, binding_sidecar)
    descriptor = registration["descriptor"]
    require(type(descriptor) is dict and type(descriptor.get("format")) is str
            and descriptor["format"] in FORMATS
            and FORMATS[descriptor["format"]] == binding_sidecar["descriptor"]["format"]
            and descriptor.get("entity") == previous["entity"]
            and descriptor.get("input_sha256") == previous["source_sha256"]
            and binding._json_equal(descriptor.get("version"), previous["version"]),
            "Definition descriptor differs from exact original entity/source binding")
    replay = extract_definition_candidate(raw, descriptor)
    require(binding._json_equal(replay, registration["expected_replay"]),
            "Definition field or independently derived required context differs")
    return {**previous, "status": "CANDIDATE_DEFINITION_REPLAY_ONLY", "definition_profile": PROFILE,
            "definition_registration_id": registration["registration_id"],
            "definition_registration_sha256": definition_registration_sha256,
            "definition_replay": replay, "verified_definition_fields": 1,
            "semantic_coverage": "REQUIRES_INDEPENDENT_REVIEW"}
