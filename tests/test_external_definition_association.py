"""Synthetic external-definition association boundaries; no case sources or native APIs."""

from __future__ import annotations

import importlib.util
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ADHOC = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
sys.path.insert(0, str(ADHOC))
SPEC = importlib.util.spec_from_file_location(
    "external_definition_receiver", ADHOC / "scientific_review_context_binding_20261202.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def encode(value):
    return (json.dumps(value, sort_keys=True) + "\n").encode()


@pytest.fixture
def sample(tmp_path, monkeypatch):
    files, values = {}, {}
    def put(path, value, *, ids=(), role="source_review"):
        raw = encode(value)
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        sha = module.rounds.digest(raw)
        files[path] = {
            "path": path, "sha256": sha, "role": role,
            "visibility": "coordinator_only", "evidence_ids": list(ids),
        }
        values[path] = value
        return {"path": path, "sha256": sha}

    runtime = {"helper_sha256": "a" * 64, "local_actions": {"synthetic": True}}
    monkeypatch.setattr(module, "runtime_manifest", lambda **kw: deepcopy(runtime))
    monkeypatch.setattr(module.rounds, "verify", lambda *a: None)
    profile = module.local.adapter.UNION_PROFILE
    _, _, static_fields, policy_fields = module.profile_fields(profile)
    static = {key: {} for key in static_fields}
    for name in policy_fields:
        static[name] = put("controls/" + name + ".json", {"synthetic": name})
    for name in static_fields - policy_fields:
        if name.endswith("_sha256"):
            static[name] = module.digest({})
    static["protocol_id"] = "synthetic-definition-protocol"
    raw = put("source/definition.owl", {"definition": "synthetic"}, ids=["legacy-source"],
              role="context_source")
    proof = {"kind": module.local.adapter.prior.ROLE_STRUCTURED, "evidence_id": "definition-proof",
             "input": raw}
    for name in ("bridge", "binding", "role_policy", "use", "qualification"):
        proof[name] = put("controls/" + name + ".json", {"synthetic": name})
    originals, cases = [], []
    for i in range(10):
        packet = put("packets/" + str(i) + ".json", {"occurrence_id": "occurrence-" + str(i)})
        original = {"case_id": "case-" + str(i), "occurrence_id": "occurrence-" + str(i),
                    "packet_path": packet["path"], "evidence_ids": ["legacy-source"] if i == 1 else []}
        primary = {packet["path"]: packet["sha256"]}
        primary.update({static[k]["path"]: static[k]["sha256"] for k in policy_fields})
        cases.append({
            "case_id": original["case_id"], "occurrence_id": original["occurrence_id"],
            "packet": packet, "static_anchors": deepcopy(static), "primary_inputs": primary,
            "context_classifications": [], "supplemental_contexts": [],
            "paper_exclusions": {"sha256s": [], "identifiers": [], "references": []},
            "external_definition_authorities": [],
        })
        originals.append(original)
    case = cases[0]
    for name in ("input", "bridge", "binding", "role_policy", "use", "qualification"):
        case["primary_inputs"][proof[name]["path"]] = proof[name]["sha256"]
    source = {
        "format": "rdfxml_role_definition_context", "identity": "https://example.org/ontology",
        "reference": "https://example.org/ontology/release", "sha256": raw["sha256"],
        "version": {"kind": "embedded", "value": "https://example.org/ontology/release"},
        "version_role": "inspected_retained_release", "original_generating_version": "NOT_ESTABLISHED",
    }
    coverage = {
        "coverage_id": "definition-cell", "purpose": "definition", "axis": "relation",
        "dimension": "definition", "semantic_role": "predicate", "original_field": "relation",
        "original_id": "REL:1", "assertion_scope": "Synthetic definition only.",
        "scope": "exact", "disposition": "QUALIFIED_EXACT", "review_receipt_sha256": "c" * 64,
    }
    row = {
        "profile": module.EXTERNAL_PROFILE, "registration_id": "external-definition:synthetic",
        "case_id": case["case_id"], "occurrence_id": case["occurrence_id"], "packet": deepcopy(case["packet"]),
        "proof": deepcopy(proof), "qualification_policy": static["role_qualification_policy"],
        "source": source, "source_entity": "https://example.org/REL_1",
        "legacy_membership": {"member": deepcopy(files[raw["path"]]), "case_ids": ["case-1"]},
        "coverage": coverage,
    }
    case["external_definition_authorities"] = [row]
    binding = {
        "source": deepcopy(source), "original_field": "relation", "entity": "REL:1",
        "packet_binding": {
            "occurrence_id": case["occurrence_id"],
            "original_fields": {"relation": "REL:1", "predicate": "synthetic:relation"},
            "source_instances": [{"locator": case["packet"]["path"], "sha256": case["packet"]["sha256"],
                                  "role": "packet"}],
        },
        "role_definition": {"source_entity": row["source_entity"],
                            "bridge": {"sha256": proof["bridge"]["sha256"]}},
    }
    replay = {"evidence_id": proof["evidence_id"], "binding_sha256": proof["binding"]["sha256"]}
    use = {
        "evidence_id": proof["evidence_id"], "definition_source_sha256": raw["sha256"],
        "bridge_source_sha256": proof["bridge"]["sha256"],
        "role_binding_sha256": proof["binding"]["sha256"],
        "role_replay_sha256": module.digest(replay), "original_field": "relation",
        "original_id": "REL:1", "source_entity": row["source_entity"], "axes": ["relation"],
        "scope": "exact",
    }
    limits = {"scientific_approval": False, "native_profile_admitted": False,
              "calibration_credit": 0, "production_credit": 0, "verified_quotes": 0}
    qualification = {
        "profile": module.local.adapter.prior.role_composition.qualification.PROFILE,
        "status": "ROLE_QUALIFICATION_CONTRACT_CHECKED_NOT_NATIVE_ADMISSION",
        "registration_sha256": proof["qualification"]["sha256"],
        "policy_sha256": row["qualification_policy"]["sha256"], "protocol_id": static["protocol_id"],
        "binding_sha256": module.digest(binding), "occurrence_id": case["occurrence_id"],
        "original_fields": deepcopy(binding["packet_binding"]["original_fields"]),
        "original_field": "relation", "entity": "REL:1", "source_entity": row["source_entity"],
        "complete_source_report": False, "original_generating_version": "NOT_ESTABLISHED",
        "source_sha256": raw["sha256"], "bridge_source_sha256": proof["bridge"]["sha256"],
        "eligible_coverage": [deepcopy(coverage)], "context_coverage": [], **limits,
    }
    witness = {
        "profile": module.local.adapter.prior.role_composition.PROFILE,
        "status": "COMPOSED_ROLE_REPLAY_AND_QUALIFICATION_ONLY",
        "binding": binding, "candidate_replay": replay, "evidence_use": use,
        "qualification": qualification, "runtime": static["role_composition_runtime"],
        "runtime_sha256": static["role_composition_runtime_sha256"], **limits,
    }
    result = {"inspection_context": {}, "authority_candidates": {proof["evidence_id"]: witness},
              "protocol_id": static["protocol_id"]}
    review = {"evidence": [{"evidence_id": proof["evidence_id"]}]}
    sidecar = {"proofs": [deepcopy(proof)]}
    files[module.HELPER] = {
        "path": module.HELPER, "sha256": runtime["helper_sha256"], "role": "proof_adapter",
        "visibility": "coordinator_only", "evidence_ids": [],
    }
    selector = {
        "schema": module.EXTERNAL_UNION_SCHEMA, "review_profile": profile,
        "runtime": runtime, "runtime_sha256": module.digest(runtime), "cases": cases,
        "reviewers": {
            "reviewer-a": {"workdir": str(tmp_path), "namespace": ".temp/reviewer-a"},
            "reviewer-b": {"workdir": str(tmp_path.parent / "other-root"), "namespace": ".temp/reviewer-b"},
        },
    }
    selector_pin = put("controls/selector.json", selector)
    manifest = {"package_purpose": "scientific_calibration_candidate",
                "cases": originals, "files": list(files.values())}
    manifest_pin = put("controls/manifest.json", manifest)
    return locals()


def mapped(s):
    return module._mapping(s["review"], s["sidecar"], s["result"], s["manifest"], s["case"])


def selected(s):
    # Re-encode mutations so the actual Reader checks fresh consistent raw pins.
    raw = encode(s["selector"])
    p = s["tmp_path"] / s["selector_pin"]["path"]
    p.write_bytes(raw)
    pin = {"path": s["selector_pin"]["path"], "sha256": module.rounds.digest(raw)}
    for member in s["manifest"]["files"]:
        if member["path"] == pin["path"]:
            member["sha256"] = pin["sha256"]
    manifest_raw = encode(s["manifest"])
    (s["tmp_path"] / s["manifest_pin"]["path"]).write_bytes(manifest_raw)
    manifest_pin = {"path": s["manifest_pin"]["path"], "sha256": module.rounds.digest(manifest_raw)}
    return module._selector(module.Reader(s["tmp_path"]), pin, manifest_pin,
                            review_profile=s["profile"])


def test_registered_source_passes_selector_and_maps_actual_typed_definition(sample):
    before = deepcopy(sample["manifest"])
    selected(sample)
    actual = mapped(sample)["definition-proof"]
    assert actual["external_authority_id"] == "external-definition:synthetic"
    assert actual["representation"] == "qualified_predicate_definition"
    assert "manifest_evidence_id" not in actual
    assert actual["legacy_membership"]["case_ids"] == ["case-1"]
    assert actual["coverage"]["assertion_scope"] == "Synthetic definition only."
    assert sample["manifest"]["cases"] == before["cases"]
    assert sample["files"][sample["raw"]["path"]]["evidence_ids"] == ["legacy-source"]


def test_legacy_schema_retains_original_cross_case_refusal(sample):
    sample["selector"]["schema"] = module.UNION_SCHEMA
    for case in sample["selector"]["cases"]:
        case.pop("external_definition_authorities")
    with pytest.raises(ValueError, match="another original case"):
        selected(sample)


def test_new_field_under_legacy_schema_is_closed_out(sample):
    sample["selector"]["schema"] = module.UNION_SCHEMA
    with pytest.raises(ValueError, match="closed execution case"):
        selected(sample)


def test_external_schema_is_not_enabled_for_nonunion_profile(sample):
    with pytest.raises(ValueError, match="explicit union"):
        module.profile_fields(module.local.adapter.PROFILE, external=True)


def test_no_id_alias_alone_still_fails_mapping(sample):
    sample["case"]["external_definition_authorities"] = []
    sample["files"][sample["raw"]["path"]]["evidence_ids"] = []
    with pytest.raises(ValueError, match="Ambiguous or absent"):
        mapped(sample)


@pytest.mark.parametrize("mutation", [
    lambda s: s["row"].update(case_id="case-1"),
    lambda s: s["row"].update(occurrence_id="occurrence-1"),
    lambda s: s["row"]["packet"].update(sha256="f" * 64),
    lambda s: s["row"].update(profile="unknown"),
    lambda s: s["row"].update(extra="unexpected"),
    lambda s: s["row"].update(registration_id="legacy-source"),
    lambda s: s["case"]["external_definition_authorities"].append(deepcopy(s["row"])),
    lambda s: s["row"]["legacy_membership"].update(case_ids=["case-0"]),
    lambda s: s["row"]["legacy_membership"]["member"].update(evidence_ids=[]),
    lambda s: s["row"]["legacy_membership"]["member"].update(role="evidence"),
    lambda s: s["row"]["legacy_membership"]["member"].update(visibility="reviewer"),
    lambda s: s["row"]["proof"].update(kind="jats"),
    lambda s: s["row"]["proof"].update(kind="authority_role_union_context"),
    lambda s: s["row"]["proof"].update(evidence_id="legacy-source"),
    lambda s: s["row"]["proof"]["input"].update(sha256="f" * 64),
    lambda s: s["row"]["proof"]["bridge"].update(path="late/bridge"),
    lambda s: s["row"]["qualification_policy"].update(sha256="f" * 64),
    lambda s: s["row"]["source"].update(original_generating_version="claimed"),
    lambda s: s["row"]["source"]["version"].update(kind="guessed"),
    lambda s: s["row"]["coverage"].update(purpose="activity"),
    lambda s: s["row"]["coverage"].update(axis="claim"),
    lambda s: s["row"]["coverage"].update(dimension="process"),
    lambda s: s["row"]["coverage"].update(scope="context"),
    lambda s: s["row"]["coverage"].update(disposition="UNQUALIFIED"),
    lambda s: s["row"]["coverage"].pop("assertion_scope"),
])
def test_frozen_registration_refuses_mismatches(sample, mutation):
    mutation(sample)
    with pytest.raises(ValueError):
        module._external_definitions(sample["manifest"], sample["case"])


@pytest.mark.parametrize("mutation", [
    lambda s: s["result"]["authority_candidates"].clear(),
    lambda s: s["witness"].update(profile="unknown"),
    lambda s: s["witness"].update(status="ROLE_QUALIFICATION_BINDING_PREPARED_UNREGISTERED"),
    lambda s: s["witness"].update(binding=None),
    lambda s: s["witness"].update(runtime_sha256="f" * 64),
    lambda s: s["witness"].update(runtime={"changed": True}),
    lambda s: s["binding"]["source"].update(sha256="f" * 64),
    lambda s: s["binding"].update(entity="REL:2"),
    lambda s: s["binding"]["packet_binding"].update(occurrence_id="occurrence-1"),
    lambda s: s["binding"]["packet_binding"].update(source_instances=[]),
    lambda s: s["binding"]["role_definition"].update(source_entity="wrong"),
    lambda s: s["replay"].update(binding_sha256="f" * 64),
    lambda s: s["use"].update(axes=["claim"]),
    lambda s: s["use"].update(role_replay_sha256="f" * 64),
    lambda s: s["use"].update(definition_source_sha256="f" * 64),
    lambda s: s["sidecar"]["proofs"][0].update(manifest_evidence_id="legacy-source"),
    lambda s: s["sidecar"]["proofs"][0]["qualification"].update(sha256="f" * 64),
    lambda s: s["qualification"].update(profile="unknown"),
    lambda s: s["qualification"].update(status="UNQUALIFIED"),
    lambda s: s["qualification"].update(registration_sha256="f" * 64),
    lambda s: s["qualification"].update(policy_sha256="f" * 64),
    lambda s: s["qualification"].update(protocol_id="wrong"),
    lambda s: s["qualification"].update(binding_sha256="f" * 64),
    lambda s: s["qualification"].update(original_fields={"relation": "REL:2"}),
    lambda s: s["qualification"].update(source_entity="wrong"),
    lambda s: s["qualification"].update(entity="REL:2"),
    lambda s: s["qualification"].update(original_field="predicate"),
    lambda s: s["qualification"].update(complete_source_report=True),
    lambda s: s["qualification"].update(original_generating_version="claimed"),
    lambda s: s["witness"].update(verified_quotes=1),
    lambda s: s["qualification"].update(eligible_coverage=[]),
    lambda s: s["qualification"]["eligible_coverage"][0].update(assertion_scope="broadened"),
    lambda s: s["qualification"]["eligible_coverage"].append(deepcopy(s["coverage"])),
    lambda s: s["qualification"].update(context_coverage=[deepcopy(s["coverage"])]),
    lambda s: s["qualification"].update(scientific_approval=True),
    lambda s: s["witness"].update(native_profile_admitted=True),
    lambda s: s["witness"].update(calibration_credit=True),
    lambda s: s["witness"].update(production_credit=1),
])
def test_external_mapping_requires_actual_typed_qualified_witness(sample, mutation):
    mutation(sample)
    with pytest.raises(ValueError):
        mapped(sample)


def test_external_registration_cannot_shadow_original_case_id(sample):
    sample["manifest"]["cases"][0]["evidence_ids"] = ["legacy-source"]
    with pytest.raises(ValueError, match="legacy source provenance"):
        module._external_definitions(sample["manifest"], sample["case"])


def test_legacy_original_mapping_is_unchanged(sample):
    sample["case"].pop("external_definition_authorities")
    sample["manifest"]["cases"][0]["evidence_ids"] = ["legacy-source"]
    sample["result"]["authority_candidates"].clear()
    assert mapped(sample) == {
        "definition-proof": {
            "manifest_evidence_id": "legacy-source", "input": sample["raw"],
            "representation": "proof", "proof_verified": True,
        }
    }


def test_external_authority_cannot_map_inspection_context(sample):
    sample["sidecar"]["proofs"] = []
    sample["result"]["inspection_context"] = {
        "definition-proof": {"input": sample["raw"], "eligibility": "none", "proof_verified": False}
    }
    with pytest.raises(ValueError, match="cannot replace original evidence or context"):
        mapped(sample)


def add_context(sample, *, supplemental=False):
    path = "source/context.json"
    review_path = "source/context-review.json"
    source = {"path": path, "sha256": "7" * 64}
    source_review = {"path": review_path, "sha256": "8" * 64}
    sample["case"]["primary_inputs"].update({path: source["sha256"], review_path: source_review["sha256"]})
    sample["manifest"]["files"].extend([
        {**source, "role": "context_source", "visibility": "coordinator_only",
         "evidence_ids": [] if supplemental else ["original-context"]},
        {**source_review, "role": "source_review", "visibility": "coordinator_only", "evidence_ids": []},
    ])
    classification = {"input": source, "source_kind": "genome_annotation", "source_review": source_review}
    sample["case"]["context_classifications"].append(classification)
    sample["review"]["evidence"].append({"evidence_id": "context"})
    sample["result"]["inspection_context"]["context"] = {
        "input": source, "eligibility": "none", "proof_verified": False,
    }
    if supplemental:
        sample["case"]["supplemental_contexts"].append({
            "profile": module.SUPPLEMENTAL_PROFILE, "registration_id": "supplemental-context:test",
            "case_id": sample["case"]["case_id"], "occurrence_id": sample["case"]["occurrence_id"],
            **classification, "source_version": None, "scope": "context",
            "eligibility": "none", "proof_verified": False,
        })
    else:
        sample["manifest"]["cases"][0]["evidence_ids"].append("original-context")
    return source


def test_three_original_literals_one_external_definition_and_context_remain_distinct(sample):
    paper_kind = sorted(module.local.adapter.prior.literal.PAPER_KINDS)[0]
    for i in range(3):
        eid = "paper-" + str(i)
        raw = {"path": "papers/" + str(i) + ".xml", "sha256": str(i + 1) * 64}
        sample["manifest"]["files"].append(
            {**raw, "role": "evidence", "visibility": "coordinator_only", "evidence_ids": [eid]}
        )
        sample["manifest"]["cases"][0]["evidence_ids"].append(eid)
        sample["case"]["primary_inputs"][raw["path"]] = raw["sha256"]
        sample["review"]["evidence"].append({"evidence_id": eid})
        sample["sidecar"]["proofs"].append({"evidence_id": eid, "kind": paper_kind, "input": raw})
    add_context(sample)
    actual = mapped(sample)
    assert len(actual) == 5
    assert all(actual["paper-" + str(i)]["manifest_evidence_id"] == "paper-" + str(i) for i in range(3))
    assert actual["definition-proof"]["representation"] == "qualified_predicate_definition"
    assert actual["context"]["eligibility"] == "none"
    assert actual["context"]["proof_verified"] is False
    sample["manifest"]["cases"][0]["evidence_ids"].remove("paper-0")
    with pytest.raises(ValueError, match="Ambiguous or absent"):
        mapped(sample)


def test_supplemental_nonproof_contract_remains_unchanged(sample):
    source = add_context(sample, supplemental=True)
    context = mapped(sample)["context"]
    assert context == {
        "supplemental_context_id": "supplemental-context:test", "input": source,
        "representation": "inspection_context", "source_kind": "genome_annotation",
        "source_review": {"path": "source/context-review.json", "sha256": "8" * 64},
        "source_version": None, "scope": "context", "proof_verified": False, "eligibility": "none",
    }


def test_registered_legacy_source_cannot_be_recast_as_supplemental_context(sample):
    row = sample["row"]
    source_review = sample["proof"]["use"]
    classification = {"input": deepcopy(sample["raw"]), "source_kind": "genome_annotation",
                      "source_review": source_review}
    sample["case"]["context_classifications"].append(classification)
    sample["case"]["supplemental_contexts"].append({
        "profile": module.SUPPLEMENTAL_PROFILE, "registration_id": "supplemental-context:test",
        "case_id": row["case_id"], "occurrence_id": row["occurrence_id"],
        **classification, "source_version": None, "scope": "context",
        "eligibility": "none", "proof_verified": False,
    })
    with pytest.raises(ValueError, match="ID-free"):
        mapped(sample)


def test_external_id_is_unique_across_cases(sample):
    original_case = sample["case"]
    other = sample["cases"][2]
    packet = deepcopy(other["packet"])
    other.update(deepcopy(original_case))
    other.update(case_id="case-2", occurrence_id="occurrence-2", packet=packet)
    other["primary_inputs"].pop(original_case["packet"]["path"])
    other["primary_inputs"][packet["path"]] = packet["sha256"]
    row = other["external_definition_authorities"][0]
    row.update(case_id="case-2", occurrence_id="occurrence-2", packet=packet)
    with pytest.raises(ValueError, match="repeat across cases"):
        selected(sample)


def test_unknown_schema_refuses_even_with_valid_external_row(sample):
    sample["selector"]["schema"] = "unknown-external-schema"
    with pytest.raises(ValueError, match="Unknown fixed"):
        selected(sample)


def test_legacy_profile_fields_are_exact():
    assert module.profile_fields(module.local.adapter.UNION_PROFILE)[:2] == (
        module.UNION_SCHEMA, module.UNION_CASE_SCHEMA,
    )
    assert module.profile_fields(module.local.adapter.PROFILE)[:2] == (
        module.SCHEMA, module.CASE_SCHEMA,
    )


