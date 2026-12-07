#!/usr/bin/env python3
"""Candidate: validate v4 with frozen supplemental context and definition associations.

Purpose/date: issues220/228/267, 2026-12-03; original schema behavior is retained.
Inputs: separately expected raw pins for the frozen execution selector, manifest,
and subsequently reviewed case binding. No expected trust is inferred from a
reviewer's submitted anchors. Outputs: an in-memory validation result and typed
source mappings. An explicit successor schema permits separately registered
external predicate-definition authorities after actual scoped role qualification.
No writer, launcher, SAVE, seal, admission or legacy dispatch.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import calibration_round_20261116 as rounds

from edgemech import occurrence_profile as local

SCHEMA = "edgemech-scientific-review-execution/supplemental-context-v1-candidate"
CASE_SCHEMA = "edgemech-scientific-review-case-binding/supplemental-context-v1-candidate"
UNION_SCHEMA = "edgemech-scientific-review-execution/role-union-supplemental-context-v1-candidate"
UNION_CASE_SCHEMA = "edgemech-scientific-review-case-binding/role-union-supplemental-context-v1-candidate"
HELPER = "scripts/adhoc/scientific_review_context_binding_20261202.py"
STATIC_FIELDS = {
    "protocol", "protocol_id", "policy", "role_qualification_policy",
    "category_qualification_policy", "runtime", "runtime_sha256",
    "composition_runtime", "composition_runtime_sha256", "role_composition_runtime",
    "role_composition_runtime_sha256", "category_composition_runtime",
    "category_composition_runtime_sha256", "adapter_runtime", "adapter_runtime_sha256",
}
POLICY_FIELDS = {"protocol", "policy", "role_qualification_policy", "category_qualification_policy"}
SELECTOR_FIELDS = {"schema", "review_profile", "runtime", "runtime_sha256", "reviewers", "cases"}
CASE_FIELDS = {
    "case_id", "occurrence_id", "packet", "static_anchors", "primary_inputs",
    "context_classifications", "paper_exclusions", "supplemental_contexts",
}
BINDING_FIELDS = {
    "schema", "selector", "manifest", "case_id", "packet", "reviewer", "review",
    "proofs", "anchors", "registration", "authored_inputs", "review_sha256",
    "anchors_sha256", "registration_sha256",
}


SUPPLEMENTAL_PROFILE = "edgemech-supplemental-nonpaper-context-source/v1-candidate"
SUPPLEMENTAL_FIELDS = {
    "profile", "registration_id", "case_id", "occurrence_id", "input",
    "source_kind", "source_review", "source_version", "scope", "eligibility",
    "proof_verified",
}


EXTERNAL_UNION_SCHEMA = "edgemech-scientific-review-execution/external-definition-v1-candidate"
EXTERNAL_UNION_CASE_SCHEMA = "edgemech-scientific-review-case-binding/external-definition-v1-candidate"
EXTERNAL_PROFILE = "edgemech-external-predicate-definition-association/v1-candidate"
EXTERNAL_FIELDS = {
    "profile", "registration_id", "case_id", "occurrence_id", "packet", "proof",
    "qualification_policy", "source", "source_entity", "legacy_membership", "coverage",
}
EXTERNAL_PROOF_FIELDS = {
    "evidence_id", "kind", "input", "bridge", "binding", "role_policy", "use", "qualification",
}
EXTERNAL_SOURCE_FIELDS = {
    "format", "identity", "reference", "sha256", "version", "version_role",
    "original_generating_version",
}
EXTERNAL_COVERAGE_FIELDS = {
    "coverage_id", "purpose", "axis", "dimension", "semantic_role", "original_field",
    "original_id", "assertion_scope", "scope", "disposition", "review_receipt_sha256",
}


# This branch freezes source facts, not a reviewer's selected witness.
SOURCE_UNION_SCHEMA = "edgemech-scientific-review-execution/external-definition-source-v1-candidate"
SOURCE_UNION_CASE_SCHEMA = "edgemech-scientific-review-case-binding/external-definition-source-v1-candidate"
SOURCE_PROFILE = "edgemech-external-predicate-definition-source/v1-candidate"
SOURCE_FIELDS = {
    "profile", "source_registration_id", "case_id", "occurrence_id", "packet", "input",
    "bridge", "source", "source_entity", "legacy_membership", "permitted_use",
    "source_kind", "source_review", "role_policy_constraints",
    "source_navigation_only", "qualification_granted",
}
DEFINITION_USE = {
    "purpose": "definition", "axis": "relation", "dimension": "definition",
    "semantic_role": "predicate", "original_field": "relation",
    "complete_source_report": False, "original_generating_version": "NOT_ESTABLISHED",
}
ROLE_POLICY_TEMPLATE_FIELDS = {
    "profile", "status", "original_field", "original_role", "bridge",
    "source_identity", "ontology_iri", "capabilities",
}


# A distinct schema adds only independently registered literal paper context.
PAPER_SOURCE_UNION_SCHEMA = "edgemech-scientific-review-execution/paper-context-source-v1-candidate"
PAPER_SOURCE_UNION_CASE_SCHEMA = "edgemech-scientific-review-case-binding/paper-context-source-v1-candidate"
PAPER_CONTEXT_PROFILE = "edgemech-registered-abstract-taxonomic-context/v1-candidate"
PAPER_CONTEXT_FIELDS = {
    "profile", "source_registration_id", "case_id", "occurrence_id", "packet",
    "input", "source_review", "publication", "permitted_use",
    "source_navigation_only", "qualification_granted",
}
PAPER_PUBLICATION_FIELDS = {
    "kind", "title", "doi", "pmid", "pmcid", "reference", "inspected_extent",
}
PAPER_CONTEXT_USE = {
    "purpose": "taxonomic_context", "scope": "context",
    "supports": ["context_only", "unknown"],
    "axes": ["claim", "literature", "subject_node"],
    "source_instance": False, "qualified_identity_definition": False,
}


def _paper_contexts(reader, manifest, case):
    """Check source registration and primary identity; do not select a passage."""
    rows = case.get("external_paper_contexts", [])
    rounds.require(type(rows) is list, "Paper context rows must be explicit")
    if not rows:
        return {}
    rounds.require(reader is not None, "Registered paper context requires pinned reader")
    files = {r["path"]: r for r in manifest["files"]}
    original = next((c for c in manifest["cases"] if c["case_id"] == case["case_id"]), None)
    rounds.require(original is not None and original["occurrence_id"] == case["occurrence_id"]
                   and original["packet_path"] == case["packet"]["path"],
                   "Paper context original case differs")
    forbidden = {eid for r in files.values() for eid in r.get("evidence_ids", [])}
    forbidden |= {r["registration_id"] for r in case["supplemental_contexts"]}
    forbidden |= {r["source_registration_id"]
                  for r in case.get("external_definition_sources", [])}
    output, ids = {}, set()
    for row in rows:
        closed(row, PAPER_CONTEXT_FIELDS, "registered abstract context")
        identity = rounds.text(row["source_registration_id"], "paper context ID")
        rounds.require(row["profile"] == PAPER_CONTEXT_PROFILE
                       and identity.startswith("paper-context-source:")
                       and identity != "paper-context-source:"
                       and identity not in forbidden and identity not in ids,
                       "Unknown, original or duplicate paper context identity")
        rounds.require(row["case_id"] == case["case_id"]
                       and row["occurrence_id"] == case["occurrence_id"]
                       and row["packet"] == case["packet"]
                       and row["source_navigation_only"] is True
                       and row["qualification_granted"] is False,
                       "Paper registration cannot change case or grant qualification")
        rounds.require(row["permitted_use"] == PAPER_CONTEXT_USE
                       and row["permitted_use"]["source_instance"] is False
                       and row["permitted_use"]["qualified_identity_definition"] is False,
                       "Paper registration exceeds inspected taxonomic-context capability")
        for name, role in (("input", "paper_context_source"), ("source_review", "source_review")):
            item = pin(row[name])
            member = files.get(item["path"], {})
            rounds.require(case["primary_inputs"].get(item["path"]) == item["sha256"]
                           and member.get("sha256") == item["sha256"]
                           and member.get("evidence_ids") == []
                           and member.get("role") == role
                           and member.get("visibility") == "coordinator_only",
                           "Paper dependency must be an ID-free frozen primary member")
            reader.raw(item)
        raw = row["input"]
        rounds.require(raw["path"] != row["source_review"]["path"]
                       and raw["path"] not in output
                       and raw["path"] not in {c["packet_path"] for c in manifest["cases"]}
                       and raw["path"] not in {r["input"]["path"] for r in case["context_classifications"]}
                       and raw["path"] not in {r["input"]["path"] for r in case["supplemental_contexts"]}
                       and raw["path"] not in {r["input"]["path"] for r in case.get("external_definition_sources", [])},
                       "Paper context cannot replace original or nonpaper source roles")
        publication = closed(row["publication"], PAPER_PUBLICATION_FIELDS, "abstract identity")
        rounds.require(publication["kind"] == "europepmc_abstract"
                       and publication["inspected_extent"] == "abstract",
                       "This registration permits the inspected abstract only")
        # Reuse the ordinary primary MED parser. No quote or inferred full text.
        _, aliases = local.adapter.prior.literal._europepmc_abstract(reader.raw(raw), publication)
        exclusion = case["paper_exclusions"]
        alias_values = {a.lower() for a in aliases} | {a.split(":", 1)[1].lower() for a in aliases}
        rounds.require(raw["sha256"] not in exclusion["sha256s"]
                       and not alias_values & {v.lower() for v in exclusion["identifiers"]}
                       and publication["reference"] not in exclusion["references"],
                       "Registered context cannot relabel an excluded paper")
        output[raw["path"]] = deepcopy(row)
        ids.add(identity)
    return output


def _paper_context_proof(row, proof):
    """Limit association capability; ordinary literal replay remains mandatory."""
    rounds.require("manifest_evidence_id" not in proof
                   and "paper_context_registration_id" not in proof
                   and proof["input"] == row["input"]
                   and proof["evidence_id"] != row["source_registration_id"],
                   "Paper proof cannot replace original or registration identity")
    rounds.require(all(proof.get(k) == v for k, v in row["publication"].items()),
                   "Paper proof publication/extent differs from frozen registration")
    use = row["permitted_use"]
    axes = proof["axes"]
    rounds.require(proof["scope"] == use["scope"] == "context"
                   and proof["support"] in use["supports"]
                   and type(axes) is list and axes and len(axes) == len(set(axes))
                   and set(axes) <= set(use["axes"])
                   and (not {"claim", "literature"} & set(axes)
                        or {"claim", "literature"} <= set(axes)),
                   "Paper proof exceeds registered context scope/support/axes")


def _paper_context_preflight(case, sidecar):
    rows = {r["input"]["path"]: r for r in case.get("external_paper_contexts", [])}
    for proof in sidecar["proofs"]:
        row = rows.get(proof["input"]["path"])
        if row is not None:
            _paper_context_proof(row, proof)


def _paper_context_mapping(row, proof):
    _paper_context_proof(row, proof)
    return {
        "paper_context_id": row["source_registration_id"], "input": deepcopy(row["input"]),
        "source_review": deepcopy(row["source_review"]),
        "publication": deepcopy(row["publication"]), "permitted_use": deepcopy(row["permitted_use"]),
        "representation": "literal_paper_context", "proof_verified": True,
        "scope": "context", "support": proof["support"], "axes": sorted(proof["axes"]),
        "eligibility": "none",
    }



def _source_associations(manifest, case):
    """Validate frozen navigation facts; this does not qualify any authored proof."""
    rows = case.get("external_definition_sources", [])
    rounds.require(type(rows) is list, "External source rows must be explicit")
    if "external_definition_sources" not in case:
        return {}
    declaration = closed(case["late_policy_constraints"], {"role_qualification_policy"},
                         "late policy declaration")["role_qualification_policy"]
    closed(declaration, {"source_registration_ids", "replay_implementation_sha256"},
           "late role policy constraints")
    rounds.require(declaration["replay_implementation_sha256"]
                   == case["static_anchors"]["role_composition_runtime_sha256"],
                   "Late role policy runtime differs from frozen runtime")
    files = {r["path"]: r for r in manifest["files"]}
    original = next((c for c in manifest["cases"] if c["case_id"] == case["case_id"]), None)
    rounds.require(original is not None and original["occurrence_id"] == case["occurrence_id"]
                   and original["packet_path"] == case["packet"]["path"],
                   "External source original case differs")
    original_ids = {eid for item in files.values() for eid in item.get("evidence_ids", [])}
    supplemental = _supplemental_contexts(manifest, case)
    forbidden_ids = original_ids | {r["registration_id"] for r in supplemental.values()}
    classes = {c["input"]["path"]: c for c in case["context_classifications"]}
    output, ids = {}, []
    for row in rows:
        closed(row, SOURCE_FIELDS, "external definition source")
        identity = rounds.text(row["source_registration_id"], "external source registration ID")
        rounds.require(row["profile"] == SOURCE_PROFILE
                       and identity.startswith("external-definition-source:")
                       and identity != "external-definition-source:"
                       and identity not in ids and identity not in forbidden_ids,
                       "Unknown or repeated external source identity")
        rounds.require(row["case_id"] == case["case_id"]
                       and row["occurrence_id"] == case["occurrence_id"]
                       and row["packet"] == case["packet"]
                       and row["source_navigation_only"] is True
                       and row["qualification_granted"] is False,
                       "Source association cannot grant qualification or change case")
        # Equality alone would accept 0/1 for booleans.
        rounds.require(row["permitted_use"] == DEFINITION_USE
                       and row["permitted_use"]["complete_source_report"] is False,
                       "External source permits predicate definition only")
        for name in ("input", "bridge", "source_review"):
            item = pin(row[name])
            rounds.require(case["primary_inputs"].get(item["path"]) == item["sha256"]
                           and files.get(item["path"], {}).get("sha256") == item["sha256"],
                           "External source dependency is not frozen primary")
        raw = row["input"]
        member = files[raw["path"]]
        legacy = closed(row["legacy_membership"], {"member", "case_ids"}, "legacy membership")
        owners = sorted(c["case_id"] for c in manifest["cases"]
                        if set(c["evidence_ids"]) & set(member.get("evidence_ids", [])))
        rounds.require(legacy["member"] == member and legacy["case_ids"] == owners
                       and bool(owners) and bool(member.get("evidence_ids"))
                       and not set(original["evidence_ids"]) & set(member["evidence_ids"])
                       and member["role"] in {"authority", "context_source"}
                       and member["visibility"] == "coordinator_only"
                       and raw["path"] not in {c["packet_path"] for c in manifest["cases"]}
                       and raw["path"] not in output and raw["path"] not in supplemental,
                       "External source must preserve distinct legacy membership")
        source = closed(row["source"], EXTERNAL_SOURCE_FIELDS, "external source facts")
        version = closed(source["version"], {"kind", "value"}, "external source version")
        rounds.require(source["sha256"] == raw["sha256"]
                       and source["format"] == "rdfxml_role_definition_context"
                       and version["kind"] == "embedded"
                       and source["version_role"] == "inspected_retained_release"
                       and source["original_generating_version"] == "NOT_ESTABLISHED",
                       "External source version/role differs")
        for value in (source["identity"], source["reference"], version["value"], row["source_entity"]):
            rounds.text(value, "external source identity")
        classification = classes.get(raw["path"])
        rounds.require(classification == {key: row[key] for key in
                                          ("input", "source_kind", "source_review")}
                       and row["source_kind"] in local.adapter.SOURCE_KINDS
                       and files[row["source_review"]["path"]].get("role") == "source_review"
                       and files[row["source_review"]["path"]].get("evidence_ids") == []
                       and files[row["source_review"]["path"]].get("visibility") == "coordinator_only"
                       and row["bridge"]["path"] != raw["path"]
                       and row["bridge"]["sha256"] != raw["sha256"]
                       and row["source_review"]["path"] not in {raw["path"], row["bridge"]["path"]},
                       "External source lacks separate frozen context classification")
        template = closed(row["role_policy_constraints"], ROLE_POLICY_TEMPLATE_FIELDS,
                          "binding-free role policy")
        role = local.adapter.prior.role_composition.role
        rounds.require(template["profile"] == role.POLICY_PROFILE
                       and template["status"] == "PROPOSED_UNREGISTERED"
                       and template["original_field"] == "relation"
                       and template["original_role"] == "predicate"
                       and template["source_identity"] == source["identity"]
                       and template["bridge"]["sha256"] == row["bridge"]["sha256"]
                       and template["capabilities"] == ["identifier_bridge", "definition_context"],
                       "Frozen role policy broadens source capabilities")
        closed(template["bridge"], {"identity", "reference", "sha256", "version", "namespace"},
               "frozen role bridge")
        for name in ("identity", "reference", "version", "namespace"):
            rounds.text(template["bridge"][name], "role bridge " + name)
        rounds.text(template["ontology_iri"], "role ontology IRI")
        output[raw["path"]] = deepcopy(row)
        ids.append(identity)
    rounds.require(declaration["source_registration_ids"] == ids,
                   "Late policy declaration differs from frozen source registrations")
    return output


def _own_role_proofs(reader, case, sidecar, authored_inputs, reviewer):
    """Preflight own artifacts without substituting metadata for actual qualification."""
    authored = input_map(authored_inputs)
    primary = input_map(case["primary_inputs"])
    rounds.require(not primary.keys() & authored.keys(), "Own inputs replace frozen primary")
    namespace = Path(relative(reviewer["namespace"]))
    rows = {r["input"]["path"]: r for r in case.get("external_definition_sources", [])}
    result = {}
    for proof in sidecar["proofs"]:
        row = rows.get(proof["input"]["path"])
        if row is None:
            continue
        eid = rounds.text(proof["evidence_id"], "own role proof ID")
        rounds.require(eid not in result and "manifest_evidence_id" not in proof
                       and proof["kind"] == local.adapter.prior.ROLE_STRUCTURED
                       and proof["input"] == row["input"] and proof["bridge"] == row["bridge"]
                       and eid != row["source_registration_id"]
                       and eid not in row["legacy_membership"]["member"]["evidence_ids"],
                       "Own proof differs from neutral source association")
        own_paths = set()
        for name in ("binding", "use", "qualification", "role_policy"):
            item = pin(proof[name])
            path = Path(item["path"])
            rounds.require(path.is_relative_to(namespace) and path != namespace
                           and authored.get(item["path"]) == item["sha256"]
                           and item["path"] not in own_paths,
                           "Role artifact is not a distinct own authored input")
            own_paths.add(item["path"])
            reader.raw(item)
        policy = reader.json(proof["role_policy"])
        rounds.require(policy == {**row["role_policy_constraints"],
                                  "binding_sha256": proof["binding"]["sha256"]},
                       "Own role policy differs from frozen source constraints")
        binding = reader.json(proof["binding"])
        rounds.require(binding.get("evidence_id") == eid
                       and binding.get("source_entity") == row["source_entity"]
                       and binding.get("explanation", {}).get("author_id") == reviewer["id"],
                       "Role binding is not this author's own proof")
        result[eid] = row
    return result


def verify_static_anchors(reader, case, anchors, sidecar, authored_inputs, reviewer):
    """Shared receiver/binder check, given independently held anchors and own closure.

    This function does not issue or authenticate those anchors. The caller must
    supply their expected digest independently of the submitted proof and policy.
    Native replay and all shared qualification checks remain mandatory afterward.
    """
    _paper_context_preflight(case, sidecar)
    source_branch = "external_definition_sources" in case
    for key, value in case["static_anchors"].items():
        if source_branch and key == "role_qualification_policy":
            continue
        rounds.require(anchors.get(key) == value, "Late static anchor differs: " + key)
    if not source_branch:
        return
    qualification = local.adapter.prior.role_composition.qualification
    default_pin = case["static_anchors"]["role_qualification_policy"]
    default = qualification.validate_role_policy(reader.raw(default_pin), default_pin["sha256"])
    rounds.require(default["protocol_id"] == case["static_anchors"]["protocol_id"]
                   and default["review_receipt_sha256s"] == [],
                   "Neutral common default must remain a denied role policy")
    own = _own_role_proofs(reader, case, sidecar, authored_inputs, reviewer)
    selected = pin(anchors.get("role_qualification_policy"))
    if not own:
        rounds.require(selected == default_pin, "No own proof permits a late role policy")
        return
    rounds.require(selected != default_pin
                   and authored_inputs.get(selected["path"]) == selected["sha256"]
                   and Path(selected["path"]).is_relative_to(reviewer["namespace"])
                   and Path(selected["path"]) != Path(reviewer["namespace"]),
                   "Own qualified proof needs an independently selected own policy")
    policy = qualification.validate_role_policy(reader.raw(selected), selected["sha256"])
    constraint = case["late_policy_constraints"]["role_qualification_policy"]
    rounds.require(policy["protocol_id"] == case["static_anchors"]["protocol_id"]
                   and policy["replay_implementation_sha256s"]
                   == [constraint["replay_implementation_sha256"]],
                   "Late policy protocol/runtime differs")
    expected_members = []
    for proof in sidecar["proofs"]:
        if proof["kind"] != local.adapter.prior.ROLE_STRUCTURED:
            continue
        eid = proof["evidence_id"]
        rounds.require(eid in own, "Late policy cannot authorize an unassociated role proof")
        trusted = closed(anchors["evidence"].get(eid), EXTERNAL_PROOF_FIELDS - {"evidence_id"},
                         "independent own role anchors")
        rounds.require(all(proof.get(k) == v for k, v in trusted.items()),
                       "Own proof differs from independent evidence anchors")
        registration = qualification._load(reader.raw(trusted["qualification"]),
                                            trusted["qualification"]["sha256"], "registration")
        rounds.require(registration["binding"]["explanation"]["author_id"] == reviewer["id"],
                       "Qualification belongs to another author")
        expected_members.append({"registration_id": registration["registration_id"],
                                 "sha256": trusted["qualification"]["sha256"]})
    rounds.require(sorted(policy["registrations"], key=lambda r: r["registration_id"])
                   == sorted(expected_members, key=lambda r: r["registration_id"]),
                   "Late policy membership differs from exact own proofs")


def _source_mapping(row, proof, witness, case, protocol_id, reader, anchors):
    """Reuse the typed witness guard with independently selected own pins/coverage."""
    rounds.require(reader is not None and type(anchors) is dict,
                   "Source mapping needs independent own anchors")
    trusted = closed(anchors["evidence"].get(proof["evidence_id"]),
                     EXTERNAL_PROOF_FIELDS - {"evidence_id"}, "independent own role anchors")
    rounds.require(all(proof.get(k) == v for k, v in trusted.items()),
                   "Source proof differs from independent anchors")
    qualification = local.adapter.prior.role_composition.qualification
    registration = qualification._load(reader.raw(trusted["qualification"]),
                                        trusted["qualification"]["sha256"], "registration")
    rounds.require(len(registration["coverage"]) == 1,
                   "Source proof requires one exact predicate-definition coverage cell")
    coverage = closed(registration["coverage"][0], EXTERNAL_COVERAGE_FIELDS,
                      "own definition coverage")
    rounds.require(all(coverage.get(k) == v for k, v in row["permitted_use"].items()
                       if k not in {"complete_source_report", "original_generating_version"})
                   and coverage["scope"] == "exact" and coverage["disposition"] == "QUALIFIED_EXACT",
                   "Own coverage exceeds frozen definition scope")
    selected_association = {
        **row, "registration_id": row["source_registration_id"],
        "proof": {"evidence_id": proof["evidence_id"], **deepcopy(trusted)},
        "qualification_policy": anchors["role_qualification_policy"], "coverage": coverage,
    }
    return _external_mapping(selected_association, proof, witness, case, protocol_id)


def _external_definitions(manifest, case):
    """Check separately frozen source associations, without granting role qualification."""
    registrations = case.get("external_definition_authorities", [])
    rounds.require(type(registrations) is list, "External definition rows must be explicit")
    if not registrations:
        return {}
    files = {r["path"]: r for r in manifest["files"]}
    originals = {c["case_id"]: c for c in manifest["cases"]}
    original = originals.get(case["case_id"])
    rounds.require(original is not None and original["occurrence_id"] == case["occurrence_id"]
                   and original["packet_path"] == case["packet"]["path"],
                   "External definition original case differs")
    original_ids = {eid for member in files.values() for eid in member.get("evidence_ids", [])}
    supplemental = _supplemental_contexts(manifest, case)
    supplemental_ids = {r["registration_id"] for r in supplemental.values()}
    allowed = set(original["evidence_ids"])
    output, identities, proof_ids = {}, set(), set()
    for row in registrations:
        closed(row, EXTERNAL_FIELDS, "external definition association")
        rounds.require(row["profile"] == EXTERNAL_PROFILE, "Unknown external definition profile")
        identity = rounds.text(row["registration_id"], "external definition ID")
        rounds.require(identity.startswith("external-definition:")
                       and identity != "external-definition:"
                       and identity not in identities | original_ids | supplemental_ids,
                       "Duplicate or original external definition ID")
        rounds.require(row["case_id"] == case["case_id"]
                       and row["occurrence_id"] == case["occurrence_id"]
                       and row["packet"] == case["packet"], "External definition case differs")
        proof = closed(row["proof"], EXTERNAL_PROOF_FIELDS, "external definition proof")
        eid = rounds.text(proof["evidence_id"], "external proof ID")
        rounds.require(proof["kind"] == local.adapter.prior.ROLE_STRUCTURED
                       and eid not in proof_ids | original_ids | supplemental_ids
                       and eid != identity, "External association requires a distinct ordinary role proof")
        for name in ("input", "bridge", "binding", "role_policy", "use", "qualification"):
            item = pin(proof[name])
            rounds.require(case["primary_inputs"].get(item["path"]) == item["sha256"]
                           and files.get(item["path"], {}).get("sha256") == item["sha256"],
                           "External proof dependency is not frozen primary")
        raw = proof["input"]
        member = files[raw["path"]]
        legacy = closed(row["legacy_membership"], {"member", "case_ids"}, "legacy source membership")
        owners = sorted(c["case_id"] for c in manifest["cases"]
                        if set(c["evidence_ids"]) & set(member.get("evidence_ids", [])))
        rounds.require(legacy["member"] == member and legacy["case_ids"] == owners
                       and bool(member.get("evidence_ids"))
                       and not allowed.intersection(member["evidence_ids"])
                       and member["role"] in {"authority", "context_source"}
                       and member["visibility"] == "coordinator_only"
                       and raw["path"] not in {c["packet_path"] for c in manifest["cases"]}
                       and raw["path"] not in output and raw["path"] not in supplemental,
                       "External definition must preserve distinct legacy source provenance")
        policy = pin(row["qualification_policy"])
        rounds.require(policy == case["static_anchors"]["role_qualification_policy"]
                       and case["primary_inputs"].get(policy["path"]) == policy["sha256"],
                       "External qualification policy differs from frozen anchor")
        source = closed(row["source"], EXTERNAL_SOURCE_FIELDS, "external definition source")
        version = closed(source["version"], {"kind", "value"}, "external definition version")
        rounds.require(source["sha256"] == raw["sha256"]
                       and source["format"] == "rdfxml_role_definition_context"
                       and version["kind"] == "embedded"
                       and source["version_role"] == "inspected_retained_release"
                       and source["original_generating_version"] == "NOT_ESTABLISHED",
                       "External source version/role differs")
        for value in (source["identity"], source["reference"], version["value"], row["source_entity"]):
            rounds.text(value, "external source identity")
        coverage = closed(row["coverage"], EXTERNAL_COVERAGE_FIELDS, "external definition coverage")
        rounds.require(coverage["purpose"] == coverage["dimension"] == "definition"
                       and coverage["axis"] == coverage["original_field"] == "relation"
                       and coverage["semantic_role"] == "predicate"
                       and coverage["scope"] == "exact"
                       and coverage["disposition"] == "QUALIFIED_EXACT",
                       "External association permits exact predicate definition only")
        for key in ("coverage_id", "original_id", "assertion_scope"):
            rounds.text(coverage[key], "external coverage " + key)
        local._hash(coverage["review_receipt_sha256"])
        output[raw["path"]] = deepcopy(row)
        identities.add(identity)
        proof_ids.add(eid)
    rounds.require(not identities & proof_ids, "External control and proof identities overlap")
    return output


def _external_mapping(row, proof, witness, case, protocol_id):
    """Consume the adapter's actual qualified witness, never a sidecar-only assertion."""
    rounds.require(type(witness) is dict
                   and witness.get("profile") == local.adapter.prior.role_composition.PROFILE
                   and witness.get("status") == "COMPOSED_ROLE_REPLAY_AND_QUALIFICATION_ONLY",
                   "External definition lacks an actual typed composed witness")
    expected = row["proof"]
    rounds.require(all(proof.get(k) == v for k, v in expected.items())
                   and "manifest_evidence_id" not in proof,
                   "External role proof differs from frozen association")
    binding, replay, use, qualification = (
        witness.get(k) for k in ("binding", "candidate_replay", "evidence_use", "qualification")
    )
    rounds.require(all(type(v) is dict for v in (binding, replay, use, qualification)),
                   "Incomplete typed external role witness")
    packet = binding.get("packet_binding", {})
    role = binding.get("role_definition", {})
    coverage = row["coverage"]
    rounds.require(binding.get("source") == row["source"]
                   and binding.get("original_field") == coverage["original_field"]
                   and binding.get("entity") == coverage["original_id"]
                   and packet.get("occurrence_id") == case["occurrence_id"]
                   and any(item.get("locator") == case["packet"]["path"]
                           and item.get("sha256") == case["packet"]["sha256"]
                           and item.get("role") == "packet"
                           for item in packet.get("source_instances", []))
                   and role.get("source_entity") == row["source_entity"]
                   and role.get("bridge", {}).get("sha256") == expected["bridge"]["sha256"],
                   "External witness source/packet/role differs")
    rounds.require(replay.get("evidence_id") == expected["evidence_id"]
                   and replay.get("binding_sha256") == expected["binding"]["sha256"]
                   and use.get("evidence_id") == expected["evidence_id"]
                   and use.get("definition_source_sha256") == expected["input"]["sha256"]
                   and use.get("bridge_source_sha256") == expected["bridge"]["sha256"]
                   and use.get("role_binding_sha256") == expected["binding"]["sha256"]
                   and use.get("role_replay_sha256") == digest(replay)
                   and use.get("original_field") == coverage["original_field"]
                   and use.get("original_id") == coverage["original_id"]
                   and use.get("source_entity") == row["source_entity"]
                   and use.get("axes") == ["relation"] and use.get("scope") == "exact",
                   "External evidence use differs from actual replay")
    rounds.require(qualification.get("status") == "ROLE_QUALIFICATION_CONTRACT_CHECKED_NOT_NATIVE_ADMISSION"
                   and qualification.get("profile") == local.adapter.prior.role_composition.qualification.PROFILE
                   and qualification.get("registration_sha256") == expected["qualification"]["sha256"]
                   and qualification.get("policy_sha256") == row["qualification_policy"]["sha256"]
                   and qualification.get("protocol_id") == protocol_id
                   and protocol_id == case["static_anchors"]["protocol_id"]
                   and qualification.get("binding_sha256") == digest(binding)
                   and qualification.get("occurrence_id") == case["occurrence_id"]
                   and qualification.get("original_fields") == packet.get("original_fields")
                   and qualification.get("original_field") == coverage["original_field"]
                   and qualification.get("entity") == coverage["original_id"]
                   and qualification.get("source_entity") == row["source_entity"]
                   and qualification.get("source_sha256") == expected["input"]["sha256"]
                   and qualification.get("bridge_source_sha256") == expected["bridge"]["sha256"]
                   and qualification.get("eligible_coverage") == [coverage]
                   and qualification.get("context_coverage") == [],
                   "External definition lacks exact recognized qualified coverage")
    rounds.require(qualification.get("complete_source_report") is False
                   and qualification.get("original_generating_version") == "NOT_ESTABLISHED",
                   "External qualification cannot broaden source provenance")
    rounds.require(witness.get("runtime_sha256") == case["static_anchors"]["role_composition_runtime_sha256"]
                   and witness.get("runtime") == case["static_anchors"]["role_composition_runtime"],
                   "External role implementation differs from frozen runtime")
    for checked in (witness, qualification):
        rounds.require(checked.get("scientific_approval") is False
                       and checked.get("native_profile_admitted") is False
                       and type(checked.get("verified_quotes")) is int
                       and checked["verified_quotes"] == 0
                       and type(checked.get("calibration_credit")) is int
                       and checked["calibration_credit"] == 0
                       and type(checked.get("production_credit")) is int
                       and checked["production_credit"] == 0,
                       "External definition cannot imply admission or scientific credit")
    return {
        "external_authority_id": row["registration_id"], "input": deepcopy(expected["input"]),
        "representation": "qualified_predicate_definition", "proof_verified": True,
        "source": deepcopy(row["source"]), "source_entity": row["source_entity"],
        "legacy_membership": deepcopy(row["legacy_membership"]),
        "qualification_policy": deepcopy(row["qualification_policy"]),
        "qualification_registration": deepcopy(expected["qualification"]),
        "coverage": deepcopy(coverage),
    }


def _supplemental_contexts(manifest, case):
    """Check only independently frozen nonproof rows; never issue identities."""
    registrations = case["supplemental_contexts"]
    rounds.require(type(registrations) is list, "Supplemental context rows must be explicit")
    original_cases = [c for c in manifest["cases"] if c["case_id"] == case["case_id"]]
    rounds.require(len(original_cases) == 1
                   and original_cases[0]["occurrence_id"] == case["occurrence_id"],
                   "Supplemental context original case differs")
    files = {r["path"]: r for r in manifest["files"]}
    rounds.require(len(files) == len(manifest["files"]), "Duplicate frozen supplemental path")
    original_ids = {eid for r in manifest["files"] for eid in r.get("evidence_ids", [])}
    classes = {c["input"]["path"]: c for c in case["context_classifications"]}
    rounds.require(len(classes) == len(case["context_classifications"]),
                   "Duplicate frozen context classification")
    output, identities = {}, set()
    for registration in registrations:
        closed(registration, SUPPLEMENTAL_FIELDS, "supplemental context registration")
        rounds.require(registration["profile"] == SUPPLEMENTAL_PROFILE,
                       "Unknown supplemental context version")
        identity = rounds.text(registration["registration_id"], "supplemental context ID")
        rounds.require(identity.startswith("supplemental-context:")
                       and identity != "supplemental-context:"
                       and identity not in identities and identity not in original_ids,
                       "Duplicate or original supplemental context identity")
        rounds.require(registration["case_id"] == case["case_id"]
                       and registration["occurrence_id"] == case["occurrence_id"],
                       "Supplemental context case differs")
        rounds.require(registration["scope"] == "context"
                       and registration["eligibility"] == "none"
                       and registration["proof_verified"] is False,
                       "Supplemental context cannot grant proof capability")
        raw, source_review = pin(registration["input"]), pin(registration["source_review"])
        rounds.require(raw["path"] != source_review["path"] and raw["path"] not in output,
                       "Repeated or self-reviewed supplemental source")
        primary = case["primary_inputs"]
        rounds.require(primary.get(raw["path"]) == raw["sha256"]
                       and primary.get(source_review["path"]) == source_review["sha256"],
                       "Supplemental source/review is outside frozen primary inputs")
        member, review_member = files.get(raw["path"], {}), files.get(source_review["path"], {})
        rounds.require(member.get("sha256") == raw["sha256"]
                       and member.get("evidence_ids") == []
                       and member.get("role") == "context_source"
                       and member.get("visibility") == "coordinator_only",
                       "Supplemental source is not an ID-free frozen context member")
        rounds.require(review_member.get("sha256") == source_review["sha256"]
                       and review_member.get("role") == "source_review"
                       and review_member.get("evidence_ids") == []
                       and review_member.get("visibility") == "coordinator_only",
                       "Supplemental source-review member differs")
        version = registration["source_version"]
        if version is not None:
            rounds.text(version, "supplemental source version")
        # Absence is retained as null, never replaced by a guessed release.
        rounds.require(version == member.get("version"),
                       "Supplemental retained source version differs")
        expected = classes.get(raw["path"])
        rounds.require(expected is not None and expected["input"] == raw
                       and expected["source_review"] == source_review
                       and expected["source_kind"] == registration["source_kind"]
                       and registration["source_kind"] in local.adapter.SOURCE_KINDS,
                       "Supplemental source lacks exact frozen classification")
        output[raw["path"]] = deepcopy(registration)
        identities.add(identity)
    return output


def closed(value, fields, label):
    rounds.require(type(value) is dict and set(value) == fields, "Invalid closed " + label)
    return value


def digest(value):
    return local._digest(local._canonical(value))


def relative(value):
    rounds.text(value, "relative path")
    path = Path(value)
    rounds.require(not path.is_absolute() and ".." not in path.parts
                   and str(path) == value and value != ".", "Noncanonical relative path")
    return value


def pin(value):
    closed(value, {"path", "sha256"}, "raw pin")
    relative(value["path"])
    local._hash(value["sha256"])
    return value


def input_map(value):
    rounds.require(type(value) is dict, "Input map must be an object")
    for path, sha in value.items():
        relative(path)
        local._hash(sha)
    return value


def profile_fields(review_profile, *, external=False, source_association=False, paper_context=False):
    local.adapter.base_profile(review_profile)
    union = review_profile in local.adapter.UNION_PROFILES
    rounds.require(not paper_context or source_association, "Paper context requires the source schema")
    rounds.require(not (external or source_association or paper_context) or union,
                   "External definitions require the explicit union profile")
    rounds.require(not (external and source_association), "Select exactly one external schema")
    return (
        (PAPER_SOURCE_UNION_SCHEMA if paper_context else SOURCE_UNION_SCHEMA if source_association else
         EXTERNAL_UNION_SCHEMA if external else (UNION_SCHEMA if union else SCHEMA)),
        (PAPER_SOURCE_UNION_CASE_SCHEMA if paper_context else SOURCE_UNION_CASE_SCHEMA if source_association else
         EXTERNAL_UNION_CASE_SCHEMA if external else (UNION_CASE_SCHEMA if union else CASE_SCHEMA)),
        STATIC_FIELDS | (local.adapter.prior.UNION_ANCHORS if union else set()),
        POLICY_FIELDS | ({"role_union_qualification_policy"} if union else set()),
    )


def runtime_manifest(*, review_profile=local.adapter.PROFILE):
    return {
        "helper_sha256": local._digest(local.adapter.prior.composition._implementation_bytes(
            Path(__file__))),
        "local_actions": local.runtime_manifest(review_profile=review_profile),
    }


class Reader:
    """Bounded regular-file reads; all consumed pins are rechecked after replay."""

    def __init__(self, root):
        self.root = Path(root)
        rounds.require(self.root.is_absolute() and ".." not in self.root.parts,
                       "Exact absolute input root required")
        self.pins = {}

    def raw(self, value):
        pin(value)
        raw = rounds.input_bytes(self.root, value["path"])
        rounds.require(rounds.digest(raw) == value["sha256"], "Raw input pin differs")
        prior = self.pins.setdefault(value["path"], value["sha256"])
        rounds.require(prior == value["sha256"], "Input path rebound during validation")
        return raw

    def json(self, value):
        def invalid_constant(_value):
            raise ValueError("Nonfinite JSON constant")
        return json.loads(self.raw(value), object_pairs_hook=rounds.unique_object,
                          parse_constant=invalid_constant)

    def recheck(self):
        for path, sha in list(self.pins.items()):
            self.raw({"path": path, "sha256": sha})


def _selector(reader, selector_pin, manifest_pin, *, review_profile=local.adapter.PROFILE):
    schema, _, static_fields, policy_fields = profile_fields(review_profile)
    selector = closed(reader.json(selector_pin), SELECTOR_FIELDS, "execution selector")
    external = selector["schema"] == EXTERNAL_UNION_SCHEMA
    paper_context = selector["schema"] == PAPER_SOURCE_UNION_SCHEMA
    source_association = selector["schema"] in {SOURCE_UNION_SCHEMA, PAPER_SOURCE_UNION_SCHEMA}
    schema, _, static_fields, policy_fields = profile_fields(
        review_profile, external=external, source_association=source_association, paper_context=paper_context)
    manifest = reader.json(manifest_pin)
    rounds.verify(reader.root, manifest_pin["path"])
    rounds.require(manifest.get("package_purpose") == "scientific_calibration_candidate",
                   "A scientific-purpose frozen package is required")
    rounds.require(selector["schema"] == schema
                   and selector["review_profile"] == review_profile,
                   "Unknown fixed scientific profile")
    files = {}
    for item in manifest["files"]:
        rounds.require(item["path"] not in files, "Duplicate frozen path")
        files[item["path"]] = item
    for item in (selector_pin, {"path": HELPER, "sha256": runtime_manifest(review_profile=review_profile)["helper_sha256"]}):
        rounds.require(item["path"] in files and files[item["path"]]["sha256"] == item["sha256"],
                       "Selector/consumer is not in the frozen runtime")
    local._hash(selector["runtime_sha256"])
    rounds.require(digest(selector["runtime"]) == selector["runtime_sha256"]
                   and selector["runtime"] == runtime_manifest(review_profile=review_profile), "Execution runtime differs")
    reviewers = closed(selector["reviewers"], {"reviewer-a", "reviewer-b"}, "reviewer namespaces")
    for value in reviewers.values():
        closed(value, {"workdir", "namespace"}, "reviewer declaration")
        relative(value["namespace"])
        workdir = Path(rounds.text(value["workdir"], "reviewer workdir"))
        rounds.require(workdir.is_absolute() and str(workdir) == value["workdir"]
                       and ".." not in workdir.parts, "Exact reviewer root required")
        rounds.require(Path(value["namespace"]).parts[0] == ".temp"
                       and len(Path(value["namespace"]).parts) > 1,
                       "Private reviewer namespace required")
    for key in ("namespace", "workdir"):
        left, right = (Path(value[key]) for value in reviewers.values())
        rounds.require(not left.is_relative_to(right) and not right.is_relative_to(left),
                       "Reviewer namespaces/roots overlap")
    original = {c["case_id"]: c for c in manifest["cases"]}
    cases = selector["cases"]
    rounds.require(type(cases) is list and len(cases) == len(original) == 10,
                   "Exactly ten original execution cases required")
    seen = set()
    for case in cases:
        extra = ({"external_definition_sources", "late_policy_constraints"} if source_association
                 else {"external_definition_authorities"} if external else set())
        if paper_context:
            extra |= {"external_paper_contexts"}
        closed(case, CASE_FIELDS | extra,
               "execution case")
        cid = case["case_id"]
        rounds.require(type(cid) is str and cid in original and cid not in seen,
                       "Execution cases differ from original cohort")
        seen.add(cid)
        pin(case["packet"])
        rounds.require(case["packet"]["path"] == original[cid]["packet_path"]
                       and case["occurrence_id"] == original[cid]["occurrence_id"],
                       "Execution packet/case identity differs")
        primary = input_map(case["primary_inputs"])
        rounds.require(primary, "Empty frozen primary inputs")
        _paper_contexts(reader, manifest, case)
        external_sources = (_source_associations(manifest, case) if source_association
                            else _external_definitions(manifest, case))
        for path, sha in primary.items():
            rounds.require(path in files and files[path]["sha256"] == sha,
                           "Primary input is not frozen")
            source_ids = set(files[path].get("evidence_ids", []))
            rounds.require(not source_ids or source_ids & set(original[cid]["evidence_ids"])
                           or path in external_sources,
                           "Primary evidence belongs to another original case")
            rounds.require(path == case["packet"]["path"]
                           or path not in {c["packet_path"] for c in original.values()},
                           "Primary input contains another case packet")
            reader.raw({"path": path, "sha256": sha})
        static = closed(case["static_anchors"], static_fields, "static anchors")
        rounds.text(static["protocol_id"], "validation protocol ID")
        for item in [case["packet"], *(static[key] for key in policy_fields)]:
            pin(item)
            rounds.require(primary.get(item["path"]) == item["sha256"],
                           "Packet/policy is outside frozen primary inputs")
        if source_association:
            qualification = local.adapter.prior.role_composition.qualification
            default = static["role_qualification_policy"]
            policy = qualification.validate_role_policy(reader.raw(default), default["sha256"])
            rounds.require(policy["protocol_id"] == static["protocol_id"]
                           and policy["review_receipt_sha256s"] == [],
                           "Neutral common default must remain a denied role policy")
        classes = case["context_classifications"]
        rounds.require(type(classes) is list, "Context classifications must be a list")
        paths = set()
        for item in classes:
            closed(item, {"input", "source_kind", "source_review"}, "context classification")
            pin(item["input"])
            pin(item["source_review"])
            path = item["input"]["path"]
            rounds.require(path not in paths and primary.get(path) == item["input"]["sha256"]
                           and primary.get(item["source_review"]["path"])
                           == item["source_review"]["sha256"]
                           and item["source_kind"] in local.adapter.SOURCE_KINDS,
                           "Context classification lacks unique frozen nonpaper source")
            paths.add(path)
        _supplemental_contexts(manifest, case)
        exclusions = closed(case["paper_exclusions"], {"sha256s", "identifiers", "references"},
                            "paper exclusions")
        for key, values in exclusions.items():
            rounds.require(type(values) is list and all(type(v) is str and v for v in values)
                           and len(values) == len(set(values)), "Invalid paper exclusion list")
            if key == "sha256s":
                for sha in values:
                    local._hash(sha)
    all_ids = [r["registration_id"] for c in cases for r in c["supplemental_contexts"]]
    rounds.require(len(all_ids) == len(set(all_ids)), "Supplemental IDs repeat across cases")
    external_ids = [r["registration_id"] for c in cases
                    for r in c.get("external_definition_authorities", [])]
    external_proof_ids = [r["proof"]["evidence_id"] for c in cases
                          for r in c.get("external_definition_authorities", [])]
    rounds.require(len(set(external_ids)) == len(external_ids)
                   and len(set(external_proof_ids)) == len(external_proof_ids)
                   and not set(external_ids) & (set(all_ids) | set(external_proof_ids)),
                   "External IDs repeat across cases")
    source_ids = [r["source_registration_id"] for c in cases
                  for r in c.get("external_definition_sources", [])]
    rounds.require(len(source_ids) == len(set(source_ids))
                   and not set(source_ids) & set(all_ids), "External source IDs repeat across cases")
    paper_ids = [r["source_registration_id"] for c in cases for r in c.get("external_paper_contexts", [])]
    rounds.require(len(paper_ids) == len(set(paper_ids))
                   and not set(paper_ids) & (set(source_ids) | set(all_ids) | set(external_ids)),
                   "Paper context IDs repeat or collide across cases")
    return selector, manifest, files


def _mapping(review, sidecar, result, manifest, case, *, reader=None, anchors=None):
    """Resolve all authored links without turning inspection context into proof."""
    supplemental = _supplemental_contexts(manifest, case)
    external = _external_definitions(manifest, case)
    sources = _source_associations(manifest, case)
    papers = _paper_contexts(reader, manifest, case)
    by_input = {}
    for item in manifest["files"]:
        by_input[(item["path"], item["sha256"])] = set(item.get("evidence_ids", []))
    cases = {c["case_id"]: c for c in manifest["cases"]}
    allowed = set(cases[case["case_id"]]["evidence_ids"])
    evidence, contexts = {}, result["inspection_context"]
    for proof in sidecar["proofs"]:
        eid = proof["evidence_id"]
        rounds.require(eid not in evidence and eid not in contexts, "Proof/context IDs overlap")
        evidence[eid] = (proof, "proof")
    for eid, context in contexts.items():
        rounds.require(context["eligibility"] == "none" and context["proof_verified"] is False,
                       "Context gained proof capability")
        evidence[eid] = (context, "inspection_context")
    canonical_ids = [e["evidence_id"] for e in review["evidence"]]
    rounds.require(len(set(canonical_ids)) == len(canonical_ids)
                   and set(evidence) == set(canonical_ids), "Incomplete evidence mapping")
    output = {}
    for eid, (item, kind) in evidence.items():
        raw = item["input"]
        rounds.require(case["primary_inputs"].get(raw["path"]) == raw["sha256"],
                       "Evidence source is outside case primary inputs")
        choices = by_input.get((raw["path"], raw["sha256"]), set()) & allowed
        paper = papers.get(raw["path"])
        if paper is not None:
            rounds.require(not choices and kind == "proof",
                           "Paper context cannot replace original evidence or become nonpaper context")
            output[eid] = _paper_context_mapping(paper, item)
            continue
        source = sources.get(raw["path"])
        if source is not None:
            rounds.require(not choices and "manifest_evidence_id" not in item
                           and eid != source["source_registration_id"],
                           "External source cannot replace original evidence identity")
            if kind == "inspection_context":
                rounds.require(item.get("source_kind") == source["source_kind"]
                               and item.get("scope") == "context"
                               and item["eligibility"] == "none"
                               and item["proof_verified"] is False,
                               "Source-only inspection cannot grant proof scope")
                output[eid] = {
                    "external_source_id": source["source_registration_id"],
                    "input": deepcopy(raw), "representation": kind,
                    "source_kind": source["source_kind"],
                    "source_review": deepcopy(source["source_review"]),
                    "source": deepcopy(source["source"]),
                    "legacy_membership": deepcopy(source["legacy_membership"]),
                    "inspection": deepcopy(item), "scope": "context",
                    "proof_verified": False, "eligibility": "none",
                }
            else:
                output[eid] = _source_mapping(
                    source, item, result.get("authority_candidates", {}).get(eid),
                    case, result.get("protocol_id"), reader, anchors)
            continue
        registered = supplemental.get(raw["path"])
        if registered is not None:
            rounds.require(not choices and kind == "inspection_context"
                           and "manifest_evidence_id" not in item
                           and registered["input"] == raw
                           and registered["registration_id"] not in {
                               p["evidence_id"] for p in sidecar["proofs"]},
                           "Supplemental mapping cannot replace original evidence or proof")
            output[eid] = {
                "supplemental_context_id": registered["registration_id"],
                "input": deepcopy(raw), "representation": kind,
                "source_kind": registered["source_kind"],
                "source_review": deepcopy(registered["source_review"]),
                "source_version": registered["source_version"],
                "scope": "context", "proof_verified": False, "eligibility": "none",
            }
            continue
        association = external.get(raw["path"])
        if association is not None:
            rounds.require(not choices and kind == "proof",
                           "External definition cannot replace original evidence or context")
            output[eid] = _external_mapping(
                association, item, result.get("authority_candidates", {}).get(eid),
                case, result.get("protocol_id"))
            continue
        explicit = item.get("manifest_evidence_id")
        if explicit is not None:
            rounds.require(explicit in choices, "Explicit manifest evidence ID is unbound")
            selected = explicit
        elif eid in choices:
            selected = eid
        else:
            rounds.require(len(choices) == 1, "Ambiguous or absent original source ID")
            selected = next(iter(choices))
        output[eid] = {"manifest_evidence_id": selected, "input": deepcopy(raw),
                       "representation": kind, "proof_verified": kind == "proof"}
        if kind == "inspection_context":
            output[eid]["eligibility"] = "none"
    return output


def _primary_sources(packet, sidecar, primary, *, review_profile=local.adapter.PROFILE,
                     reader=None, case=None, authored_inputs=None, reviewer=None):
    """Raw evidence and interpretation sources cannot arrive through late artifacts."""
    required = list(packet["inputs"].values())
    if case is not None:
        _paper_context_preflight(case, sidecar)
    own = {}
    if case is not None and "external_definition_sources" in case:
        rounds.require(reader is not None and authored_inputs is not None and reviewer is not None,
                       "Source association requires exact own authored closure")
        own = _own_role_proofs(reader, case, sidecar, authored_inputs, reviewer)
    for proof in sidecar["proofs"]:
        required.append(proof["input"])
        if proof["kind"] == local.adapter.prior.UNION_ROLE_STRUCTURED:
            rounds.require(review_profile in local.adapter.UNION_PROFILES,
                           "Union role requires explicit selector profile")
        if proof["kind"] in local.adapter.prior.role_kinds(local.adapter.base_profile(review_profile)):
            required.append(proof["bridge"])
            if proof["evidence_id"] not in own:
                required.append(proof["role_policy"])
        elif proof["kind"] == local.adapter.prior.CATEGORY_STRUCTURED:
            required.append(proof["prefix_context"])
            required.extend(item["input"] for item in proof["prefix_maps"])
            if proof["endpoint"] is not None:
                required.append(proof["endpoint"]["input"])
    for item in required:
        pin(item)
        rounds.require(primary.get(item["path"]) == item["sha256"],
                       "Raw or interpretation source is outside frozen primary inputs")


def validate(root, *, selector_pin, manifest_pin, case_binding_pin, review_profile=local.adapter.PROFILE):
    """Require independently supplied expected pins; never create or approve them.

    The late binding must have been reviewed outside the author. This function
    proves equality and replays source checks; a supplied digest is not evidence
    that its issuer is independent. Existing lifecycle consumers are unchanged.
    """
    reader = Reader(root)
    selector, manifest, _ = _selector(reader, selector_pin, manifest_pin, review_profile=review_profile)
    binding = closed(reader.json(case_binding_pin), BINDING_FIELDS, "late case binding")
    expected_schema = profile_fields(
        review_profile, external=selector["schema"] == EXTERNAL_UNION_SCHEMA,
        source_association=selector["schema"] in {SOURCE_UNION_SCHEMA, PAPER_SOURCE_UNION_SCHEMA},
        paper_context=selector["schema"] == PAPER_SOURCE_UNION_SCHEMA)[1]
    rounds.require(binding["schema"] == expected_schema and binding["selector"] == selector_pin
                   and binding["manifest"] == manifest_pin, "Late binding selects another package")
    selected = [c for c in selector["cases"] if c["case_id"] == binding["case_id"]]
    rounds.require(len(selected) == 1, "Late binding case is not in original cohort")
    case = selected[0]
    rounds.require(binding["packet"] == case["packet"], "Late packet differs")
    reviewer = closed(binding["reviewer"], {"slot", "id", "model", "session_id", "namespace",
                                           "historical_exposure"},
                      "actual reviewer identity")
    for value in reviewer.values():
        rounds.text(value, "reviewer identity field")
    rounds.require(reviewer["slot"] in selector["reviewers"]
                   and reviewer["namespace"] == selector["reviewers"][reviewer["slot"]]["namespace"]
                   and str(reader.root) == selector["reviewers"][reviewer["slot"]]["workdir"]
                   and reviewer["model"] not in {"unknown", "configured_default"},
                   "Reviewer namespace/model differs")
    return _replay_case(reader, selector["runtime"], selector_pin, manifest_pin,
                        case_binding_pin, binding, case, manifest, review_profile=review_profile)


def _replay_case(reader, expected_runtime, selector_pin, manifest_pin,
                 case_binding_pin, binding, case, manifest, *, review_profile=local.adapter.PROFILE):
    """Shared replay after a fixed stage has checked its own closed identity.

    The initial entrypoint above still admits exactly A/B. The separate
    adjudication entrypoint checks its own frozen stage and original context.
    This internal function neither chooses a role nor issues trusted inputs.
    """
    reviewer = binding["reviewer"]
    for key in ("review", "proofs", "anchors", "registration"):
        pin(binding[key])
        path = Path(binding[key]["path"])
        rounds.require(path.is_relative_to(reviewer["namespace"])
                       and path != Path(reviewer["namespace"]), "Case artifact escapes reviewer namespace")
    review, sidecar, anchors, registration = (
        reader.json(binding[key]) for key in ("review", "proofs", "anchors", "registration")
    )
    for key, value in (("review", review), ("anchors", anchors), ("registration", registration)):
        local._hash(binding[key + "_sha256"])
        rounds.require(digest(value) == binding[key + "_sha256"], "Late object digest differs")
    rounds.require(review["reviewer"].get("identity") == reviewer["id"]
                   and review["reviewer"].get("model") == reviewer["model"]
                   and review["reviewer"].get("kind") == "agent", "Canonical reviewer differs")
    rounds.require(anchors.get("packet") == case["packet"] and anchors.get("proofs") == binding["proofs"],
                   "Late packet/proofs anchor differs")
    authored = input_map(binding["authored_inputs"])
    primary = case["primary_inputs"]
    rounds.require(not primary.keys() & authored.keys(), "Authored inputs replace frozen primary input")
    controls = {case_binding_pin["path"], binding["review"]["path"], binding["anchors"]["path"],
                binding["registration"]["path"]}
    rounds.require(not controls & (primary.keys() | authored.keys()),
                   "Review/trust controls cannot be cyclic source inputs")
    closure = primary | authored
    rounds.require(anchors.get("source_inputs") == closure, "Whole source closure differs")
    source_rows = review["source"]["inputs"]
    rounds.require(len(source_rows) == len({row["path"] for row in source_rows})
                   and {row["path"]: row["sha256"] for row in source_rows} == closure,
                   "Canonical source inputs are not the unique complete closure")
    rounds.require(closure.get(binding["proofs"]["path"]) == binding["proofs"]["sha256"],
                   "Authored proof sidecar is not in the closure")
    for path, sha in authored.items():
        rounds.require({"path": path, "sha256": sha} == manifest_pin
                       or (Path(path).is_relative_to(reviewer["namespace"])
                           and Path(path) != Path(reviewer["namespace"])),
                       "Authored input escapes reviewer namespace")
        reader.raw({"path": path, "sha256": sha})
    verify_static_anchors(reader, case, anchors, sidecar, authored, reviewer)
    inspection = anchors["inspection"]
    rounds.require(inspection["paper_exclusions"] == case["paper_exclusions"],
                   "Late paper exclusions differ")
    classes = {c["input"]["path"]: c for c in case["context_classifications"]}
    for item in inspection["sources"].values():
        expected = classes.get(item["input"]["path"])
        rounds.require(expected is not None and item["input"] == expected["input"]
                       and item["source_kind"] == expected["source_kind"],
                       "Late context classification differs")
    catalog = reader.json(inspection["catalog"])
    for item in catalog["entries"]:
        expected = classes.get(item["input"]["path"])
        rounds.require(expected is not None
                       and item["inspection"]["source_review"] == expected["source_review"],
                       "Late context provenance differs")
    _primary_sources(reader.json(case["packet"]), sidecar, primary, review_profile=review_profile,
                     reader=reader, case=case, authored_inputs=authored, reviewer=reviewer)
    rounds.require(registration["actions"] == ["validate"]
                   and registration["storage_authorization"] is None
                   and registration["git_head"] is not None,
                   "Foundation permits validation only")
    runtime_sha = digest(expected_runtime["local_actions"])
    local._authorize("validate", reader.root, review, anchors, registration,
                     binding["registration_sha256"], binding["anchors_sha256"], runtime_sha, review_profile=review_profile)
    result = local.adapter.validate_occurrence_review(
        reader.root, review, case["packet"]["path"], binding["proofs"]["path"],
        anchors=anchors, expected_anchors_sha256=binding["anchors_sha256"], review_profile=review_profile)
    local._result_limits(result, review_profile=review_profile)
    mapping = _mapping(review, sidecar, result, manifest, case, reader=reader, anchors=anchors)
    rounds.verify(reader.root, manifest_pin["path"])
    reader.recheck()
    rounds.require(expected_runtime == runtime_manifest(review_profile=review_profile), "Runtime changed during validation")
    local._authorize("validate", reader.root, review, anchors, registration,
                     binding["registration_sha256"], binding["anchors_sha256"], runtime_sha, review_profile=review_profile)
    return {"status": "TRUSTED_BINDING_REPLAYED_NOT_ADMITTED",
            "binding_contract": (PAPER_CONTEXT_PROFILE if "external_paper_contexts" in case else
                                 SOURCE_PROFILE if "external_definition_sources" in case else
                                 EXTERNAL_PROFILE if "external_definition_authorities" in case
                                 else SUPPLEMENTAL_PROFILE), "case_id": case["case_id"],
            "selector": deepcopy(selector_pin), "manifest": deepcopy(manifest_pin),
            "case_binding": deepcopy(case_binding_pin), "validation": result,
            "evidence_mapping": mapping, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0,
            "canonical_persistence": "not_attempted"}
