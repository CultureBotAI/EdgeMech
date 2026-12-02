"""Pure, unregistered relation-ID bridge and RO definition-context candidate.

Issues220/228/267;2026-12-01. Actual retained bytes and independently expected
binding/policy pins are required. No namespace expansion, origin authentication,
v1/193/194/195 edit, I/O, source acquisition, quote allocation or native admission.
The explicit namespace-witness representation is prospective, not a registry.
"""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET

from kg_microbe_curation.identity import CurationError

from . import authority_source_binding as original

PROFILE = "edgemech-role-definition-candidate/v0"
BINDING_PROFILE = "edgemech-role-definition-binding-candidate/v0"
POLICY_PROFILE = "edgemech-role-definition-policy-candidate/v0"
BRIDGE_PROFILE = "edgemech-explicit-namespace-witness-candidate/v0"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
XML = "http://www.w3.org/XML/1998/namespace"
DEFINITION = "http://purl.obolibrary.org/obo/IAO_0000115"
IRI = re.compile(r"https?://[^\s<>]+")
SWRL_VARIABLE = re.compile(r"urn:swrl:var#[A-Za-z][A-Za-z0-9_.-]*")
CURIE = re.compile(r"[A-Za-z][A-Za-z0-9_]*:[A-Za-z0-9][A-Za-z0-9_.-]*")
SHA = re.compile(r"[0-9a-f]{64}")
CAPABILITIES = {"identifier_bridge", "definition_context"}
MAX_BYTES = 8 * 1024 * 1024


class RoleDefinitionError(ValueError):
    """Exact prospective role, bridge or restrictive context did not replay."""


def require(ok, message):
    if not ok:
        raise RoleDefinitionError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError) as error:
        raise RoleDefinitionError("Expected finite JSON binding") from error


def closed(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), "Invalid closed " + label)
    return value


def text(value, label):
    require(type(value) is str and 0 < len(value) <= 65536 and bool(value.strip()), "Invalid " + label)
    return value


def identifier(value):
    require(type(value) is str and IRI.fullmatch(value) is not None, "Expected exact absolute IRI")
    return value


def hash_value(value):
    require(type(value) is str and SHA.fullmatch(value) is not None, "Expected independent SHA256")
    return value


def bounded(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "Expected bounded retained bytes")
    return raw


def unique(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, "Duplicate JSON key")
        value[key] = item
    return value


def nonfinite(value):
    raise RoleDefinitionError("Nonfinite JSON value: " + value)


def document(raw, expected):
    require(digest(bounded(raw)) == hash_value(expected), "Pinned document bytes changed")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=nonfinite)
        canonical(value)
        return value
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise RoleDefinitionError("Malformed candidate JSON") from error


def tag(namespace, local):
    return "{" + namespace + "}" + local


def one(values, label):
    require(len(values) == 1, "Expected one " + label)
    return values[0]


def fingerprint(value):
    require(type(value) is str, "Expected exact XML text")
    raw = value.encode()
    return {"sha256": digest(raw), "characters": len(value), "utf8_bytes": len(raw)}


def scalar(node, label):
    require(not list(node) and set(node.attrib) <= {tag(XML, "lang"), tag(RDF, "datatype")},
            "Expected direct scalar " + label)
    return fingerprint(text(node.text, label))


def resource(node, label):
    require(not list(node) and not (node.text or "").strip()
            and set(node.attrib) == {tag(RDF, "resource")}, "Expected direct named " + label)
    return identifier(node.attrib[tag(RDF, "resource")])


def named_identity(node):
    """Index a narrow unrelated SWRL variable without widening role identities."""
    value = node.attrib[tag(RDF, "about")]
    if IRI.fullmatch(value) is not None:
        return identifier(value)
    require(SWRL_VARIABLE.fullmatch(value) is not None,
            "Unsupported unrelated named identity")
    children = list(node)
    require(node.tag == tag(RDF, "Description")
            and set(node.attrib) == {tag(RDF, "about")}
            and not (node.text or "").strip() and len(children) == 1,
            "Expected exact unrelated SWRL variable declaration")
    child = children[0]
    require(child.tag == tag(RDF, "type")
            and resource(child, "SWRL variable type") == "http://www.w3.org/2003/11/swrl#Variable"
            and not (child.tail or "").strip(),
            "Expected exact unrelated SWRL variable type")
    return value


def collection_shape(node):
    """Admit only ordered, bare named members of a property-chain Collection."""
    require(node.tag == tag(OWL, "propertyChainAxiom")
            and node.attrib == {tag(RDF, "parseType"): "Collection"}
            and not (node.text or "").strip()
            and 2 <= len(node) <= 128,
            "Unsupported property-chain Collection shape")
    for child in node:
        require(child.tag == tag(RDF, "Description")
                and set(child.attrib) == {tag(RDF, "about")}
                and not list(child) and not (child.text or "").strip()
                and not (child.tail or "").strip(),
                "Expected bare named Collection member")
        identifier(child.attrib[tag(RDF, "about")])


def node_value(node, depth=0):
    require(depth <= 32, "XML context nesting exceeds bound")
    if node.tag is ET.Comment:
        return {"kind": "comment", "text": fingerprint(node.text or ""),
                "tail": fingerprint(node.tail or "")}
    require(type(node.tag) is str and node.tag.startswith("{"), "Unsupported XML context node")
    allowed = {tag(RDF, name) for name in ("about", "resource", "datatype", "nodeID")} | {tag(XML, "lang")}
    if tag(RDF, "parseType") in node.attrib:
        collection_shape(node)
        allowed.add(tag(RDF, "parseType"))
    require(set(node.attrib) <= allowed, "Unsupported XML context attribute")
    for name, value in node.attrib.items():
        if name in {tag(RDF, name) for name in ("about", "resource", "datatype")}:
            identifier(value)
        else:
            require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", value) is not None,
                    "Invalid controlled XML attribute")
    return {"kind": node.tag, "attributes": dict(sorted(node.attrib.items())),
            "text": fingerprint(node.text or ""), "tail": fingerprint(node.tail or ""),
            "children": [node_value(child, depth + 1) for child in node]}


def reject_hidden_named_context(tree, captured):
    """Allow exact bare references, not hidden same-IRI assertions or type changes.

    This is a syntactic extent boundary, not RDF alias normalization or inference.
    Expanded XML namespace names make spelling aliases follow the same rule.
    """
    about = tag(RDF, "about")
    for node in tree.iter():
        entity = node.get(about)
        if entity in captured and node is not captured[entity]:
            expected = captured[entity]
            require(node.tag in {expected.tag, tag(RDF, "Description")}
                    and set(node.attrib) == {about} and not list(node)
                    and not (node.text or "").strip(),
                    "Substantive out-of-extent named context declaration")


def replay_definition_context(raw: bytes, source_entity: str) -> dict:
    """Compute exact structural context; neither definition meaning nor authority is certified."""
    bounded(raw)
    identifier(source_entity)
    try:
        source = raw.decode("utf-8-sig")
        require("\x00" not in source and not re.search(r"<!\s*(?:DOCTYPE|ENTITY)", source, re.I),
                "DTD/entity/non-UTF8 source refused")
        require(not re.search(r"<\?(?!xml\s)", source), "XML processing instruction refused")
        encoding = re.search(r"<\?xml[^>]*encoding\s*=\s*['\"]([^'\"]+)", source, re.I)
        require(encoding is None or encoding[1].lower() == "utf-8", "Only UTF-8 XML is supported")
        tree = ET.fromstring(source, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
        require(tree.tag == tag(RDF, "RDF"), "Expected RDF/XML root")
        require(sum(1 for _ in tree.iter()) <= 100000, "XML context count exceeds bound")
        require(all(node.tag is not ET.ProcessingInstruction for node in tree.iter()), "XML processing instruction refused")
        ontology = one(tree.findall(tag(OWL, "Ontology")), "direct ontology")
        require(set(ontology.attrib) == {tag(RDF, "about")}, "Expected exact ontology identity")
        ontology_id = identifier(ontology.attrib[tag(RDF, "about")])
        version_nodes = list(ontology.iter(tag(OWL, "versionIRI")))
        version_node = one(version_nodes, "ontology version")
        require(version_node in list(ontology), "Ontology version must be direct")
        version = resource(version_node, "ontology version")
        named = {}
        for node in tree:
            if tag(RDF, "about") in node.attrib:
                entity = named_identity(node)
                require(entity not in named, "Duplicate named RDF entity")
                named[entity] = node
        require(source_entity in named and named[source_entity].tag == tag(OWL, "ObjectProperty"),
                "Selected entity must be the exact direct ObjectProperty")
        selected = named[source_entity]
        definitions = list(selected.iter("{" + DEFINITION.rsplit("/", 1)[0] + "/}" + DEFINITION.rsplit("/", 1)[1]))
        definition = one(definitions, "selected definition")
        require(definition in list(selected), "Selected definition must be direct")
        field_value = scalar(definition, "selected definition")
        links = {}
        for name in ("subPropertyOf", "domain", "range"):
            values = [resource(node, name) for node in selected.findall(tag(RDFS, name))]
            require(len(values) == len(set(values)), "Duplicate restrictive RDF assertion")
            links[name] = values
        # Restrictive selected links are narrow direct named forms. Entire referenced
        # nodes retain nested structure, annotations and all exact text fingerprints.
        context = [{"role": "selected", "entity": source_entity, "node": node_value(selected)}]
        context_nodes = [selected]
        for name, entities in links.items():
            for entity in entities:
                require(entity in named and entity != source_entity, "Missing or cyclic named restrictive context")
                expected_kind = tag(OWL, "ObjectProperty") if name == "subPropertyOf" else tag(OWL, "Class")
                require(named[entity].tag == expected_kind, "Restrictive context entity kind differs")
                context.append({"role": name, "entity": entity, "node": node_value(named[entity])})
                context_nodes.append(named[entity])
        for node in selected:
            if node.tag in {tag(RDFS, "label"), tag(RDFS, "comment")}:
                scalar(node, "selected annotation")
        # Selected axioms must be direct root records in this narrow extent.
        # Scan all locations so an unsupported nested annotation cannot disappear.
        for node in tree.iter(tag(OWL, "Axiom")):
            sources = node.findall(tag(OWL, "annotatedSource"))
            if sources:
                target = resource(one(sources, "axiom annotated source"), "axiom annotated source")
                if target == source_entity:
                    require(node in list(tree), "Unsupported out-of-extent selected axiom")
                    context.append({"role": "selected_axiom", "entity": source_entity, "node": node_value(node)})
                    context_nodes.append(node)
        captured = {item["entity"]: named[item["entity"]] for item in context if item["role"] != "selected_axiom"}
        captured[ontology_id] = ontology
        reject_hidden_named_context(tree, captured)
        resources = {identifier(node.attrib[tag(RDF, "resource")]) for context_node in context_nodes for node in context_node.iter()
                     if tag(RDF, "resource") in node.attrib}
        collection_members = {identifier(child.attrib[tag(RDF, "about")])
                              for context_node in context_nodes
                              for node in context_node.iter(tag(OWL, "propertyChainAxiom"))
                              if node.get(tag(RDF, "parseType")) == "Collection" for child in node}
        external = sorted((resources | collection_members) - {item["entity"] for item in context})
        return {"source_sha256": digest(raw), "source_entity": source_entity,
                "ontology_iri": ontology_id, "version_iri": version,
                "definition": {"property_iri": source_entity, "field_iri": DEFINITION,
                               "value": field_value, "attributes": dict(sorted(definition.attrib.items()))},
                "direct_restrictive_links": links, "context": context,
                "context_sha256": digest(canonical(context)),
                "ontology_context": node_value(ontology),
                "external_references": [{"iri": value, "inspected": False} for value in external],
                "extent": "full_selected_property_and_direct_named_parent_domain_range_nodes_and_selected_axioms"}
    except (UnicodeError, ET.ParseError, RecursionError) as error:
        raise RoleDefinitionError("Malformed or unsupported RDF/XML") from error


def replay_bridge(raw, expected, original_id, source_entity):
    witness = document(raw, expected)
    closed(witness, {"profile", "kind", "identity", "version", "namespace", "entries"}, "bridge witness")
    require(witness["profile"] == BRIDGE_PROFILE and witness["kind"] == "explicit_identifier_binding",
            "Mapping-only or asserted expansion is not an explicit bridge witness")
    for name in ("identity", "version", "namespace"):
        text(witness[name], "bridge " + name)
    require(witness["namespace"] == "RO", "Only the prospective RO namespace boundary is supported")
    entries = witness["entries"]
    require(type(entries) is list and 0 < len(entries) <= 4096, "Expected explicit bounded bridge entries")
    originals, entities = set(), set()
    for entry in entries:
        closed(entry, {"original_id", "source_entity"}, "explicit bridge entry")
        value = entry["original_id"]
        require(type(value) is str and CURIE.fullmatch(value) is not None
                and value.split(":", 1)[0] == witness["namespace"], "Bridge original namespace differs")
        entity = identifier(entry["source_entity"])
        require(value not in originals and entity not in entities, "Ambiguous explicit bridge")
        originals.add(value)
        entities.add(entity)
    matches = [entry for entry in entries if entry["original_id"] == original_id]
    selected = one(matches, "explicit original-ID bridge entry")
    require(selected["source_entity"] == source_entity, "Explicit witnessed source entity differs")
    return {"source_sha256": digest(raw), "identity": witness["identity"], "version": witness["version"],
            "namespace": witness["namespace"], "locator": {"entry_original_id": original_id},
            "entry": dict(selected), "record_count": len(entries), "whole_witness_sha256": digest(canonical(witness))}


def bind_role_definition_candidate(
    *, packet_raw, packet_path, packet_sha256, input_bytes, source_raw, bridge_raw,
    binding_raw, binding_sha256, policy_raw, policy_sha256, explanation,
) -> dict:
    """Bind actual replay to independently caller-pinned candidate review/policy.

    A synthetic namespace witness exercises this interface only. Hash equality
    does not establish registry authority, origin, authorship or registration.
    No original-role identifier is rewritten to its distinct source entity.
    """
    binding = document(binding_raw, binding_sha256)
    policy = document(policy_raw, policy_sha256)
    closed(binding, {"profile", "status", "binding_id", "evidence_id", "packet_binding",
                     "original_field", "original_role", "original_id", "source_entity", "source",
                     "bridge", "definition_replay", "capabilities", "explanation",
                     "version_role", "original_generating_version"}, "reviewed candidate binding")
    closed(policy, {"profile", "status", "binding_sha256", "original_field", "original_role",
                    "bridge", "source_identity", "ontology_iri", "capabilities"}, "caller policy")
    require(binding["profile"] == BINDING_PROFILE and policy["profile"] == POLICY_PROFILE
            and binding["status"] == policy["status"] == "PROPOSED_UNREGISTERED", "Unregistered candidate profiles required")
    require(policy["binding_sha256"] == binding_sha256, "Policy does not bind this reviewed candidate")
    require(binding["original_field"] == policy["original_field"] == "relation"
            and binding["original_role"] == policy["original_role"] == "predicate", "Original relation field/role required")
    for name in ("binding_id", "evidence_id", "original_id"):
        text(binding[name], name)
    try:
        actual_packet = original.derive_source_binding(packet_raw, packet_path=packet_path,
                                                      packet_sha256=packet_sha256, input_bytes=input_bytes)
    except CurationError as error:
        raise RoleDefinitionError(str(error)) from error
    require(canonical(actual_packet) == canonical(binding["packet_binding"]), "Actual original packet closure differs")
    require(binding["original_id"] == actual_packet["original_fields"]["relation"], "Original relation identifier differs")
    source, bridge = binding["source"], binding["bridge"]
    closed(source, {"identity", "reference", "sha256", "ontology_iri", "version_iri"}, "retained source")
    closed(bridge, {"identity", "reference", "sha256", "version", "namespace"}, "retained bridge")
    closed(policy["bridge"], {"identity", "reference", "sha256", "version", "namespace"}, "policy bridge")
    require(bridge == policy["bridge"] and source["identity"] == policy["source_identity"]
            and source["ontology_iri"] == policy["ontology_iri"], "Reviewed source/bridge authority binding differs")
    for item in (source, bridge):
        text(item["identity"], "source identity")
        identifier(item["reference"])
    require(digest(bounded(source_raw)) == hash_value(source["sha256"]), "Reviewed authority source bytes changed")
    copied = {item["sha256"] for item in actual_packet["source_instances"]}
    require(source["sha256"] not in copied and digest(bounded(bridge_raw)) not in copied,
            "Source or bridge is a retained original-source copy")
    require(source["sha256"] != bridge["sha256"], "Bridge witness cannot be the definition document")
    bridge_replay = replay_bridge(bridge_raw, bridge["sha256"], binding["original_id"], binding["source_entity"])
    require(all(bridge_replay[name] == bridge[name] for name in ("identity", "version", "namespace")),
            "Actual bridge identity/version differs")
    definition_replay = replay_definition_context(source_raw, binding["source_entity"])
    require(definition_replay["ontology_iri"] == source["ontology_iri"]
            and definition_replay["version_iri"] == source["version_iri"], "Retained ontology/version differs")
    require(canonical(binding["definition_replay"]) == canonical(definition_replay), "Reviewed definition/context replay differs")
    capabilities = binding["capabilities"]
    require(type(capabilities) is list and capabilities and all(type(v) is str and v in CAPABILITIES for v in capabilities)
            and len(capabilities) == len(set(capabilities)) and capabilities == policy["capabilities"],
            "Unsupported or unreviewed capability")
    require(binding["version_role"] == "inspected_retained_release"
            and binding["original_generating_version"] == "NOT_ESTABLISHED", "Generating version is not established")
    closed(explanation, {"author_id", "authorship", "text"}, "authored explanation")
    closed(binding["explanation"], {"author_id", "authorship", "text_sha256"}, "reviewed explanation")
    text(explanation["text"], "authored explanation")
    text(explanation["author_id"], "declared author")
    require(explanation["authorship"] == binding["explanation"]["authorship"] == "independently_authored_declared"
            and explanation["author_id"] == binding["explanation"]["author_id"]
            and digest(explanation["text"].encode()) == hash_value(binding["explanation"]["text_sha256"]),
            "Reviewed explanation differs")
    return {"profile": PROFILE, "status": "UNQUALIFIED_ROLE_DEFINITION_REPLAY_CANDIDATE",
            "binding_id": binding["binding_id"], "evidence_id": binding["evidence_id"],
            "occurrence_id": actual_packet["occurrence_id"], "packet_binding": actual_packet,
            "original_field": "relation", "original_role": "predicate", "original_id": binding["original_id"],
            "source_entity": binding["source_entity"], "bridge_replay": bridge_replay,
            "definition_replay": definition_replay, "definition_replay_sha256": digest(canonical(definition_replay)),
            "binding_sha256": binding_sha256, "policy_sha256": policy_sha256,
            "declared_explanation": dict(explanation), "replayed_capabilities": list(capabilities),
            "qualified_capabilities": [], "bridge_authority_authenticated": False, "independent_origin": "NOT_ESTABLISHED",
            "original_generating_version": "NOT_ESTABLISHED", "complete_definition_coverage": False,
            "registered_protocol": False, "runtime_admitted": False, "native_capability_enabled": False, "native_admission": False,
            "scientific_approval": False, "calibration_credit": 0, "production_credit": 0, "literal_quote_credit": 0}


# Prospective union representation only. Existing bind/compose dispatch above
# deliberately remains on the v0 replay. Issues220/228/267; 2026-12-02.
UNION_CONTEXT_PROFILE = "edgemech-role-definition-union-context-candidate/v1"
UNION_CONTEXT_EXTENT = (
    "full_selected_property_direct_named_parent_domain_range_and_ordered_"
    "anonymous_union_member_nodes_selected_axioms/v1"
)


def _anonymous_union_members(wrapper):
    """Recognize only a direct selected domain/range anonymous union."""
    require(wrapper.tag in {tag(RDFS, "domain"), tag(RDFS, "range")}
            and not wrapper.attrib and not (wrapper.text or "").strip()
            and not (wrapper.tail or "").strip()
            and len(wrapper) == 1, "Expected closed anonymous domain/range")
    anonymous = wrapper[0]
    require(anonymous.tag == tag(OWL, "Class") and not anonymous.attrib
            and not (anonymous.text or "").strip()
            and not (anonymous.tail or "").strip() and len(anonymous) == 1,
            "Expected one anonymous class")
    union = anonymous[0]
    require(union.tag == tag(OWL, "unionOf")
            and union.attrib == {tag(RDF, "parseType"): "Collection"}
            and not (union.text or "").strip() and not (union.tail or "").strip()
            and 2 <= len(union) <= 128, "Expected bounded explicit union Collection")
    members = []
    for child in union:
        require(child.tag == tag(RDF, "Description")
                and set(child.attrib) == {tag(RDF, "about")}
                and not list(child) and not (child.text or "").strip()
                and not (child.tail or "").strip(), "Expected bare named union member")
        members.append(identifier(child.attrib[tag(RDF, "about")]))
    require(len(set(members)) == len(members), "Duplicate union member")
    return union, members


def _union_context_node_value(node, licensed_unions, depth=0):
    """Fingerprint original XML, admitting only prevalidated union node objects.

    No global collection whitelist expansion: a union in any other captured
    location refuses, even when its children have an otherwise familiar shape.
    """
    require(depth <= 32, "XML context nesting exceeds bound")
    if node.tag is ET.Comment:
        return {"kind": "comment", "text": fingerprint(node.text or ""),
                "tail": fingerprint(node.tail or "")}
    require(type(node.tag) is str and node.tag.startswith("{"),
            "Unsupported XML context node")
    if node.tag == tag(OWL, "unionOf"):
        require(node in licensed_unions, "Union outside selected direct domain/range")
    allowed = {tag(RDF, name) for name in ("about", "resource", "datatype", "nodeID")} | {tag(XML, "lang")}
    if tag(RDF, "parseType") in node.attrib:
        if node in licensed_unions:
            require(node.tag == tag(OWL, "unionOf"), "Licensed union node changed")
        else:
            collection_shape(node)
        allowed.add(tag(RDF, "parseType"))
    require(set(node.attrib) <= allowed, "Unsupported XML context attribute")
    for name, value in node.attrib.items():
        if name in {tag(RDF, name) for name in ("about", "resource", "datatype")}:
            identifier(value)
        else:
            require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", value) is not None,
                    "Invalid controlled XML attribute")
    return {"kind": node.tag, "attributes": dict(sorted(node.attrib.items())),
            "text": fingerprint(node.text or ""), "tail": fingerprint(node.tail or ""),
            "children": [_union_context_node_value(child, licensed_unions, depth + 1)
                         for child in node]}


def replay_definition_context_union_candidate(raw: bytes, source_entity: str) -> dict:
    """Pure prospective replay; no qualification, bind or compose integration.

    Named-only inputs return the exact v0 result. Union-bearing inputs have a
    distinct profile, extent and expression field; they never masquerade as
    conjunctive direct named links or as the old shared-schema representation.
    """
    bounded(raw)
    identifier(source_entity)
    try:
        source = raw.decode("utf-8-sig")
        require("\x00" not in source and not re.search(r"<!\s*(?:DOCTYPE|ENTITY)", source, re.I),
                "DTD/entity/non-UTF8 source refused")
        require(not re.search(r"<\?(?!xml\s)", source), "XML processing instruction refused")
        encoding = re.search(r"<\?xml[^>]*encoding\s*=\s*['\"]([^'\"]+)", source, re.I)
        require(encoding is None or encoding[1].lower() == "utf-8", "Only UTF-8 XML is supported")
        tree = ET.fromstring(source, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
        require(tree.tag == tag(RDF, "RDF"), "Expected RDF/XML root")
        require(sum(1 for _ in tree.iter()) <= 100000, "XML context count exceeds bound")
        require(all(node.tag is not ET.ProcessingInstruction for node in tree.iter()),
                "XML processing instruction refused")
        ontology = one(tree.findall(tag(OWL, "Ontology")), "direct ontology")
        require(set(ontology.attrib) == {tag(RDF, "about")}, "Expected exact ontology identity")
        ontology_id = identifier(ontology.attrib[tag(RDF, "about")])
        version_node = one(list(ontology.iter(tag(OWL, "versionIRI"))), "ontology version")
        require(version_node in list(ontology), "Ontology version must be direct")
        version = resource(version_node, "ontology version")
        named = {}
        for node in tree:
            if tag(RDF, "about") in node.attrib:
                entity = named_identity(node)
                require(entity not in named, "Duplicate named RDF entity")
                named[entity] = node
        require(source_entity in named and named[source_entity].tag == tag(OWL, "ObjectProperty"),
                "Selected entity must be the exact direct ObjectProperty")
        selected = named[source_entity]
        # Preserve exact old-shape success and rejection behavior via v0 dispatch.
        anonymous = [node for name in ("domain", "range")
                     for node in selected.findall(tag(RDFS, name)) if list(node)]
        if not anonymous:
            return replay_definition_context(raw, source_entity)
        definitions = list(selected.iter("{" + DEFINITION.rsplit("/", 1)[0] + "/}" + DEFINITION.rsplit("/", 1)[1]))
        definition = one(definitions, "selected definition")
        require(definition in list(selected), "Selected definition must be direct")
        field_value = scalar(definition, "selected definition")
        expressions, licensed_unions = {}, set()
        for name in ("subPropertyOf", "domain", "range"):
            nodes = selected.findall(tag(RDFS, name))
            items = []
            for node in nodes:
                if list(node):
                    require(name in {"domain", "range"} and len(nodes) == 1,
                            "Anonymous expression mixed with other restrictive assertions")
                    union, members = _anonymous_union_members(node)
                    licensed_unions.add(union)
                    items.append({"kind": "anonymous_union", "members": members})
                else:
                    items.append({"kind": "named", "entity": resource(node, name)})
            require(len({canonical(item) for item in items}) == len(items),
                    "Duplicate restrictive RDF assertion")
            expressions[name] = items
        def value(node):
            return _union_context_node_value(node, licensed_unions)
        context = [{"role": "selected", "entity": source_entity, "node": value(selected)}]
        context_nodes = [selected]
        for name, items in expressions.items():
            for expression_index, item in enumerate(items):
                entities = item["members"] if item["kind"] == "anonymous_union" else [item["entity"]]
                for member_index, entity in enumerate(entities):
                    require(entity in named and entity != source_entity,
                            "Missing or cyclic named restrictive context")
                    expected_kind = tag(OWL, "ObjectProperty") if name == "subPropertyOf" else tag(OWL, "Class")
                    require(named[entity].tag == expected_kind, "Restrictive context entity kind differs")
                    record = {"role": name if item["kind"] == "named" else name + "_union_member",
                              "entity": entity, "node": value(named[entity])}
                    if item["kind"] == "anonymous_union":
                        record.update(expression_index=expression_index, member_index=member_index)
                    context.append(record)
                    context_nodes.append(named[entity])
        for node in selected:
            if node.tag in {tag(RDFS, "label"), tag(RDFS, "comment")}:
                scalar(node, "selected annotation")
        for node in tree.iter(tag(OWL, "Axiom")):
            sources = node.findall(tag(OWL, "annotatedSource"))
            if sources:
                target = resource(one(sources, "axiom annotated source"), "axiom annotated source")
                if target == source_entity:
                    require(node in list(tree), "Unsupported out-of-extent selected axiom")
                    context.append({"role": "selected_axiom", "entity": source_entity, "node": value(node)})
                    context_nodes.append(node)
        captured = {item["entity"]: named[item["entity"]]
                    for item in context if item["role"] != "selected_axiom"}
        captured[ontology_id] = ontology
        reject_hidden_named_context(tree, captured)
        resources = {identifier(node.attrib[tag(RDF, "resource")])
                     for context_node in context_nodes for node in context_node.iter()
                     if tag(RDF, "resource") in node.attrib}
        collection_members = {
            identifier(child.attrib[tag(RDF, "about")])
            for context_node in context_nodes for node in context_node.iter()
            if node.tag == tag(OWL, "propertyChainAxiom") or node in licensed_unions
            if node.get(tag(RDF, "parseType")) == "Collection" for child in node
        }
        external = sorted((resources | collection_members) - {item["entity"] for item in context})
        return {"profile": UNION_CONTEXT_PROFILE, "status": "PROSPECTIVE_UNREGISTERED",
                "source_sha256": digest(raw), "source_entity": source_entity,
                "ontology_iri": ontology_id, "version_iri": version,
                "definition": {"property_iri": source_entity, "field_iri": DEFINITION,
                               "value": field_value, "attributes": dict(sorted(definition.attrib.items()))},
                "direct_restrictive_expressions": expressions, "context": context,
                "context_sha256": digest(canonical(context)), "ontology_context": value(ontology),
                "external_references": [{"iri": item, "inspected": False} for item in external],
                "extent": UNION_CONTEXT_EXTENT,
                "shared_schema_compatibility": "NOT_ESTABLISHED",
                "qualification_issued": False, "native_admission": False}
    except (UnicodeError, ET.ParseError, RecursionError) as error:
        raise RoleDefinitionError("Malformed or unsupported RDF/XML") from error


def verify_definition_context_union_candidate(raw, source_entity, expected_replay):
    """Compare complete caller-retained prospective replay; confer no authority."""
    replay = replay_definition_context_union_candidate(raw, source_entity)
    require(canonical(replay) == canonical(expected_replay),
            "Reviewed prospective union context differs")
    return replay

