"""Prospective v3 category integration, not a registered native profile.

Issues220/228/267;2026-12-01. Exact retained inputs and independently frozen
caller anchors drive unchanged literal replay, authority composition and shared
canonical validation/storage. No CLI, acquisition, v1 modification or admission.
Only synthetic fixtures may exercise SAVE until a separate runtime is admitted.
"""
from __future__ import annotations

import json
from copy import deepcopy
from importlib import metadata
from importlib.resources import files
from pathlib import Path

from kg_microbe_governance.artifacts.scripts import record_review
from kg_microbe_reviews import ReviewError, read_review, save_review, validate_review

from . import authority_category_witness_composition as category_composition
from . import authority_role_witness_composition as role_composition
from . import authority_source_binding as closure
from . import authority_witness_composition as composition
from . import literature_cache, pins
from . import occurrence_review as literal
from .storage import parquet

PROFILE = "edgemech-occurrence-review/v3-category-candidate"
ANCHOR_PROFILE = "edgemech-occurrence-v3-category-caller-anchors/v0"
RUNTIME_PROFILE = "edgemech-occurrence-v3-category-implementation/v0"
STRUCTURED = "authority_facts"
ROLE_STRUCTURED = "authority_role_definition"
CATEGORY_STRUCTURED = "authority_biolink_category"
FIELDS = {"subject_node": ("subject",), "object_node": ("object",),
          "relation": ("predicate", "relation")}
ANCHOR_FIELDS = {"profile", "review_sha256", "packet", "proofs", "source_inputs", "evidence",
                 "policy", "protocol", "protocol_id", "runtime", "runtime_sha256",
                 "composition_runtime", "composition_runtime_sha256", "role_qualification_policy",
                 "role_composition_runtime", "role_composition_runtime_sha256",
                 "category_qualification_policy", "category_composition_runtime",
                 "category_composition_runtime_sha256"}


UNION_PROFILE = "edgemech-occurrence-review/v3-category-role-union-candidate/v1"
UNION_ANCHOR_PROFILE = "edgemech-occurrence-v3-category-role-union-caller-anchors/v1-candidate"
UNION_RUNTIME_PROFILE = "edgemech-occurrence-v3-category-role-union-implementation/v1-candidate"
UNION_ROLE_STRUCTURED = "authority_role_union_definition"
UNION_ANCHORS = {"role_union_qualification_policy", "role_union_composition_runtime",
                 "role_union_composition_runtime_sha256"}


def _profile(review_profile):
    _require(review_profile in (PROFILE, UNION_PROFILE), "Unknown fixed v3 review profile")
    return review_profile == UNION_PROFILE


def _union_composition():
    # Fixed opt-in import only. Missing candidate resources never fall back to v0.
    try:
        from . import authority_role_union_witness_composition
    except ImportError as error:
        raise ReviewError("Selected union implementation/resources unavailable") from error
    return authority_role_union_witness_composition


def role_kinds(review_profile=PROFILE):
    union = _profile(review_profile)
    return {ROLE_STRUCTURED, UNION_ROLE_STRUCTURED} if union else {ROLE_STRUCTURED}


def _require(condition, message):
    if not condition:
        raise ReviewError(message)


def _canonical(value):
    try:
        return composition._canonical(value)
    except composition.CompositionError as error:
        raise ReviewError(str(error)) from error


def _digest(raw):
    return literal._digest(raw)


def _hash(value):
    _require(type(value) is str and composition.SHA.fullmatch(value) is not None,
             "Expected explicit caller SHA256")
    return value


def _closed(value, keys, label):
    _require(type(value) is dict and set(value) == set(keys), "Invalid closed " + label)
    return value


def _pin(value):
    _closed(value, {"path", "sha256"}, "input pin")
    record_review.relative_path(value["path"])
    _hash(value["sha256"])
    return value


def runtime_manifest(*, review_profile=PROFILE):
    """Disk source/resource pins and direct dependency versions, not attestation.

    Observation never supplies its own authority. Loaded code, binary dependencies
    and complete environment qualification still need a separately reviewed
    invocation and applicable actual canary; no installation occurs here.
    """
    union = _profile(review_profile)
    replay = composition.runtime_manifest()
    components = dict(replay["components"])
    role_runtime = role_composition.runtime_manifest()
    for name, expected in role_runtime["components"].items():
        _require(name not in components or components[name] == expected, "Conflicting actual composition components")
        components[name] = expected
    _require(role_runtime["dependencies"] == replay["dependencies"]
             and role_runtime["interpreter"] == replay["interpreter"], "Conflicting actual replay environments")
    category_runtime = category_composition.runtime_manifest()
    for name, expected in category_runtime["components"].items():
        _require(name not in components or components[name] == expected, "Conflicting category components")
        components[name] = expected
    _require(category_runtime["dependencies"] == replay["dependencies"]
             and category_runtime["interpreter"] == replay["interpreter"], "Conflicting category environment")
    if union:
        union_runtime = _union_composition().runtime_manifest()
        _require(union_runtime["dependencies"] == replay["dependencies"]
                 and union_runtime["interpreter"] == replay["interpreter"],
                 "Conflicting union replay environment")
        for name, expected in union_runtime["components"].items():
            qualified = "role_union/" + name
            _require(qualified not in components, "Conflicting namespaced union component")
            components[qualified] = expected
    modules = {"occurrence_v3": Path(__file__), "literal_v1": Path(literal.__file__),
               "literal_text": Path(literature_cache.__file__), "contract_checker": Path(pins.__file__),
               "packet_path_reader": Path(parquet.__file__)}
    for name, path in modules.items():
        components[name] = _digest(composition._implementation_bytes(path))
    contract_path = files("edgemech").joinpath("contract-pins.json")
    contract_raw = composition._implementation_bytes(contract_path)
    components["contract_pins"] = _digest(contract_raw)
    for package, resources in json.loads(contract_raw)["packages"].items():
        for name in resources:
            resource = files(package).joinpath(name)
            components[package + "/" + name] = _digest(composition._implementation_bytes(resource))
    versions = dict(replay["dependencies"])
    for name in ("linkml", "linkml-runtime", "duckdb", "pyarrow"):
        versions[name] = metadata.version(name)
    return {"profile": UNION_RUNTIME_PROFILE if union else RUNTIME_PROFILE, "components": components,
            "dependencies": versions, "interpreter": deepcopy(replay["interpreter"])}


def _runtime(expected, expected_sha256, *, review_profile=PROFILE):
    _hash(expected_sha256)
    _require(_digest(_canonical(expected)) == expected_sha256, "Runtime anchor digest differs")
    _require(_canonical(runtime_manifest(review_profile=review_profile)) == _canonical(expected),
             "Actual v3 implementation differs from caller runtime")


def _anchors(review, packet_path, proofs_path, anchors, expected_anchors_sha256, *, review_profile=PROFILE):
    union = _profile(review_profile)
    _hash(expected_anchors_sha256)
    _require(_digest(_canonical(anchors)) == expected_anchors_sha256,
             "Caller anchor digest differs; submitted pins are not authority")
    anchors = json.loads(_canonical(_closed(anchors, ANCHOR_FIELDS | (UNION_ANCHORS if union else set()), "caller anchors")))
    _require(anchors["profile"] == (UNION_ANCHOR_PROFILE if union else ANCHOR_PROFILE), "Caller anchor profile differs")
    _require(_hash(anchors["review_sha256"]) == _digest(_canonical(review)),
             "Authored review differs from caller anchor")
    for name, path in (("packet", packet_path), ("proofs", proofs_path)):
        _require(_pin(anchors[name])["path"] == path, "Caller input path differs")
    if union:
        _pin(anchors["role_union_qualification_policy"])
    _pin(anchors["policy"])
    _pin(anchors["role_qualification_policy"])
    _pin(anchors["category_qualification_policy"])
    _pin(anchors["protocol"])
    literal._text(anchors["protocol_id"], "caller protocol identity")
    _require(type(anchors["source_inputs"]) is dict and type(anchors["evidence"]) is dict,
             "Expected closed caller input and evidence maps")
    _runtime(anchors["runtime"], anchors["runtime_sha256"], review_profile=review_profile)
    composition.check_runtime_binding(anchors["composition_runtime"],
                                      anchors["composition_runtime_sha256"])
    role_composition.check_runtime_binding(anchors["role_composition_runtime"],
                                           anchors["role_composition_runtime_sha256"])
    category_composition.check_runtime_binding(anchors["category_composition_runtime"],
                                               anchors["category_composition_runtime_sha256"])
    if union:
        _union_composition().check_runtime_binding(
            anchors["role_union_composition_runtime"], anchors["role_union_composition_runtime_sha256"])
    return anchors


def _read(root, pin, inputs):
    _pin(pin)
    return literal._pinned(root, pin, inputs)


def _load(raw):
    return record_review.load_document(raw)


def _literal_shape(proof):
    common = {"evidence_id", "kind", "input", "scope", "scope_rationale", "inspected_extent",
              "support", "axes", "reference"}
    kind = proof.get("kind")
    if kind == "packet":
        required, optional = common, set()
    elif kind == "authority":
        required = common | {"version", "text_sha256", "start", "end", "extractor"}
        optional = {"original_entities"}
        _require(proof.get("scope") == "context" and proof.get("support") in {"context_only", "unknown"},
                 "Unqualified literal authority requires explicit context-only scope/support")
    else:
        required = common | {"title", "text_sha256", "start", "end", "extractor"}
        required |= {"pmcid"} if kind == "jats" else {"pmid"}
        optional = {"pmid", "pmcid", "doi", "missing_doi_reason"}
        _require(kind in literal.PAPER_KINDS, "Unsupported literal replay kind")
    _require(required <= set(proof) <= required | optional, "Unknown or missing literal proof fields")


def _role_replay(root, proof, anchored, evidence, packet_path, packet_raw, original_inputs, inputs, anchors, policy_raw):
    fields = {"kind", "input", "bridge", "binding", "role_policy", "use", "qualification"}
    _closed(proof, fields | {"evidence_id", "explanation"}, "role-definition proof")
    _closed(anchored, fields, "role-definition evidence anchor")
    _require(_canonical(anchored) == _canonical({name: proof[name] for name in fields}),
             "Role source/bridge/registration differs from caller anchor")
    raw = _read(root, proof["input"], inputs)
    result = role_composition.compose_role_witness(
        packet_raw=packet_raw, packet_path=packet_path, packet_sha256=_digest(packet_raw), input_bytes=original_inputs,
        definition_source_raw=raw, bridge_raw=_read(root, proof["bridge"], inputs),
        role_binding_raw=_read(root, proof["binding"], inputs), role_binding_sha256=anchored["binding"]["sha256"],
        role_policy_raw=_read(root, proof["role_policy"], inputs), role_policy_sha256=anchored["role_policy"]["sha256"],
        explanation=proof["explanation"], evidence_use_raw=_read(root, proof["use"], inputs),
        evidence_use_sha256=anchored["use"]["sha256"], expected_runtime=anchors["role_composition_runtime"],
        expected_runtime_sha256=anchors["role_composition_runtime_sha256"],
        qualification_registration_raw=_read(root, proof["qualification"], inputs),
        qualification_registration_sha256=anchored["qualification"]["sha256"],
        policy_raw=policy_raw, expected_policy_sha256=anchors["role_qualification_policy"]["sha256"])
    use, replay = result["evidence_use"], result["candidate_replay"]
    _require(result["qualification"]["protocol_id"] == anchors["protocol_id"],
             "Role qualification protocol differs from caller anchor")
    _require(replay["evidence_id"] == proof["evidence_id"] and evidence["kind"] == "authority" and "quote" not in evidence,
             "Role authority must match exact evidence ID and cannot claim a literal quote")
    _require(evidence["summary"] == replay["declared_explanation"]["text"]
             and evidence["locator"] == use["locator"] and evidence["reference"] == use["reference"]
             and evidence["support"] == use["support"] and evidence["snapshot_sha256"] == _digest(raw),
             "Canonical role evidence differs from actual bound replay")
    return {**use, "kind": ROLE_STRUCTURED, "input": proof["input"]}, result



def _union_role_replay(root, proof, anchored, evidence, packet_path, packet_raw, original_inputs, inputs, anchors, policy_raw):
    fields = {"kind", "input", "bridge", "binding", "role_policy", "use", "qualification"}
    _closed(proof, fields | {"evidence_id", "explanation"}, "role-definition proof")
    _closed(anchored, fields, "role-definition evidence anchor")
    _require(_canonical(anchored) == _canonical({name: proof[name] for name in fields}),
             "Role source/bridge/registration differs from caller anchor")
    raw = _read(root, proof["input"], inputs)
    result = _union_composition().compose_role_witness(
        packet_raw=packet_raw, packet_path=packet_path, packet_sha256=_digest(packet_raw), input_bytes=original_inputs,
        definition_source_raw=raw, bridge_raw=_read(root, proof["bridge"], inputs),
        role_binding_raw=_read(root, proof["binding"], inputs), role_binding_sha256=anchored["binding"]["sha256"],
        role_policy_raw=_read(root, proof["role_policy"], inputs), role_policy_sha256=anchored["role_policy"]["sha256"],
        explanation=proof["explanation"], evidence_use_raw=_read(root, proof["use"], inputs),
        evidence_use_sha256=anchored["use"]["sha256"], expected_runtime=anchors["role_union_composition_runtime"],
        expected_runtime_sha256=anchors["role_union_composition_runtime_sha256"],
        qualification_registration_raw=_read(root, proof["qualification"], inputs),
        qualification_registration_sha256=anchored["qualification"]["sha256"],
        policy_raw=policy_raw, expected_policy_sha256=anchors["role_union_qualification_policy"]["sha256"])
    use, replay = result["evidence_use"], result["candidate_replay"]
    _require(result["qualification"]["protocol_id"] == anchors["protocol_id"],
             "Role qualification protocol differs from caller anchor")
    _require(replay["evidence_id"] == proof["evidence_id"] and evidence["kind"] == "authority" and "quote" not in evidence,
             "Role authority must match exact evidence ID and cannot claim a literal quote")
    _require(evidence["summary"] == replay["declared_explanation"]["text"]
             and evidence["locator"] == use["locator"] and evidence["reference"] == use["reference"]
             and evidence["support"] == use["support"] and evidence["snapshot_sha256"] == _digest(raw),
             "Canonical role evidence differs from actual bound replay")
    return {**use, "kind": UNION_ROLE_STRUCTURED, "input": proof["input"]}, result


def _category_replay(root, proof, anchored, evidence, packet_path, packet_raw,
                     original_inputs, inputs, anchors, policy_raw, endpoint_policy_raw):
    fields = {"kind", "input", "prefix_context", "prefix_maps", "binding", "use",
              "qualification", "endpoint"}
    _closed(proof, fields | {"evidence_id", "fact_descriptor", "definition_descriptor",
                            "explanation"}, "category proof")
    _closed(anchored, fields, "category evidence anchor")
    _require(_canonical(anchored) == _canonical({name: proof[name] for name in fields}),
             "Category source/maps/registrations differ from caller anchor")
    raw = _read(root, proof["input"], inputs)
    manifest_raw = _read(root, proof["prefix_context"], inputs)
    maps = proof["prefix_maps"]
    _require(type(maps) is list and 0 < len(maps) <= 4, "Explicit ordered category maps required")
    for item in maps:
        _closed(item, {"name", "input"}, "category map input")
    map_bytes = tuple(_read(root, item["input"], inputs) for item in maps)
    manifest = _load(manifest_raw)
    _require([{"name": item["name"], "sha256": item["input"]["sha256"]} for item in maps]
             == manifest.get("maps"), "Category map input order differs from explicit manifest")
    endpoint_inputs = None
    if proof["endpoint"] is not None:
        endpoint = _closed(proof["endpoint"], {"input", "binding", "definition", "qualification",
                                               "candidate"}, "category endpoint proof")
        _require(endpoint["definition"] is not None, "Category fit endpoint needs actual definition")
        endpoint_inputs = {
            "packet_raw": packet_raw, "packet_path": packet_path,
            "packet_sha256": _digest(packet_raw), "input_bytes": original_inputs,
            "authority_raw": _read(root, endpoint["input"], inputs),
            "binding_registration_raw": _read(root, endpoint["binding"], inputs),
            "binding_registration_sha256": endpoint["binding"]["sha256"],
            "binding_sidecar": endpoint["candidate"],
            "definition_registration_raw": _read(root, endpoint["definition"], inputs),
            "definition_registration_sha256": endpoint["definition"]["sha256"],
            "expected_runtime": anchors["composition_runtime"],
            "expected_runtime_sha256": anchors["composition_runtime_sha256"],
            "qualification_registration_raw": _read(root, endpoint["qualification"], inputs),
            "qualification_registration_sha256": endpoint["qualification"]["sha256"],
            "policy_raw": endpoint_policy_raw, "expected_policy_sha256": anchors["policy"]["sha256"],
        }
    result = category_composition.compose_biolink_category_witness(
        packet_raw=packet_raw, packet_path=packet_path, packet_sha256=_digest(packet_raw),
        input_bytes=original_inputs, authority_raw=raw,
        fact_descriptor=proof["fact_descriptor"], definition_descriptor=proof["definition_descriptor"],
        prefix_context_raw=manifest_raw,
        expected_prefix_context_sha256=anchored["prefix_context"]["sha256"],
        prefix_map_bytes=map_bytes,
        binding_registration_raw=_read(root, proof["binding"], inputs),
        expected_binding_registration_sha256=anchored["binding"]["sha256"],
        evidence_use_raw=_read(root, proof["use"], inputs),
        expected_evidence_use_sha256=anchored["use"]["sha256"],
        explanation=proof["explanation"],
        expected_runtime=anchors["category_composition_runtime"],
        expected_runtime_sha256=anchors["category_composition_runtime_sha256"],
        qualification_registration_raw=_read(root, proof["qualification"], inputs),
        qualification_registration_sha256=anchored["qualification"]["sha256"],
        policy_raw=policy_raw, expected_policy_sha256=anchors["category_qualification_policy"]["sha256"],
        endpoint_composition_inputs=endpoint_inputs)
    use, replay = result["evidence_use"], result["candidate_replay"]
    _require(result["qualification"]["protocol_id"] == anchors["protocol_id"],
             "Category qualification protocol differs from caller anchor")
    _require(replay["evidence_id"] == proof["evidence_id"] and evidence["kind"] == "authority"
             and "quote" not in evidence, "Category authority cannot claim a literal quote")
    _require(evidence["summary"] == replay["explanation"]["text"]
             and evidence["locator"] == use["locator"] and evidence["reference"] == use["reference"]
             and evidence["support"] == use["support"] and evidence["snapshot_sha256"] == _digest(raw),
             "Canonical category evidence differs from actual replay")
    return {**use, "kind": CATEGORY_STRUCTURED, "input": proof["input"]}, result


def _replay(root, review, packet_path, packet_raw, packet, sidecar, inputs, anchors, *, review_profile=PROFILE):
    union = _profile(review_profile)
    _closed(sidecar, {"profile", "occurrence_id", "proofs"}, "v3 proof envelope")
    _require(sidecar["profile"] == review_profile and sidecar["occurrence_id"] == packet["occurrence_id"],
             "Wrong v3 proof profile or occurrence")
    _require(type(sidecar["proofs"]) is list, "Proofs must be an explicit list")
    evidence = {item["evidence_id"]: item for item in review["evidence"]}
    proof_ids = [proof.get("evidence_id") for proof in sidecar["proofs"] if type(proof) is dict]
    _require(all(type(eid) is str for eid in proof_ids)
             and len(proof_ids) == len(sidecar["proofs"]) == len(set(proof_ids))
             and set(proof_ids) == set(evidence) == set(anchors["evidence"]),
             "Proof, evidence and independently anchored ID sets must match exactly")
    original_inputs = {pin["path"]: _read(root, pin, inputs) for pin in packet["inputs"].values()}
    packet_binding = closure.derive_source_binding(packet_raw=packet_raw, packet_path=packet_path,
                                                   packet_sha256=_digest(packet_raw), input_bytes=original_inputs)
    policy_raw = _read(root, anchors["policy"], inputs)
    role_policy_raw = _read(root, anchors["role_qualification_policy"], inputs)
    policy = composition.qualification._load(policy_raw, anchors["policy"]["sha256"], "policy")
    _require(policy["protocol_id"] == anchors["protocol_id"], "Policy protocol differs from caller anchor")
    role_policy = role_composition.qualification.validate_role_policy(
        role_policy_raw, anchors["role_qualification_policy"]["sha256"])
    _require(role_policy["protocol_id"] == anchors["protocol_id"], "Role policy protocol differs from caller anchor")
    category_policy_raw = _read(root, anchors["category_qualification_policy"], inputs)
    category_policy = category_composition.qualification.validate_category_policy(
        category_policy_raw, anchors["category_qualification_policy"]["sha256"])
    _require(category_policy["protocol_id"] == anchors["protocol_id"], "Category policy protocol differs")
    union_policy_raw = None
    if union:
        union_policy_raw = _read(root, anchors["role_union_qualification_policy"], inputs)
        union_policy = _union_composition().qualification.validate_role_policy(
            union_policy_raw, anchors["role_union_qualification_policy"]["sha256"])
        _require(union_policy["protocol_id"] == anchors["protocol_id"],
                 "Union role policy protocol differs")
    normalized, witnesses, literals = {}, {}, []
    for proof in sidecar["proofs"]:
        eid = proof["evidence_id"]
        anchored = anchors["evidence"][eid]
        if proof.get("kind") == UNION_ROLE_STRUCTURED:
            _require(union, "Union role proof requires explicit union review profile")
            normalized[eid], witnesses[eid] = _union_role_replay(
                root, proof, anchored, evidence[eid], packet_path, packet_raw, original_inputs,
                inputs, anchors, union_policy_raw)
            continue
        if proof.get("kind") == CATEGORY_STRUCTURED:
            normalized[eid], witnesses[eid] = _category_replay(
                root, proof, anchored, evidence[eid], packet_path, packet_raw, original_inputs,
                inputs, anchors, category_policy_raw, policy_raw)
            continue
        if proof.get("kind") == ROLE_STRUCTURED:
            normalized[eid], witnesses[eid] = _role_replay(
                root, proof, anchored, evidence[eid], packet_path, packet_raw, original_inputs, inputs, anchors, role_policy_raw)
            continue
        if proof.get("kind") != STRUCTURED:
            _literal_shape(proof)
            _closed(anchored, {"kind", "input"}, "literal evidence anchor")
            _require(anchored == {"kind": proof["kind"], "input": proof["input"]},
                     "Literal evidence differs from caller anchor")
            literals.append(proof)
            continue
        _closed(proof, {"evidence_id", "kind", "input", "binding", "definition", "qualification", "candidate"},
                "structured proof")
        _closed(anchored, {"kind", "input", "binding", "definition", "qualification"},
                "structured evidence anchor")
        _require(anchored == {name: proof[name] for name in anchored},
                 "Structured input/registration differs from caller anchor")
        raw = _read(root, proof["input"], inputs)
        kwargs = {}
        if proof["definition"] is not None:
            kwargs = {"definition_registration_raw": _read(root, proof["definition"], inputs),
                      "definition_registration_sha256": anchored["definition"]["sha256"]}
        result = composition.compose_authority_witness(
            packet_raw=packet_raw, packet_path=packet_path, packet_sha256=_digest(packet_raw),
            input_bytes=original_inputs, authority_raw=raw,
            binding_registration_raw=_read(root, proof["binding"], inputs),
            binding_registration_sha256=anchored["binding"]["sha256"], binding_sidecar=proof["candidate"],
            expected_runtime=anchors["composition_runtime"],
            expected_runtime_sha256=anchors["composition_runtime_sha256"],
            qualification_registration_raw=_read(root, proof["qualification"], inputs),
            qualification_registration_sha256=anchored["qualification"]["sha256"],
            policy_raw=policy_raw, expected_policy_sha256=anchors["policy"]["sha256"], **kwargs)
        replay = result["candidate_replay"]
        item = evidence[eid]
        _require(result["qualification"]["protocol_id"] == anchors["protocol_id"],
                 "Qualification protocol differs from caller anchor")
        _require(replay["evidence_id"] == eid and item["kind"] == "authority" and "quote" not in item,
                 "Structural authority must match its evidence ID and cannot claim a literal quote")
        _require(item["summary"] == replay["explanation"]["text"]
                 and item["locator"] == replay["locator"] and item["reference"] == replay["reference"]
                 and item["support"] == replay["support"] and item["snapshot_sha256"] == _digest(raw),
                 "Canonical structured evidence differs from actual bound replay")
        normalized[eid] = {**replay, "kind": STRUCTURED, "input": proof["input"]}
        witnesses[eid] = result
    # One unchanged literal replay call preserves alias unions and per-source
    # budgets across every paper/literal authority; the persisted profile staysv3.
    literal_review = {**review, "evidence": [evidence[p["evidence_id"]] for p in literals]}
    normalized.update(literal._replay_evidence(root, literal_review, packet_path, packet,
                                              {"profile": literal.PROFILE, "occurrence_id": packet["occurrence_id"],
                                               "proofs": literals}, inputs))
    return normalized, witnesses, packet_binding


def _coverage(witnesses, eid, *, eligible):
    if eid not in witnesses:
        return []
    qualification = witnesses[eid]["qualification"]
    return qualification["eligible_coverage"] if eligible else (
        qualification["eligible_coverage"] + qualification["context_coverage"])


def _matches(item, purpose, axis, dimension, field, scope):
    return (item["purpose"] == purpose and item["axis"] == axis and item["dimension"] == dimension
            and item["original_field"] == field and item["assertion_scope"] == scope)


def _report_roles(assessment, dims, proofs, witnesses, *, review_profile=PROFILE):
    roles = assessment["report_witnesses"]
    scope = dims["assertion_scope"]["value"]
    _require(roles["scope"] == scope, "Source-report scope differs from original assertion scope")
    authorities = {eid for eid in assessment["evidence_ids"] if proofs[eid]["kind"] in ({"authority", STRUCTURED, CATEGORY_STRUCTURED} | role_kinds(review_profile))}
    _require(authorities == set(roles["identity_evidence_ids"]) | set(roles["definition_evidence_ids"]),
             "Every claim authority requires an explicit source-report role")
    resolved = assessment["outcome"] in {"supported", "concern"}
    for eid in roles["source_instance_evidence_ids"]:
        _require(proofs[eid]["kind"] == "packet", "Source-instance role requires the actual original packet")
        _require(not resolved or proofs[eid]["scope"] == "exact", "Resolved report needs exact source instance")
    for dimension, required_fields in (("identity", {"subject", "object"}),
                                       ("definition", {"subject", "predicate", "relation", "object"})):
        covered = set()
        for eid in roles[dimension + "_evidence_ids"]:
            available = [item for item in _coverage(witnesses, eid, eligible=False)
                         if item["purpose"] == "source_report" and item["axis"] == "claim"
                         and item["dimension"] == dimension and item["assertion_scope"] == scope]
            _require(available, "Report witness lacks explicit scoped qualification capability")
            if proofs[eid]["support"] == "supports":
                covered.update(item["original_field"] for item in _coverage(witnesses, eid, eligible=True)
                               if item in available)
        if resolved:
            _require(required_fields <= covered,
                     "Resolved report lacks qualified original-field identity/definition coverage")
    return {proofs[eid]["support"] for eid in roles["source_instance_evidence_ids"]
            if proofs[eid]["scope"] == "exact"}


def _model(assessment, dims, axis, category, proofs, witnesses):
    scope = dims["scope"]["value"]
    cells = []
    for field in FIELDS[axis]:
        for dimension in literal.DETAILS[axis]:
            purpose = dimension if dimension in {"identity", "definition"} else "modeling"
            applicable, exact = set(), set()
            for eid in assessment["evidence_ids"]:
                for item in _coverage(witnesses, eid, eligible=False):
                    if _matches(item, purpose, axis, dimension, field, scope):
                        applicable.add(eid)
                for item in _coverage(witnesses, eid, eligible=True):
                    if _matches(item, purpose, axis, dimension, field, scope):
                        exact.add(proofs[eid]["support"])
            _require(applicable <= set(dims[dimension]["evidence_ids"]),
                     "Modeling dimension omits applicable qualified/context evidence")
            cells.append(exact)
    if category in {"CORRECT", "INCORRECT"}:
        _require(not any({"supports", "refutes"} <= roles for roles in cells),
                 "Opposing exact field/dimension witnesses require UNRESOLVED")
        if category == "CORRECT":
            _require(all("supports" in roles for roles in cells),
                     "CORRECT modeling lacks exact supporting field/dimension capabilities")
        else:
            _require(any("refutes" in roles for roles in cells),
                     "INCORRECT modeling lacks an exact refuting field/dimension capability")


def _categorical(review, proofs, witnesses, oid, *, review_profile=PROFILE):
    axes = {}
    for assessment in review["assessments"]:
        dims = {item["name"]: item for item in assessment.get("dimensions", [])}
        _require({"axis", "category", "scope"} <= dims.keys(), "Missing categorical dimensions")
        axis, category = dims["axis"]["value"], dims["category"]["value"]
        _require(axis in literal.CATEGORIES and axis not in axes, "Unknown or duplicate assessment axis")
        _require(category in literal.CATEGORIES[axis]
                 and assessment["outcome"] == literal.CATEGORIES[axis][category], "Category/outcome mismatch")
        _require(assessment["target_ids"] == [oid] and literal.DETAILS[axis] <= dims.keys(),
                 "Missing original occurrence or modeling/scope dimensions")
        _require(axis == "claim" or not {"assertion_basis", "report_witnesses"} & assessment.keys(),
                 "Report assertion fields belong only to claim")
        for dimension in dims.values():
            literal._text(dimension["value"], "dimension explanation")
            _require(set(dimension["evidence_ids"]) <= set(assessment["evidence_ids"]),
                     "Dimension evidence must belong to its assessment")
        if category == "UNASSESSED":
            _require(review["completion"] != "completed", "Completed review contains unassessed axis")
        linked = [proofs[eid] for eid in assessment["evidence_ids"]]
        _require(all(axis in proof["axes"] for proof in linked), "Evidence is bound to another axis")
        _require(set(assessment["evidence_ids"]) == {eid for eid, proof in proofs.items() if axis in proof["axes"]},
                 "Assessment omits applicable evidence")
        if axis == "claim":
            if assessment.get("assertion_basis", "independent") == "source_report":
                roles = _report_roles(assessment, dims, proofs, witnesses, review_profile=review_profile)
            else:
                _require(all(p["kind"] != "packet" for p in linked), "Original packet is not independent claim evidence")
                # The shared qualification contract has no independent biological
                # entailment capability. Neither structural nor literal authority
                # kind alone creates it; literal authorities remain inspected context.
                roles = {p["support"] for p in linked if p["kind"] in literal.PAPER_KINDS and p["scope"] == "exact"}
            required = {"SUPPORTED_AS_STATED": {"supports"}, "CONTRADICTED_AS_STATED": {"refutes"},
                        "CONFLICTING_EVIDENCE": {"supports", "refutes"}}.get(category, set())
            _require(required <= roles, "Claim lacks exact eligible support/refutation")
            if category in {"SUPPORTED_AS_STATED", "CONTRADICTED_AS_STATED"}:
                _require(not {"supports", "refutes"} <= roles, "Opposing exact claim evidence requires conflict")
        elif axis == "literature":
            _require(all(p["kind"] in literal.PAPER_KINDS for p in linked), "Literature requires literal paper proof")
            roles = {p["support"] for p in linked if p["scope"] == "exact"}
            required = {"SUPPORTS": {"supports"}, "REFUTES": {"refutes"},
                        "CONFLICTING": {"supports", "refutes"}}.get(category, set())
            _require(required <= roles, "Literature lacks exact-scope evidence")
            if category in {"SUPPORTS", "REFUTES"}:
                _require(not {"supports", "refutes"} <= roles, "Opposing exact literature requires conflict")
            if category == "PARTIAL":
                _require(any(p["support"] == "partial" for p in linked), "Partial paper evidence absent")
            if category in {"NO_MATCH", "UNAVAILABLE", "NOT_APPLICABLE", "UNASSESSED"}:
                _require(not linked, "Paper absence/inapplicability cannot conceal inspected evidence")
        elif axis in FIELDS:
            _model(assessment, dims, axis, category, proofs, witnesses)
        elif category in {"SUPPORTED", "CONTRADICTED"}:
            roles = {p["support"] for p in linked if p["kind"] == "packet" and p["scope"] == "exact"}
            _require(not {"supports", "refutes"} <= roles, "Opposing source evidence requires NOT_ASSESSABLE")
            _require(("supports" if category == "SUPPORTED" else "refutes") in roles,
                     "Source fidelity needs exact original-packet evidence")
        axes[axis] = category
    _require(axes.keys() == literal.CATEGORIES.keys(), "Every occurrence requires all six axes")
    if review["verdict"] == "pass":
        _require(axes["claim"] == "SUPPORTED_AS_STATED"
                 and all(axes[axis] == "CORRECT" for axis in FIELDS),
                 "Unqualified pass requires resolved claim and modeling judgments")
    return axes


def validate_occurrence_review(root, review, packet_path, proofs_path, *, anchors, expected_anchors_sha256, review_profile=PROFILE):
    """Offline v3 capability check; anchors come from a separate trusted caller."""
    try:
        trusted = _anchors(review, packet_path, proofs_path, anchors, expected_anchors_sha256, review_profile=review_profile)
        pins.check_contracts()
        validate_review(review)
        _require(review["skill"] == review_profile and review["repository"] == "CultureBotAI/EdgeMech",
                 "Wrong prospective occurrence profile/repository")
        inputs = {item["path"]: item["sha256"] for item in review["source"]["inputs"]}
        _require(inputs == trusted["source_inputs"], "Review source inputs differ from caller anchors")
        # Retained prospective protocol bytes are an independent caller input,
        # not a new shared registration schema or an admission assertion.
        _read(root, trusted["protocol"], inputs)
        for path, digest in inputs.items():
            _read(root, {"path": path, "sha256": digest}, inputs)
        packet_raw = _read(root, trusted["packet"], inputs)
        packet = _load(packet_raw)
        sidecar = _load(_read(root, trusted["proofs"], inputs))
        oid = packet["occurrence_id"]
        _require(review["kind"] == "record" and len(review["targets"]) == 1,
                 "V3 candidate accepts exactly one original occurrence")
        target = review["targets"][0]
        _require(target["target_id"] == oid and target["path"] == packet_path
                 and target.get("selector") == "occurrence_id=" + oid, "Target differs from original occurrence")
        proofs, witnesses, packet_binding = _replay(root, review, packet_path, packet_raw, packet, sidecar, inputs, trusted, review_profile=review_profile)
        axes = _categorical(review, proofs, witnesses, oid, review_profile=review_profile)
        for path, digest in inputs.items():
            _read(root, {"path": path, "sha256": digest}, inputs)
        _anchors(review, packet_path, proofs_path, trusted, expected_anchors_sha256, review_profile=review_profile)
        return {"profile": review_profile, "status": "OFFLINE_V3_CATEGORY_CANDIDATE_VALIDATED_NOT_ADMITTED",
                "occurrence_id": oid, "assessments": axes, "packet_binding": packet_binding,
                "verified_evidence": len(proofs),
                "verified_quotes": sum(p["kind"] in literal.PAPER_KINDS | {"authority"} for p in proofs.values()),
                "verified_structural_facts": sum(len(w["candidate_replay"]["facts"]) for eid, w in witnesses.items()
                                                  if proofs[eid]["kind"] == STRUCTURED),
                "verified_definition_replays": sum("definition_replay" in w["candidate_replay"] for w in witnesses.values()),
                "verified_role_definition_replays": sum(proofs[eid]["kind"] in role_kinds(review_profile) for eid in witnesses),
                "verified_identifier_bridges": sum(proofs[eid]["kind"] in role_kinds(review_profile) for eid in witnesses),
                "verified_category_definition_replays": sum(proofs[eid]["kind"] == CATEGORY_STRUCTURED for eid in witnesses),
                "verified_category_fact_replays": sum(proofs[eid]["kind"] == CATEGORY_STRUCTURED for eid in witnesses),
                "authority_candidates": witnesses, "trusted_anchors_sha256": expected_anchors_sha256,
                "protocol_document": deepcopy(trusted["protocol"]), "protocol_id": trusted["protocol_id"],
                "protocol_admitted": False,
                "native_capability_enabled": False, "native_profile_admitted": False,
                "scientific_approval": False, "kg_admissions": 0, "calibration_credit": 0, "production_credit": 0}
    except (composition.CompositionError, composition.qualification.QualificationError,
            role_composition.qualification.QualificationError,
            category_composition.CategoryCompositionError, category_composition.qualification.QualificationError,
            closure.CurationError) as error:
        raise ReviewError(str(error)) from error


def check_occurrence_review(root, relative, packet_path, proofs_path, *, anchors, expected_anchors_sha256, review_profile=PROFILE):
    persisted = read_review(root, relative)
    return validate_occurrence_review(root, persisted, packet_path, proofs_path,
                                      anchors=anchors, expected_anchors_sha256=expected_anchors_sha256, review_profile=review_profile)


def save_occurrence_review(root, review, packet_path, proofs_path, *, anchors, expected_anchors_sha256, review_profile=PROFILE):
    """Prospective API exercised only in synthetic roots; shared append-only writer."""
    validate_occurrence_review(root, review, packet_path, proofs_path,
                               anchors=anchors, expected_anchors_sha256=expected_anchors_sha256, review_profile=review_profile)
    path = save_review(root, review)
    relative = path.relative_to(root.absolute()).as_posix()
    result = check_occurrence_review(root, relative, packet_path, proofs_path,
                                     anchors=anchors, expected_anchors_sha256=expected_anchors_sha256, review_profile=review_profile)
    return {**result, "review": relative, "review_sha256": _digest(record_review.read_bytes(root, relative))}
