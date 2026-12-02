"""Replay a proposed structured authority fact without admitting a native proof.

Purpose/date: candidate for issue220, authoring repair267, and provenance228,
2026-11-30. Inputs are explicit retained bytes and an exact candidate descriptor.
Output is a factual replay result only. No file/network writes, quote allocation,
scientific approval, protocol registration, or occurrence-review integration.
"""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET

import yaml

PROFILE = "edgemech-authority-fact-candidate/v0"
PREFIX_PROFILE = "edgemech-authority-fact-prefix-context-candidate/v0"
PREFIX_CONTEXT_PROFILE = "edgemech-biolink-prefix-context/v1"
PREFIX_POLICY = "declared-maps-first-wins-local-override/v1"
PREFIX_MAP_NAMES = {"obo_context", "idot_context", "monarch_context", "semweb_context"}
MAX_BYTES = 16 * 1024 * 1024
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
CURIE = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*:[A-Za-z0-9_.-]+")
IRI = re.compile(r"https?://[^\s<>]+")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9 _-]{0,119}")


class FactReplayError(ValueError):
    """A candidate does not replay its exact bounded source facts."""


def require(condition, message):
    if not condition:
        raise FactReplayError(message)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate mapping key: {key}")
        result[key] = value
    return result


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate keys, including keys introduced by a merge."""


def _mapping(loader, node):
    loader.flatten_mapping(node)
    pairs = []
    for key, value in node.value:
        parsed_key = loader.construct_object(key, deep=True)
        require(isinstance(parsed_key, str) or type(parsed_key) is int,
                "YAML mapping keys must be strings or integer enum labels")
        pairs.append((parsed_key, loader.construct_object(value, deep=True)))
    return unique_keys(pairs)


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def _xml(text):
    require(not re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I),
            "DTD/entity declarations are not candidate facts")
    return ET.fromstring(text)


def _one(items, what):
    require(len(items) == 1, f"Expected exactly one {what}")
    return items[0]


def _identifier(value, pattern=CURIE):
    require(isinstance(value, str) and pattern.fullmatch(value), "Invalid factual identifier")
    return value



TAXASET_DOCTYPE = (
    '<!DOCTYPE TaxaSet PUBLIC "-//NLM//DTD Taxon, 14th January 2002//EN" '
    '"https://www.ncbi.nlm.nih.gov/entrez/query/DTD/taxon.dtd">'
)


def _taxonomy_xml(text):
    """Accept one exact external TaxaSet declaration without resolving its DTD.

    Only the taxonomy path uses this exception. Internal subsets, entities and
    alternate declarations remain refused; ElementTree receives unchanged text.
    Its default parser has no external-entity resolver.
    """
    declarations = list(re.finditer(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I))
    if not declarations:
        return _xml(text)
    require(len(declarations) == 1,
            "DTD/entity declarations outside the exact TaxaSet boundary")
    prefix = re.match(r"\A(?:<\?xml\s+[^?]*\?>\s*)?\s*" + re.escape(TAXASET_DOCTYPE), text)
    require(prefix is not None
            and declarations[0].start() == prefix.end() - len(TAXASET_DOCTYPE),
            "DTD/entity declaration is not the exact external TaxaSet prolog")
    return ET.fromstring(text)




def _taxonomy(text, entity):
    require(re.fullmatch(r"NCBITaxon:[1-9][0-9]*", entity), "Expected original NCBI taxon ID")
    tree = _taxonomy_xml(text)
    require(tree.tag == "TaxaSet", "Not an NCBI TaxaSet")
    taxid = entity.split(":")[1]
    def scalar(record, tag):
        element = _one(record.findall(tag), tag)
        require(not list(element) and not element.attrib,
                f"Expected plain scalar {tag}")
        return element.text
    records = []
    for record in tree.findall("Taxon"):
        identifier = scalar(record, "TaxId")
        require(isinstance(identifier, str) and re.fullmatch(r"[1-9][0-9]*", identifier),
                "Invalid top-level taxon ID")
        if identifier == taxid:
            records.append(record)
    taxon = _one(records, "top-level taxon")
    rank = scalar(taxon, "Rank")
    require(isinstance(rank, str) and re.fullmatch(r"[a-z]+(?: [a-z]+){0,2}", rank),
            "Invalid controlled taxon rank")
    parent = scalar(taxon, "ParentTaxId")
    require(isinstance(parent, str) and re.fullmatch(r"[1-9][0-9]*", parent),
            "Invalid parent taxon ID")
    lineage = []
    for node in taxon.findall("LineageEx/Taxon"):
        value = scalar(node, "TaxId")
        require(isinstance(value, str) and re.fullmatch(r"[1-9][0-9]*", value),
                "Invalid lineage taxon ID")
        lineage.append("NCBITaxon:" + value)
    require(len(lineage) == len(set(lineage)), "Duplicate lineage taxon")
    return None, {"tax_id": entity, "rank": rank, "parent_tax_id": "NCBITaxon:" + parent,
                  "lineage_taxids": lineage}


def _rdf(text, entity):
    _identifier(entity, IRI)
    tree = _xml(text)
    require(tree.tag == "{" + RDF + "}RDF", "Not RDF/XML")
    ontology = _one(tree.findall("{" + OWL + "}Ontology"), "ontology")
    version = _one(ontology.findall("{" + OWL + "}versionIRI"), "ontology version")
    version = _identifier(version.get("{" + RDF + "}resource"), IRI)
    records = [x for x in tree if x.get("{" + RDF + "}about") == entity]
    record = _one(records, "authority entity")
    allowed_types = {"{" + OWL + "}" + x for x in ("Class", "ObjectProperty",
                                                   "DatatypeProperty", "NamedIndividual")}
    require(record.tag in allowed_types | {"{" + RDF + "}Description"},
            "Unsupported RDF entity type")
    fields = {}
    tags = {"sub_class_of": RDFS + "subClassOf", "sub_property_of": RDFS + "subPropertyOf",
            "domain": RDFS + "domain", "range": RDFS + "range",
            "equivalent_class": OWL + "equivalentClass", "rdf_types": RDF + "type"}
    for field, tag in tags.items():
        values = []
        for child in record.findall("{" + tag.rsplit("#", 1)[0] + "#}" + tag.rsplit("#", 1)[1]):
            require(not list(child) and not (child.text or "").strip()
                    and set(child.attrib) == {"{" + RDF + "}resource"},
                    "Blank-node/literal RDF assertion needs a separate explicit representation")
            values.append(_identifier(child.get("{" + RDF + "}resource"), IRI))
        if field == "rdf_types" and record.tag in allowed_types:
            values.append(OWL + record.tag.split("}")[1])
        require(len(values) == len(set(values)), "Duplicate RDF assertion")
        fields[field] = sorted(values)
    return version, fields


def _obo(text, entity):
    _identifier(entity)
    header, records, current = {}, [], None
    for original in text.splitlines():
        line = original.strip()
        if not line or line.startswith("!"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = {"_kind": [line]}
            records.append(current)
            continue
        require(": " in line, "Malformed OBO field")
        key, value = line.split(": ", 1)
        (header if current is None else current).setdefault(key, []).append(value)
    version = _one(header.get("data-version", []), "OBO data-version")
    matching = [x for x in records if x.get("_kind") == ["[Term]"] and entity in x.get("id", [])]
    record = _one(matching, "OBO term")
    require(record["id"] == [entity], "Duplicate OBO term ID")
    fields = {"id": entity}
    for field in ("is_a", "alt_id"):
        values = [_identifier(x.split(" ! ", 1)[0]) for x in record.get(field, [])]
        require(len(values) == len(set(values)), "Duplicate OBO assertion")
        fields[field] = sorted(values)
    obsolete = record.get("is_obsolete", ["false"])
    require(len(obsolete) == 1 and obsolete[0] in ("true", "false"), "Invalid obsolete flag")
    fields["is_obsolete"] = obsolete[0] == "true"
    return version, fields


def _biolink_mapping_keys(value, path=(), active=None):
    """Preserve integer enum labels without admitting them as model field names."""
    if not isinstance(value, (dict, list)):
        return
    active = set() if active is None else active
    require(id(value) not in active, "Cyclic model aliases are unsupported")
    active.add(id(value))
    try:
        if isinstance(value, dict):
            enum_values = (len(path) == 3 and path[0] == "enums"
                           and isinstance(path[1], str) and path[2] == "permissible_values")
            require(all(isinstance(key, str) or (enum_values and type(key) is int)
                        for key in value), "Integer mapping keys require named enum values")
            labels = [str(key) for key in value]
            require(len(labels) == len(set(labels)), "Duplicate model key label")
            for key, child in value.items():
                _biolink_mapping_keys(child, path + (key,), active)
        else:
            for index, child in enumerate(value):
                _biolink_mapping_keys(child, path + (index,), active)
    finally:
        active.remove(id(value))


def _local_biolink_prefixes(model):
    """Validate the unchanged local HTTP(S) declaration boundary."""
    prefixes = model.get("prefixes")
    require(type(prefixes) is dict and prefixes, "Explicit local prefix mapping required")
    for prefix, namespace in prefixes.items():
        require(type(prefix) is str and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", prefix)
                and type(namespace) is str and IRI.fullmatch(namespace),
                "Unsupported local prefix declaration")
    default = model.get("default_prefix")
    require(type(default) is str and default in prefixes and "biolink" in prefixes,
            "Explicit declared default and Biolink prefixes required")
    require(prefixes["biolink"] == "https://w3id.org/biolink/vocab/",
            "Original Biolink namespace must not be rebound")
    return prefixes, default


def _prefix_context(raw, manifest_raw, expected_sha256, map_bytes):
    """Derive a context only from full, independently pinned explicit inputs."""
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "Expected bounded model bytes")
    require(type(manifest_raw) is bytes and 0 < len(manifest_raw) <= 65536,
            "Expected bounded explicit prefix context")
    require(type(expected_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha256)
            and hashlib.sha256(manifest_raw).hexdigest() == expected_sha256,
            "Independent prefix-context pin differs")

    def invalid(value):
        raise FactReplayError("Nonfinite prefix-context JSON: " + value)

    try:
        manifest = json.loads(manifest_raw, object_pairs_hook=unique_keys, parse_constant=invalid)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise FactReplayError("Malformed prefix-context JSON") from exc
    require(type(manifest) is dict and set(manifest) == {
        "profile", "input_sha256", "version", "policy", "maps"}, "Closed prefix-context fields required")
    require(manifest["profile"] == PREFIX_CONTEXT_PROFILE and manifest["policy"] == PREFIX_POLICY,
            "Unsupported prefix-context profile or policy")
    require(manifest["input_sha256"] == hashlib.sha256(raw).hexdigest(), "Prefix context binds another model")
    version = manifest["version"]
    require(type(version) is dict and set(version) == {"kind", "value"}
            and version["kind"] == "embedded" and type(version["value"]) is str
            and 0 < len(version["value"]) <= 2048, "Exact embedded context version required")
    maps = manifest["maps"]
    require(type(maps) is list and 0 < len(maps) <= 4 and type(map_bytes) is tuple
            and len(map_bytes) == len(maps), "Exact ordered map tuple required")
    names, parsed_maps = [], []
    for item, payload in zip(maps, map_bytes, strict=True):
        require(type(item) is dict and set(item) == {"name", "sha256"}, "Closed map pin required")
        name = item["name"]
        require(type(name) is str and name in PREFIX_MAP_NAMES and name not in names,
                "Unknown or repeated map name")
        require(type(item["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
                and type(payload) is bytes and 0 < len(payload) <= 1024 * 1024
                and hashlib.sha256(payload).hexdigest() == item["sha256"], "Complete raw map digest differs")
        try:
            data = json.loads(payload, object_pairs_hook=unique_keys, parse_constant=invalid)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise FactReplayError("Malformed prefix-map JSON") from exc
        require(type(data) is dict and set(data) == {"@context"} and type(data["@context"]) is dict
                and 0 < len(data["@context"]) <= 4096, "Unsupported map object shape")
        for key, value in data["@context"].items():
            require(type(key) is str and key.isascii() and len(key) <= 256
                    and type(value) is str and 0 < len(value) <= 4096,
                    "Expected bounded ASCII keys and scalar namespace strings")
            require(key != "_", "Blank-node namespace context requires a separate representation")
        names.append(name)
        parsed_maps.append(data["@context"])
    try:
        text = raw.decode("utf-8-sig")
        require("\x00" not in text, "Only UTF-8 source text is supported")
        model = yaml.load(text, Loader=UniqueLoader)
        require(type(model) is dict, "Not a Biolink mapping")
        _biolink_mapping_keys(model)
    except (UnicodeError, yaml.YAMLError, RecursionError) as exc:
        raise FactReplayError("Malformed Biolink prefix-context source") from exc
    require(type(model.get("default_curi_maps")) is list and model["default_curi_maps"] == names,
            "Declared map order differs from pinned context")
    require(model.get("version") == version["value"], "Context embedded version differs")
    local, _ = _local_biolink_prefixes(model)
    require(len({key.lower() for key in local}) == len(local),
            "Case-equivalent local declarations require a separate explicit representation")
    effective, entries = {}, []
    for name, table in zip(names, parsed_maps, strict=True):
        for key, value in table.items():
            record = {"map": name, "prefix": key, "namespace": value}
            if key == "":
                record["status"] = "DEFAULT_NOT_INCLUDED"
            elif not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.%()-]*", key):
                record["status"] = "INVALID_ASCII_NCNAME_NOT_RESOLVABLE"
            elif key.lower() in effective:
                record.update(status="EARLIER_MAP_RETAINED", previous=dict(effective[key.lower()]))
            else:
                record["status"] = "MAP_ENTRY"
                effective[key.lower()] = {"prefix": key, "namespace": value, "origin": name}
            entries.append(record)
    for key, value in local.items():
        previous = effective.get(key.lower())
        entries.append({"prefix": key, "namespace": value, "status": "LOCAL_ASSIGNED_AFTER_MAPS",
                        "previous": None if previous is None else dict(previous)})
        effective[key.lower()] = {"prefix": key, "namespace": value, "origin": "source_local"}
    return {"manifest_sha256": expected_sha256, "manifest": manifest, "entries": entries,
            "effective": effective, "used": set()}


def _prefix_report(context):
    effective_raw = json.dumps(context["effective"], sort_keys=True, ensure_ascii=False,
                               allow_nan=False, separators=(",", ":")).encode()
    return {"profile": PREFIX_CONTEXT_PROFILE, "manifest_sha256": context["manifest_sha256"],
            "manifest": context["manifest"], "entry_accounting": context["entries"],
            "effective_namespaces_sha256": hashlib.sha256(effective_raw).hexdigest(),
            "used_namespaces": [context["effective"][key] for key in sorted(context["used"])],
            "unused_unsupported_namespaces": [item for key, item in sorted(context["effective"].items())
                                               if key not in context["used"] and not IRI.fullmatch(item["namespace"])],
            "historical_generating_runtime_established": False, "native_admission": False}


def _biolink_entity(model, entity, prefix_context=None):
    require(re.fullmatch(r"biolink:[A-Za-z][A-Za-z0-9_]*", entity), "Expected Biolink identifier")
    prefixes, default = _local_biolink_prefixes(model)

    def uri(value):
        require(type(value) is str and bool(value), "Explicit entity URI must be a scalar")
        if IRI.fullmatch(value):
            return value
        require(CURIE.fullmatch(value), "Unsupported explicit entity URI")
        prefix, token = value.split(":", 1)
        if prefix_context is not None:
            entry = prefix_context["effective"].get(prefix.lower())
            require(entry is not None, "Entity URI uses an undeclared prefix")
            require(IRI.fullmatch(entry["namespace"]), "Used external namespace is outside HTTP(S) contract")
            prefix_context["used"].add(prefix.lower())
            return entry["namespace"] + token
        require(prefix in prefixes, "Entity URI uses an undeclared prefix")
        return prefixes[prefix] + token

    requested = uri(entity)
    candidates = []
    for kind in ("slots", "classes"):
        entries = model.get(kind, {})
        require(isinstance(entries, dict), "Invalid Biolink entity collection")
        for key, record in entries.items():
            require(type(key) is str and 0 < len(key) <= 120 and bool(key.strip())
                    and re.fullmatch(r"[A-Za-z0-9_,\s-]+", key),
                    "Unsupported local entity name")
            require(type(record) is dict, "Invalid Biolink entity")
            require("name" not in record or record["name"] == key,
                    "Explicit entity name differs from mapping key")
            if "from_schema" in record:
                require(type(model.get("id")) is str and IRI.fullmatch(model["id"])
                        and type(record["from_schema"]) is str
                        and record["from_schema"] == model["id"],
                        "Nonlocal or unsupported defining schema")
            explicit = "class_uri" if kind == "classes" else "slot_uri"
            if explicit in record:
                identity = uri(record[explicit])
            else:
                # Pinned LinkML formatting; do not apply slot hyphen rules to classes.
                name = key.strip().replace(",", "")
                if kind == "classes":
                    words = re.sub(r"_+", " ", name).split()
                    token = "".join(word[0].upper() + word[1:] for word in words)
                else:
                    token = re.sub(r"\s+", "_", key.strip()).replace(",", "").replace("-", "_")
                require(bool(token), "Empty generated entity identity")
                if prefix_context is not None:
                    prefix_context["used"].add(default.lower())
                identity = prefixes[default] + token
            if identity == requested:
                candidates.append((kind, key, record))
    return _one(candidates, "Biolink entity")


def _biolink(text, entity, prefix_context=None):
    model = yaml.load(text, Loader=UniqueLoader)
    require(isinstance(model, dict), "Not a Biolink mapping")
    _biolink_mapping_keys(model)
    version = model.get("version")
    require(isinstance(version, str) and bool(version), "Missing Biolink version")
    _, _, record = _biolink_entity(model, entity, prefix_context)
    fields = {}
    for name in ("is_a", "domain", "range"):
        if name in record:
            value = record[name]
            require(isinstance(value, str) and NAME.fullmatch(value), "Invalid model name")
            fields[name] = value
    for name in ("mixins", "exact_mappings", "close_mappings"):
        if name in record:
            values = record[name]
            require(isinstance(values, list) and all(isinstance(x, str) for x in values),
                    "Expected an explicit identifier/name list")
            pattern = NAME if name == "mixins" else CURIE
            require(all(pattern.fullmatch(x) for x in values), "Invalid model mapping")
            require(len(values) == len(set(values)), "Duplicate model mapping")
            fields[name] = sorted(values)
    for name in ("symmetric", "transitive"):
        if name in record:
            require(type(record[name]) is bool, "Expected boolean model property")
            fields[name] = record[name]
    return version, fields


PARSERS = {"ncbi_taxonomy_xml": _taxonomy, "rdfxml_named_axioms": _rdf,
           "obo_term_links": _obo, "biolink_model_fields": _biolink}


def _replay_candidate(raw: bytes, descriptor: dict, *, profile=PROFILE, prefix_context=None) -> dict:
    """Verify typed source statements, without native or semantic admission.

    A digest binds bytes, not source origin. Entity/field replay supplies only
    the named facts; it does not establish complete identity/definition coverage.
    Prose definitions and literature snippets are deliberately unsupported here.
    """
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "Expected bounded retained bytes")
    require(isinstance(descriptor, dict) and set(descriptor) == {
        "profile", "format", "input_sha256", "entity", "version", "facts", "explanation"},
        "Invalid candidate descriptor fields")
    require(descriptor["profile"] == profile, "Candidate profile mismatch")
    actual_hash = hashlib.sha256(raw).hexdigest()
    require(descriptor["input_sha256"] == actual_hash, "Retained source bytes changed")
    require(isinstance(descriptor["format"], str), "Expected explicit source format")
    parser = PARSERS.get(descriptor["format"])
    require(parser is not None, "Unsupported candidate source format")
    entity = descriptor["entity"]
    require(isinstance(entity, str), "Missing entity")
    version = descriptor["version"]
    require(isinstance(version, dict) and set(version) == {"kind", "value"},
            "Invalid version binding")
    require(isinstance(descriptor["explanation"], str)
            and bool(descriptor["explanation"].strip()), "Missing independent explanation")
    facts = descriptor["facts"]
    require(isinstance(facts, list) and 0 < len(facts) <= 16, "Expected bounded fact selection")
    try:
        text = raw.decode("utf-8-sig")
        require("\x00" not in text, "Only UTF-8 source text is supported")
        if prefix_context is None:
            embedded, available = parser(text, entity)
        else:
            require(descriptor["format"] == "biolink_model_fields", "Prefix context supports only Biolink")
            embedded, available = _biolink(text, entity, prefix_context)
    except (UnicodeError, ET.ParseError, yaml.YAMLError, RecursionError) as exc:
        raise FactReplayError("Malformed or unsupported authority source") from exc
    if embedded is None:
        require(version == {"kind": "content_snapshot", "value": actual_hash},
                "Unversioned authority requires an explicit content snapshot, not a claimed release")
    else:
        require(version == {"kind": "embedded", "value": embedded}, "Authority version changed")
    seen, verified = set(), []
    for fact in facts:
        require(isinstance(fact, dict) and set(fact) == {"field", "expected"},
                "Invalid fact descriptor")
        field = fact["field"]
        require(isinstance(field, str) and field not in seen and field in available,
                "Unknown, duplicate or prose-only fact selector")
        seen.add(field)
        actual = available[field]
        require(actual not in (None, "", []), "Empty field does not establish an authority fact")
        try:
            same = json.dumps(actual, sort_keys=True, allow_nan=False) == json.dumps(
                fact["expected"], sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise FactReplayError("Invalid expected factual value") from exc
        require(same, "Selected authority fact differs")
        verified.append({"field": field, "value": actual})
    return {"profile": profile, "status": "CANDIDATE_FACT_REPLAY_ONLY",
            "input_sha256": actual_hash, "format": descriptor["format"], "entity": entity,
            "version": dict(version), "facts": verified, "explanation": descriptor["explanation"],
            "source_origin_authenticated": False, "complete_definition_coverage": False,
            "native_profile_admitted": False, "scientific_approval": False,
            "quotation_or_license_disposition": "UNCHANGED_REQUIRES_REGISTERED_PROTOCOL_REVIEW"}


def replay_candidate(raw: bytes, descriptor: dict) -> dict:
    """Original local-only profile; no ambient or submitted prefix-map context."""
    return _replay_candidate(raw, descriptor)


def replay_biolink_prefix_candidate(raw: bytes, descriptor: dict, *, prefix_context_raw: bytes,
                                   expected_prefix_context_sha256: str,
                                   prefix_map_bytes: tuple[bytes, ...]) -> dict:
    """Explicit unregistered successor; exact map bindings grant no authority."""
    require(type(descriptor) is dict and descriptor.get("profile") == PREFIX_PROFILE
            and descriptor.get("format") == "biolink_model_fields", "Explicit Biolink prefix fact profile required")
    context = _prefix_context(raw, prefix_context_raw, expected_prefix_context_sha256, prefix_map_bytes)
    result = _replay_candidate(raw, descriptor, profile=PREFIX_PROFILE, prefix_context=context)
    return {**result, "prefix_context": _prefix_report(context)}
