"""Offline actual v2 validate/save/check controls, issues220/228/267;2026-12-01.

All review/source/qualification records are synthetic. No scientific source,
live canonical pair, installed profile or source-wide quotation allocation.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from copy import deepcopy

import pytest
import test_authority_role_definition_candidate as role_case_factory
import test_authority_role_witness_composition as role_factory
import test_authority_witness_composition as factory
import test_occurrence_review as legacy
from kg_microbe_reviews import ReviewError, read_review

from edgemech import authority_definition_candidate as definition
from edgemech import authority_role_witness_composition as role_composition
from edgemech import authority_witness_composition as composition
from edgemech import occurrence_review as literal
from edgemech import occurrence_review_v2 as module
from edgemech.authority_source_binding import derive_source_binding
from edgemech.occurrence_packet import build_packet

SCOPE = "Original assertion in fixture context"
case = legacy.case


def encode(value):
    return composition._canonical(value)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(root, relative):
    return {"path": relative, "sha256": sha((root / relative).read_bytes())}


def put(root, relative, value):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if type(value) is bytes else encode(value))
    return pin(root, relative)


def bind_input(review, item):
    previous = next((entry for entry in review["source"]["inputs"] if entry["path"] == item["path"]), None)
    if previous is None:
        review["source"]["inputs"].append({**item, "role": "Synthetic exact source binding"})
    else:
        previous.update(item)


def original(case):
    root, _, _ = case
    packet_raw = (root / "packet.json").read_bytes()
    packet = json.loads(packet_raw)
    return {"packet_raw": packet_raw, "packet_path": "packet.json", "packet_sha256": sha(packet_raw),
            "input_bytes": {item["path"]: (root / item["path"]).read_bytes() for item in packet["inputs"].values()}}


def add_structural(case, field, *, suffix="", support="supports", disposition="QUALIFIED_EXACT"):
    root, review, sidecar = case
    actual_original = original(case)
    binding = derive_source_binding(**actual_original)
    entity = binding["original_fields"][field]
    candidate = factory.example(field=field)
    candidate["original"] = actual_original
    raw = factory.OBO.replace(b"TEST:42", entity.encode())
    candidate["authority_raw"] = raw
    eid = "authority-" + field + suffix
    reg = candidate["registration"]
    reg.update(entity=entity, packet_binding=binding, registration_id="binding-" + eid)
    reg["source"]["sha256"] = sha(raw)
    reg["allowed_facts"] = [{"field": "id", "expected": entity}]
    old = candidate["sidecar"]
    role_axis = "relation" if field in {"predicate", "relation"} else field + "_node"
    old.update(evidence_id=eid, occurrence_id=binding["occurrence_id"], registration_id=reg["registration_id"],
               axes=[role_axis, "claim"], support=support,
               scope={"QUALIFIED_EXACT": "exact", "PARTIAL": "partial", "CONTEXT_ONLY": "context"}[disposition],
               locator="Synthetic OBO selected entity " + entity)
    old["descriptor"].update(entity=entity, input_sha256=sha(raw), facts=deepcopy(reg["allowed_facts"]))
    descriptor = candidate["definition"]["descriptor"]
    descriptor.update(entity=entity, input_sha256=sha(raw), selector={"collection": "Term", "key": entity, "field": "def"})
    candidate["definition"].update(registration_id="definition-" + eid,
                                   expected_replay=definition.extract_definition_candidate(raw, descriptor))
    args = factory.preparation(candidate)
    prepared = composition.prepare_authority_witness(**args)
    qualified, policy = factory.qualification_records(prepared, disposition=disposition)
    qualified["registration_id"] = "qualified-" + eid
    template = qualified["coverage"][0]
    entries = []
    for dimension in sorted(literal.DETAILS[role_axis] | {"definition"}):
        purpose = dimension if dimension in {"identity", "definition"} else "modeling"
        entries.append({**deepcopy(template), "coverage_id": "model-" + dimension,
                        "purpose": purpose, "axis": role_axis, "dimension": dimension, "assertion_scope": SCOPE})
    for dimension in ("identity", "definition") if field in {"subject", "object"} else ("definition",):
        entries.append({**deepcopy(template), "coverage_id": "report-" + dimension,
                        "purpose": "source_report", "axis": "claim", "dimension": dimension, "assertion_scope": SCOPE})
    qualified["coverage"] = entries
    policy["protocol_id"] = "synthetic-198-unregistered"
    paths = {
        "input": put(root, "authority/" + eid + ".obo", raw),
        "binding": put(root, "authority/" + eid + ".binding.json", args["binding_registration_raw"]),
        "definition": put(root, "authority/" + eid + ".definition.json", args["definition_registration_raw"]),
        "qualification": put(root, "authority/" + eid + ".qualification.json", qualified),
    }
    for item in paths.values():
        bind_input(review, item)
    sidecar["proofs"].append({"evidence_id": eid, "kind": module.STRUCTURED, **paths,
                              "candidate": args["binding_sidecar"]})
    review["evidence"].append({"evidence_id": eid, "kind": "authority", "reference": reg["source"]["reference"],
                               "locator": old["locator"], "accessed_at": "2000-01-01T00:00:00Z",
                               "support": support, "summary": old["explanation"]["text"], "snapshot_sha256": sha(raw)})
    for assessment in review["assessments"]:
        dims = {item["name"]: item for item in assessment["dimensions"]}
        if dims["axis"]["value"] in old["axes"]:
            assessment["evidence_ids"] = [*assessment["evidence_ids"], eid]
            for dimension in dims.values():
                dimension["evidence_ids"] = [*dimension["evidence_ids"], eid]
    return policy


def repin(case):
    root, review, sidecar = case
    bind_input(review, put(root, "proofs.json", sidecar))


def policy_for(case, policy=None):
    root, review, sidecar = case
    if policy is None:
        policy = json.loads((root / "policy.json").read_bytes())
    policy["registrations"] = []
    for proof in sidecar["proofs"]:
        if proof["kind"] == module.STRUCTURED:
            item = json.loads((root / proof["qualification"]["path"]).read_bytes())
            policy["registrations"].append({"registration_id": item["registration_id"],
                                            "sha256": proof["qualification"]["sha256"]})
    bind_input(review, put(root, "policy.json", policy))


def freeze(case):
    root, review, sidecar = case
    if not (root / "role-policy.json").exists():
        # A pinned unused allowance is not evidence or an actual qualification.
        # The role-specific tests replace it with their exact actual registration.
        role_runtime = role_composition.runtime_manifest()
        role_policy = {"profile": role_composition.qualification.POLICY_PROFILE,
                       "policy_id": "synthetic-unused-role-policy", "scope": "QUALIFICATION_CONTRACT_ONLY_NOT_NATIVE_ADMISSION",
                       "protocol_id": "synthetic-198-unregistered",
                       "registrations": [{"registration_id": "unused-role-allowance", "sha256": "0" * 64}],
                       "review_receipt_sha256s": [], "replay_implementation_sha256s": [sha(encode(role_runtime))]}
        bind_input(review, put(root, "role-policy.json", role_policy))
    repin(case)
    runtime, replay_runtime, role_runtime = module.runtime_manifest(), composition.runtime_manifest(), role_composition.runtime_manifest()
    anchored = {}
    for proof in sidecar["proofs"]:
        if proof["kind"] == module.ROLE_STRUCTURED:
            keys = ("kind", "input", "bridge", "binding", "role_policy", "use", "qualification")
        else:
            keys = ("kind", "input", "binding", "definition", "qualification") if proof["kind"] == module.STRUCTURED else ("kind", "input")
        anchored[proof["evidence_id"]] = {key: deepcopy(proof[key]) for key in keys}
    anchors = {"profile": module.ANCHOR_PROFILE, "review_sha256": sha(encode(review)),
               "packet": pin(root, "packet.json"), "proofs": pin(root, "proofs.json"),
               "source_inputs": {item["path"]: item["sha256"] for item in review["source"]["inputs"]},
               "evidence": anchored, "policy": pin(root, "policy.json"), "protocol": pin(root, "protocol.json"),
               "protocol_id": "synthetic-198-unregistered",
               "runtime": runtime, "runtime_sha256": sha(encode(runtime)),
               "composition_runtime": replay_runtime, "composition_runtime_sha256": sha(encode(replay_runtime)),
               "role_qualification_policy": pin(root, "role-policy.json"),
               "role_composition_runtime": role_runtime, "role_composition_runtime_sha256": sha(encode(role_runtime))}
    return {"anchors": anchors, "expected_anchors_sha256": sha(encode(anchors))}


def validate(case, frozen=None):
    root, review, _ = case
    return module.validate_occurrence_review(root, review, "packet.json", "proofs.json", **(freeze(case) if frozen is None else frozen))


def assessment(case, axis):
    return next(item for item in case[1]["assessments"]
                if next(d["value"] for d in item["dimensions"] if d["name"] == "axis") == axis)


def dimensions(case, axis):
    return {item["name"]: item for item in assessment(case, axis)["dimensions"]}


@pytest.fixture
def mixed(case):
    root, review, sidecar = case
    source = json.loads((root / "source.json").read_bytes())
    body = encode({"synthetic_source_observation": "unchanged original statement"})
    source["records"] = [{"text": body.decode(), "text_sha256": sha(body),
                          "source_relative_path": "synthetic-source.json", "locator": "row1"}]
    source_pin = put(root, "source.json", source)
    packet = build_packet(source["edge"], source, occurrence_input=source_pin, source_input=source_pin, root=root)
    packet_pin = put(root, "packet.json", packet)
    for item in (source_pin, packet_pin):
        bind_input(review, item)
    sidecar["proofs"][1]["input"] = packet_pin
    review["evidence"][1]["snapshot_sha256"] = packet_pin["sha256"]
    review["skill"] = sidecar["profile"] = module.PROFILE
    review.update(completion="partial", verdict="needs_curation")
    for field in ("subject", "predicate", "relation", "object"):
        policy = add_structural(case, field)
    policy_for(case, policy)
    legacy.add_authority(case, "relation", "context_only", "literal-authority")
    sidecar["proofs"][-1]["scope"] = "context"
    bind_input(review, put(root, "protocol.json", {"protocol_id": "synthetic-198-unregistered",
                                                 "scope": "Prospective fixture document, not admitted"}))
    return case


def test_mixed_actual_replay_counts_and_all_flags_are_honest(mixed):
    result = validate(mixed)
    assert len(result["assessments"]) == 6
    assert result["verified_evidence"] == 7
    assert result["verified_quotes"] == 2
    assert result["verified_structural_facts"] == result["verified_definition_replays"] == 4
    assert not result["native_capability_enabled"] and not result["native_profile_admitted"]
    assert not result["scientific_approval"] and result["kg_admissions"] == 0
    assert result["protocol_document"] == pin(mixed[0], "protocol.json") and not result["protocol_admitted"]
    assert all(not item["native_profile_admitted"] for item in result["authority_candidates"].values())
    assert all(not item["candidate_replay"]["native_profile_admitted"] for item in result["authority_candidates"].values())


def test_supported_partial_paper_claim_preserves_unresolved_encoding(mixed):
    _, review, sidecar = mixed
    legacy.category(review, "claim", "SUPPORTED_AS_STATED")
    legacy.category(review, "literature", "SUPPORTS")
    review["evidence"][0]["support"] = "supports"
    sidecar["proofs"][0].update(support="supports", scope="exact")
    result = validate(mixed)
    assert result["assessments"]["claim"] == "SUPPORTED_AS_STATED"
    assert result["assessments"]["subject_node"] == "UNRESOLVED"


def test_europepmc_abstract_adapter_remains_actual_and_literal(mixed):
    legacy.install_abstract(mixed)
    result = validate(mixed)
    assert result["verified_quotes"] == 2 and result["assessments"]["literature"] == "PARTIAL"


@pytest.mark.parametrize("name,value", [("doi", "10.1234/wrong"), ("pmcid", "PMC999"),
                                        ("start", 999), ("extractor", "invented")])
def test_literal_metadata_and_offsets_still_reject(mixed, name, value):
    mixed[2]["proofs"][0][name] = value
    with pytest.raises(ReviewError):
        validate(mixed)


@pytest.mark.parametrize("scope,support", [("exact", "supports"), ("exact", "refutes"),
                                          ("partial", "refutes"), ("context", "refutes")])
def test_unqualified_literal_authority_is_never_silently_reclassified(mixed, scope, support):
    proof = next(item for item in mixed[2]["proofs"] if item["evidence_id"] == "literal-authority")
    proof.update(scope=scope, support=support)
    next(item for item in mixed[1]["evidence"] if item["evidence_id"] == "literal-authority")["support"] = support
    with pytest.raises(ReviewError, match="explicit context-only"):
        validate(mixed)


def test_resolved_modeling_uses_each_original_field_and_dimension(mixed):
    for axis in module.FIELDS:
        legacy.category(mixed[1], axis, "CORRECT")
    result = validate(mixed)
    assert all(result["assessments"][axis] == "CORRECT" for axis in module.FIELDS)


def edit_qualification(case, eid, change):
    root, review, sidecar = case
    proof = next(item for item in sidecar["proofs"] if item["evidence_id"] == eid)
    value = json.loads((root / proof["qualification"]["path"]).read_bytes())
    change(value)
    proof["qualification"] = put(root, proof["qualification"]["path"], value)
    bind_input(review, proof["qualification"])
    policy_for(case)


@pytest.mark.parametrize("field", ["predicate", "relation"])
def test_predicate_and_relation_capabilities_are_not_collapsed(mixed, field):
    legacy.category(mixed[1], "relation", "CORRECT")
    edit_qualification(mixed, "authority-" + field,
                       lambda value: value.update(coverage=[entry for entry in value["coverage"] if entry["dimension"] != "direction"]))
    with pytest.raises(ReviewError, match="field/dimension capabilities"):
        validate(mixed)


@pytest.mark.parametrize("dimension", sorted(literal.DETAILS["object_node"]))
def test_missing_named_dimension_cannot_be_filled_by_identifier_union(mixed, dimension):
    legacy.category(mixed[1], "object_node", "CORRECT")
    def remove(value):
        value["coverage"] = [entry for entry in value["coverage"] if entry["dimension"] != dimension]
    edit_qualification(mixed, "authority-object", remove)
    with pytest.raises(ReviewError):
        validate(mixed)


def test_dimension_cannot_hide_an_applicable_context_witness(mixed):
    dimensions(mixed, "object_node")["definition"]["evidence_ids"].remove("authority-object")
    with pytest.raises(ReviewError, match="omits applicable"):
        validate(mixed)


def test_context_and_partial_candidates_are_visible_but_not_exact(mixed):
    add_structural(mixed, "object", suffix="-context", support="context_only", disposition="CONTEXT_ONLY")
    add_structural(mixed, "subject", suffix="-partial", support="partial", disposition="PARTIAL")
    policy_for(mixed)
    result = validate(mixed)
    for name in ("authority-object-context", "authority-subject-partial"):
        assert not result["authority_candidates"][name]["qualification"]["eligible_coverage"]
        assert result["authority_candidates"][name]["qualification"]["context_coverage"]


def test_opposing_exact_same_dimension_requires_unresolved(mixed):
    add_structural(mixed, "object", suffix="-opposing", support="refutes")
    policy_for(mixed)
    legacy.category(mixed[1], "object_node", "INCORRECT")
    with pytest.raises(ReviewError, match="Opposing exact field/dimension"):
        validate(mixed)
    legacy.category(mixed[1], "object_node", "UNRESOLVED")
    assert validate(mixed)["assessments"]["object_node"] == "UNRESOLVED"


def test_correct_identity_and_refuted_category_are_distinct_dimensions(mixed):
    add_structural(mixed, "object", suffix="-category", support="refutes")
    policy_for(mixed)
    edit_qualification(mixed, "authority-object-category",
                       lambda value: value.update(coverage=[entry for entry in value["coverage"] if entry["dimension"] == "category_fit"]))
    edit_qualification(mixed, "authority-object",
                       lambda value: value.update(coverage=[entry for entry in value["coverage"] if entry["dimension"] != "category_fit"]))
    legacy.category(mixed[1], "object_node", "INCORRECT")
    assert validate(mixed)["assessments"]["object_node"] == "INCORRECT"


def report_claim(case):
    claim = legacy.category(case[1], "claim", "SUPPORTED_AS_STATED")
    dimensions(case, "claim")["assertion_scope"]["value"] = SCOPE
    claim.update(assertion_basis="source_report", report_witnesses={
        "scope": SCOPE, "source_instance_evidence_ids": ["source"],
        "identity_evidence_ids": ["authority-subject", "authority-object"],
        "definition_evidence_ids": ["authority-subject", "authority-predicate", "authority-relation", "authority-object"]})
    case[2]["proofs"][1]["axes"].append("claim")
    claim["evidence_ids"] = [*claim["evidence_ids"], "source"]
    for dimension in claim["dimensions"]:
        dimension["evidence_ids"] = [*dimension["evidence_ids"], "source"]
    return claim


def test_actual_qualified_source_report_requires_four_definition_fields(mixed):
    report_claim(mixed)
    assert validate(mixed)["assessments"]["claim"] == "SUPPORTED_AS_STATED"


def test_full_path_inherits_shared_refuting_report_witness_refusal(mixed):
    add_structural(mixed, "object", suffix="-opposing", support="refutes")
    policy_for(mixed)
    claim = report_claim(mixed)
    claim["report_witnesses"]["definition_evidence_ids"].append("authority-object-opposing")
    with pytest.raises(ReviewError, match="resolved source report requires supporting"):
        validate(mixed)


@pytest.mark.parametrize("field", ["subject", "predicate", "relation", "object"])
def test_source_report_definition_group_cannot_omit_an_original_field(mixed, field):
    claim = report_claim(mixed)
    claim["report_witnesses"]["definition_evidence_ids"].remove("authority-" + field)
    with pytest.raises(ReviewError):
        validate(mixed)


def test_source_report_definitions_cannot_be_identity_only(mixed):
    report_claim(mixed)
    edit_qualification(mixed, "authority-object",
                       lambda value: value.update(coverage=[entry for entry in value["coverage"] if entry["dimension"] != "definition"]))
    with pytest.raises(ReviewError, match="qualification capability"):
        validate(mixed)


def test_source_report_cannot_relabel_literal_authority_as_qualified(mixed):
    report_claim(mixed)
    claim = assessment(mixed, "claim")
    claim["report_witnesses"]["definition_evidence_ids"].append("literal-authority")
    claim["evidence_ids"].append("literal-authority")
    next(p for p in mixed[2]["proofs"] if p["evidence_id"] == "literal-authority")["axes"].append("claim")
    with pytest.raises(ReviewError):
        validate(mixed)


def test_structural_facts_do_not_supply_independent_biological_entailment(mixed):
    legacy.category(mixed[1], "claim", "SUPPORTED_AS_STATED")
    with pytest.raises(ReviewError, match="exact eligible"):
        validate(mixed)


@pytest.mark.parametrize("key", sorted(module.ANCHOR_FIELDS))
def test_missing_external_anchor_key_fails_closed(mixed, key):
    frozen = freeze(mixed)
    del frozen["anchors"][key]
    frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError, match="closed caller anchors"):
        validate(mixed, frozen)


@pytest.mark.parametrize("change", ["extra", "missing_id", "extra_id", "review", "packet", "proofs", "policy", "role_qualification_policy", "protocol", "protocol_document", "runtime", "composition_runtime", "role_composition_runtime"])
def test_frozen_caller_bindings_cannot_be_substituted(mixed, change):
    frozen = freeze(mixed)
    anchors = frozen["anchors"]
    if change == "extra":
        anchors["invented"] = True
    elif change == "missing_id":
        del anchors["evidence"]["paper"]
    elif change == "extra_id":
        anchors["evidence"]["invented"] = deepcopy(anchors["evidence"]["paper"])
    elif change == "review":
        mixed[1]["summary"] = "Unanchored changed judgment"
    elif change in {"packet", "proofs", "policy", "role_qualification_policy"}:
        anchors[change]["sha256"] = sha(b"different")
    elif change == "protocol":
        anchors["protocol_id"] = "unrelated-protocol"
    elif change == "protocol_document":
        anchors["protocol"]["sha256"] = sha(b"different protocol document")
    else:
        anchors[change]["components"]["fact_replay"] = sha(b"different")
        anchors[change + "_sha256"] = sha(encode(anchors[change]))
    frozen["expected_anchors_sha256"] = sha(encode(anchors))
    with pytest.raises(ReviewError):
        validate(mixed, frozen)


def test_expected_anchor_digest_is_not_adopted_from_submitted_record(mixed):
    frozen = freeze(mixed)
    frozen["anchors"]["protocol_id"] = "self-submitted"
    with pytest.raises(ReviewError, match="Caller anchor digest differs"):
        validate(mixed, frozen)


@pytest.mark.parametrize("path", ["packet.json", "source.json", "paper.xml", "authority/authority-object.obo",
                                   "authority/authority-object.binding.json", "authority/authority-object.definition.json",
                                   "authority/authority-object.qualification.json", "policy.json", "protocol.json", "proofs.json"])
def test_actual_retained_input_drift_is_rejected(mixed, path):
    frozen = freeze(mixed)
    file = mixed[0] / path
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(ReviewError):
        validate(mixed, frozen)


@pytest.mark.parametrize("field", ["summary", "locator", "reference", "snapshot_sha256", "quote"])
def test_canonical_structural_evidence_cannot_be_detached_from_replay(mixed, field):
    item = next(item for item in mixed[1]["evidence"] if item["evidence_id"] == "authority-object")
    item[field] = sha(b"changed") if field == "snapshot_sha256" else "Changed synthetic text"
    with pytest.raises(ReviewError):
        validate(mixed)


def test_actual_shared_synthetic_save_and_readback_are_append_only(mixed):
    root, review, _ = mixed
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", "https://github.com/CultureBotAI/EdgeMech.git"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.invalid",
                    "commit", "--allow-empty", "-qm", "Synthetic baseline"], check=True, capture_output=True)
    review["source"]["git_revision"] = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    frozen = freeze(mixed)
    result = module.save_occurrence_review(root, review, "packet.json", "proofs.json", **frozen)
    path = root / result["review"]
    yaml, markdown = path.read_bytes(), path.with_name("review.md").read_bytes()
    assert yaml and markdown and result["verified_quotes"] == 2
    assert read_review(root, result["review"]) == review
    checked = module.check_occurrence_review(root, result["review"], "packet.json", "proofs.json", **frozen)
    assert checked["assessments"] == result["assessments"]
    with pytest.raises(ReviewError, match="already exists"):
        module.save_occurrence_review(root, review, "packet.json", "proofs.json", **frozen)
    assert path.read_bytes() == yaml and path.with_name("review.md").read_bytes() == markdown
    original_inputs = {item["path"]: (root / item["path"]).read_bytes() for item in review["source"]["inputs"]}
    second = deepcopy(review)
    second.update(review_id="20000101T000001Z-fixture-second", finished_at="2000-01-01T00:00:01Z")
    second_frozen = deepcopy(frozen)
    second_frozen["anchors"]["review_sha256"] = sha(encode(second))
    second_frozen["expected_anchors_sha256"] = sha(encode(second_frozen["anchors"]))
    second_result = module.save_occurrence_review(root, second, "packet.json", "proofs.json", **second_frozen)
    second_path = root / second_result["review"]
    assert second_path != path and second_path.read_bytes() and second_path.with_name("review.md").read_bytes()
    assert read_review(root, second_result["review"]) == second
    assert module.check_occurrence_review(root, second_result["review"], "packet.json", "proofs.json", **second_frozen)["verified_quotes"] == 2
    assert module.check_occurrence_review(root, result["review"], "packet.json", "proofs.json", **frozen)["verified_quotes"] == 2
    assert path.read_bytes() == yaml and path.with_name("review.md").read_bytes() == markdown
    assert all((root / relative).read_bytes() == raw for relative, raw in original_inputs.items())


def test_v1_stays_explicit_and_rejects_the_prospective_profile(mixed):
    freeze(mixed)
    with pytest.raises(ReviewError, match="Wrong occurrence profile"):
        literal.validate_occurrence_review(mixed[0], mixed[1], "packet.json", "proofs.json")


@pytest.mark.parametrize("alias", ["doi", "pmid", "pmcid", "pmcid_omitted", "distinct"])
def test_mixed_structural_inputs_do_not_reset_paper_alias_quote_budgets(mixed, alias):
    root, review, sidecar = mixed
    jats_proof, jats_evidence = deepcopy(sidecar["proofs"][0]), deepcopy(review["evidence"][0])
    raw = (root / "paper.xml").read_text().replace(
        "<title-group>", '<article-id pub-id-type="pmid">456</article-id><title-group>')
    new_pin = put(root, "paper.xml", raw.encode())
    bind_input(review, new_pin)
    jats_proof["input"] = new_pin
    jats_evidence["snapshot_sha256"] = new_pin["sha256"]
    quote = " ".join("word" + str(i) for i in range(20))
    legacy.install_abstract(mixed, pmid="456" if alias == "pmid" else "789",
                            doi="10.1234/fixture" if alias == "doi" else "",
                            pmcid="PMC123" if alias.startswith("pmcid") else None, quote=quote)
    if alias == "pmcid_omitted":
        del sidecar["proofs"][0]["pmcid"]
    jats_proof["evidence_id"] = jats_evidence["evidence_id"] = "full-paper"
    legacy.link_proof(mixed, jats_proof, jats_evidence)
    if alias == "distinct":
        assert validate(mixed)["verified_quotes"] == 3
    else:
        with pytest.raises(ReviewError, match="25-word excerpt per source"):
            validate(mixed)


def test_exact_opposing_papers_remain_visible_and_require_conflict(mixed):
    _, review, sidecar = mixed
    sidecar["proofs"][0].update(scope="exact", support="supports")
    review["evidence"][0]["support"] = "supports"
    opposite, item = deepcopy(sidecar["proofs"][0]), deepcopy(review["evidence"][0])
    opposite.update(evidence_id="opposing-paper", support="refutes")
    item.update(evidence_id="opposing-paper", support="refutes")
    legacy.link_proof(mixed, opposite, item)
    legacy.category(review, "claim", "SUPPORTED_AS_STATED")
    legacy.category(review, "literature", "SUPPORTS")
    with pytest.raises(ReviewError, match="Opposing exact claim"):
        validate(mixed)
    legacy.category(review, "claim", "CONFLICTING_EVIDENCE")
    legacy.category(review, "literature", "CONFLICTING")
    result = validate(mixed)
    assert result["assessments"]["claim"] == "CONFLICTING_EVIDENCE"
    assert result["verified_quotes"] == 3


def test_post_save_input_drift_refuses_success_and_preserves_actual_pair(mixed, monkeypatch):
    root, review, _ = mixed
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", "https://github.com/CultureBotAI/EdgeMech.git"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.invalid",
                    "commit", "--allow-empty", "-qm", "Synthetic baseline"], check=True, capture_output=True)
    review["source"]["git_revision"] = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    frozen = freeze(mixed)
    actual_writer = module.save_review
    published = []
    def write_then_fixture_drift(*args, **kwargs):
        path = actual_writer(*args, **kwargs)
        published.append((path, path.read_bytes(), path.with_name("review.md").read_bytes()))
        source = root / "authority/authority-object.obo"
        source.write_bytes(source.read_bytes() + b"\n")
        return path
    # Only the candidate's reference is wrapped; actual shared serializer runs.
    # No v1, shared source or campaign input is patched or modified.
    monkeypatch.setattr(module, "save_review", write_then_fixture_drift)
    with pytest.raises(ReviewError, match="Retained input changed"):
        module.save_occurrence_review(root, review, "packet.json", "proofs.json", **frozen)
    assert len(published) == 1
    path, yaml, markdown = published[0]
    assert path.read_bytes() == yaml and path.with_name("review.md").read_bytes() == markdown


@pytest.mark.parametrize("disposition,scope", [("PARTIAL", "partial"), ("CONTEXT_ONLY", "context")])
def test_context_only_capabilities_cannot_resolve_modeling(mixed, disposition, scope):
    def change(value):
        for entry in value["coverage"]:
            entry.update(disposition=disposition, scope=scope, review_receipt_sha256=None)
    edit_qualification(mixed, "authority-object", change)
    legacy.category(mixed[1], "object_node", "CORRECT")
    with pytest.raises(ReviewError, match="exact supporting field/dimension"):
        validate(mixed)
    legacy.category(mixed[1], "object_node", "UNRESOLVED")
    assert validate(mixed)["assessments"]["object_node"] == "UNRESOLVED"


@pytest.mark.parametrize("field", ["predicate", "relation"])
def test_report_requires_capability_for_each_populated_original_relation_field(mixed, field):
    report_claim(mixed)
    edit_qualification(mixed, "authority-" + field,
                       lambda value: value.update(coverage=[entry for entry in value["coverage"] if entry["purpose"] != "source_report"]))
    with pytest.raises(ReviewError, match="explicit scoped qualification capability"):
        validate(mixed)


def test_protocol_document_must_be_in_review_source_closure(mixed):
    mixed[1]["source"]["inputs"] = [item for item in mixed[1]["source"]["inputs"] if item["path"] != "protocol.json"]
    with pytest.raises(ReviewError, match="Input not bound to review"):
        validate(mixed)

def role_policy_for(case, policy=None):
    root, review, sidecar = case
    if policy is None:
        policy = json.loads((root / "role-policy.json").read_bytes())
    policy["registrations"] = [{"registration_id": json.loads((root / proof["qualification"]["path"]).read_bytes())["registration_id"],
                                "sha256": proof["qualification"]["sha256"]}
                               for proof in sidecar["proofs"] if proof["kind"] == module.ROLE_STRUCTURED]
    bind_input(review, put(root, "role-policy.json", policy))


def add_role(case, *, support="supports", disposition="QUALIFIED_EXACT"):
    root, review, sidecar = case
    candidate = role_case_factory.case.__wrapped__()
    candidate["original"] = original(case)
    candidate["binding"]["packet_binding"] = derive_source_binding(**candidate["original"])
    candidate["binding"]["evidence_id"] = "role-relation"
    role_case_factory.repin(candidate)
    scope = {"QUALIFIED_EXACT": "exact", "PARTIAL": "partial", "CONTEXT_ONLY": "context"}[disposition]
    args = role_factory.preparation(candidate, scope=scope, support=support)
    prepared = role_composition.prepare_role_witness(**args)
    registration, policy = role_factory.qualification_records(prepared, disposition=disposition)
    template = registration["coverage"][0]
    registration["coverage"] = [
        {**deepcopy(template), "coverage_id": "role-model-" + dimension,
         "purpose": "definition" if dimension == "definition" else "modeling", "dimension": dimension,
         "assertion_scope": SCOPE} for dimension in sorted(literal.DETAILS["relation"] | {"definition"})]
    registration["coverage"].append({**deepcopy(template), "coverage_id": "role-report-definition",
                                     "purpose": "source_report", "axis": "claim", "assertion_scope": SCOPE})
    policy["protocol_id"] = "synthetic-198-unregistered"
    paths = {
        "input": put(root, "authority/role-definition.xml", args["definition_source_raw"]),
        "bridge": put(root, "authority/role-bridge.json", args["bridge_raw"]),
        "binding": put(root, "authority/role-binding.json", args["role_binding_raw"]),
        "role_policy": put(root, "authority/role-binding-policy.json", args["role_policy_raw"]),
        "use": put(root, "authority/role-use.json", args["evidence_use_raw"]),
        "qualification": put(root, "authority/role-qualification.json", registration),
    }
    for item in paths.values():
        bind_input(review, item)
    sidecar["proofs"].append({"kind": module.ROLE_STRUCTURED, "evidence_id": "role-relation", **paths,
                              "explanation": deepcopy(candidate["explanation"])})
    use = prepared["evidence_use"]
    review["evidence"].append({"evidence_id": "role-relation", "kind": "authority",
                               "reference": use["reference"], "locator": use["locator"],
                               "accessed_at": "2000-01-01T00:00:00Z", "support": use["support"],
                               "summary": candidate["explanation"]["text"], "snapshot_sha256": paths["input"]["sha256"]})
    for item in review["assessments"]:
        dims = {entry["name"]: entry for entry in item["dimensions"]}
        if dims["axis"]["value"] in use["axes"]:
            item["evidence_ids"].append("role-relation")
            for dimension in dims.values():
                dimension["evidence_ids"].append("role-relation")
    role_policy_for(case, policy)


def remove_evidence(case, eid):
    _, review, sidecar = case
    review["evidence"] = [item for item in review["evidence"] if item["evidence_id"] != eid]
    sidecar["proofs"] = [item for item in sidecar["proofs"] if item["evidence_id"] != eid]
    for item in review["assessments"]:
        item["evidence_ids"] = [value for value in item["evidence_ids"] if value != eid]
        for dimension in item["dimensions"]:
            dimension["evidence_ids"] = [value for value in dimension["evidence_ids"] if value != eid]
    policy_for(case)


@pytest.fixture
def role_mixed(mixed):
    add_role(mixed)
    remove_evidence(mixed, "authority-relation")
    return mixed

def test_role_and_paper_actual_mixture_preserves_all_false_flags_and_quote_counts(role_mixed):
    result = validate(role_mixed)
    assert len(result["assessments"]) == 6
    assert result["verified_evidence"] == 7 and result["verified_quotes"] == 2
    assert result["verified_structural_facts"] == 3 and result["verified_definition_replays"] == 4
    assert result["verified_role_definition_replays"] == result["verified_identifier_bridges"] == 1
    role = result["authority_candidates"]["role-relation"]
    assert role["binding"]["entity"] == "RO:0002215"
    assert role["binding"]["role_definition"]["source_entity"] == role_case_factory.ENTITY
    assert role["candidate_replay"]["qualified_capabilities"] == []
    assert role["candidate_replay"]["native_admission"] is False
    assert result["scientific_approval"] is result["native_profile_admitted"] is False
    assert result["kg_admissions"] == result["calibration_credit"] == result["production_credit"] == 0


def test_exact_role_coverage_requires_independent_predicate_coverage(role_mixed):
    legacy.category(role_mixed[1], "relation", "CORRECT")
    assert validate(role_mixed)["assessments"]["relation"] == "CORRECT"
    edit_qualification(role_mixed, "authority-predicate",
                       lambda value: value.update(coverage=[item for item in value["coverage"] if item["dimension"] != "direction"]))
    with pytest.raises(ReviewError, match="field/dimension capabilities"):
        validate(role_mixed)


def test_role_source_report_definition_does_not_erase_other_original_fields(role_mixed):
    claim = report_claim(role_mixed)
    claim["report_witnesses"]["definition_evidence_ids"].remove("authority-relation")
    claim["report_witnesses"]["definition_evidence_ids"].append("role-relation")
    assert validate(role_mixed)["assessments"]["claim"] == "SUPPORTED_AS_STATED"
    edit_qualification(role_mixed, "authority-predicate",
                       lambda value: value.update(coverage=[item for item in value["coverage"] if item["purpose"] != "source_report"]))
    with pytest.raises(ReviewError, match="explicit scoped qualification capability"):
        validate(role_mixed)


@pytest.mark.parametrize("support,disposition", [("context_only", "CONTEXT_ONLY"), ("partial", "PARTIAL")])
def test_partial_role_never_resolves_relation_modeling(mixed, support, disposition):
    add_role(mixed, support=support, disposition=disposition)
    remove_evidence(mixed, "authority-relation")
    assert validate(mixed)["assessments"]["relation"] == "UNRESOLVED"
    legacy.category(mixed[1], "relation", "CORRECT")
    with pytest.raises(ReviewError, match="field/dimension capabilities"):
        validate(mixed)


def test_exact_role_and_fact_conflict_requires_unresolved(mixed):
    add_role(mixed, support="refutes")
    legacy.category(mixed[1], "relation", "INCORRECT")
    with pytest.raises(ReviewError, match="Opposing exact field/dimension"):
        validate(mixed)
    legacy.category(mixed[1], "relation", "UNRESOLVED")
    assert validate(mixed)["assessments"]["relation"] == "UNRESOLVED"


@pytest.mark.parametrize("field", ["summary", "reference", "locator", "support", "snapshot_sha256"])
def test_canonical_role_evidence_cannot_change_bound_authorship_or_use(role_mixed, field):
    evidence = next(item for item in role_mixed[1]["evidence"] if item["evidence_id"] == "role-relation")
    evidence[field] = "refutes" if field == "support" else ("0" * 64 if field == "snapshot_sha256" else "Changed value")
    with pytest.raises(ReviewError):
        validate(role_mixed)


@pytest.mark.parametrize("field", ["input", "bridge", "binding", "role_policy", "use", "qualification"])
def test_role_input_bytes_drift_after_frozen_anchors_refuses(role_mixed, field):
    frozen = freeze(role_mixed)
    proof = next(item for item in role_mixed[2]["proofs"] if item["kind"] == module.ROLE_STRUCTURED)
    path = role_mixed[0] / proof[field]["path"]
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ReviewError):
        validate(role_mixed, frozen)


def test_role_policy_cannot_be_substituted_with_old_fact_policy(role_mixed):
    frozen = freeze(role_mixed)
    frozen["anchors"]["role_qualification_policy"] = deepcopy(frozen["anchors"]["policy"])
    frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError):
        validate(role_mixed, frozen)


def test_role_mixture_preserves_paper_alias_quote_budget(role_mixed):
    test_mixed_structural_inputs_do_not_reset_paper_alias_quote_budgets(role_mixed, "doi")


def test_role_mixture_actual_synthetic_append_and_readback(role_mixed):
    test_actual_shared_synthetic_save_and_readback_are_append_only(role_mixed)


