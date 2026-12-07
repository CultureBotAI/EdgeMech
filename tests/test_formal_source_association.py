"""Neutral common source associations with real synthetic role replay/qualification.

Issues #220/#228/#267. No campaign sources, selected quotations, live registrations
or native campaign calls. Only the selector's package/runtime test boundary is
stubbed; role preparation, composition and shared qualification execute unchanged.
"""
from __future__ import annotations

from copy import deepcopy

import pytest
import test_authority_role_witness_composition as roles
import test_external_definition_association as prior

module = prior.module
sample = prior.sample
role_case = roles.role_case


@pytest.fixture
def neutral(sample, role_case):
    s = sample
    role_case["original"]["packet_path"] = s["case"]["packet"]["path"]
    role_case["binding"]["packet_binding"] = roles.role_factory.derive_source_binding(
        **role_case["original"])
    roles.role_factory.repin(role_case)
    args = roles.preparation(role_case, axes=["relation"])
    prepared = roles.module.prepare_role_witness(**args)
    registration, policy = roles.qualification_records(prepared)
    policy["protocol_id"] = s["static"]["protocol_id"]
    default = deepcopy(policy)
    default["registrations"] = [{"registration_id": "denied-historical-member", "sha256": "d" * 64}]
    default["review_receipt_sha256s"] = []

    def put_raw(path, raw, *, ids=(), role="source_review"):
        target = s["tmp_path"] / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        sha = module.rounds.digest(raw)
        s["files"][path] = {"path": path, "sha256": sha, "role": role,
                           "visibility": "coordinator_only", "evidence_ids": list(ids)}
        return {"path": path, "sha256": sha}

    def put(path, value, **kw):
        return put_raw(path, roles.encode(value), **kw)

    default_pin = put("controls/role_qualification_policy.json", default)
    raw = put_raw(s["raw"]["path"], args["definition_source_raw"],
                  ids=["legacy-source"], role="context_source")
    bridge = put_raw("source/bridge.json", args["bridge_raw"])
    source_review = put("source/review.json", {"scope": "synthetic external source provenance"})
    packet = put_raw(s["case"]["packet"]["path"], args["packet_raw"])
    s["case"]["packet"] = packet
    s["case"]["occurrence_id"] = prepared["binding"]["packet_binding"]["occurrence_id"]
    s["originals"][0]["occurrence_id"] = s["case"]["occurrence_id"]
    for c in s["cases"]:
        c.pop("external_definition_authorities")
        c["external_definition_sources"] = []
        c["static_anchors"]["role_qualification_policy"] = deepcopy(default_pin)
        c["static_anchors"]["role_composition_runtime"] = deepcopy(args["expected_runtime"])
        c["static_anchors"]["role_composition_runtime_sha256"] = args["expected_runtime_sha256"]
        c["primary_inputs"][default_pin["path"]] = default_pin["sha256"]
        c["late_policy_constraints"] = {"role_qualification_policy": {
            "source_registration_ids": [], "replay_implementation_sha256": args["expected_runtime_sha256"]}}
    for name in ("input", "bridge", "binding", "role_policy", "use", "qualification"):
        s["case"]["primary_inputs"].pop(s["proof"][name]["path"], None)
    s["case"]["primary_inputs"][packet["path"]] = packet["sha256"]
    for pin in (raw, bridge, source_review):
        s["case"]["primary_inputs"][pin["path"]] = pin["sha256"]
    for path, value in args["input_bytes"].items():
        pin = put_raw(path, value)
        s["case"]["primary_inputs"][path] = pin["sha256"]
    classification = {"input": raw, "source_kind": "ontology",
                      "source_review": source_review}
    # Use the receiver's actual declared kind, without widening its allowed set.
    classification["source_kind"] = "ontology" if "ontology" in module.local.adapter.SOURCE_KINDS else "other"
    if classification["source_kind"] not in module.local.adapter.SOURCE_KINDS:
        classification["source_kind"] = sorted(module.local.adapter.SOURCE_KINDS)[0]
    row = {
        "profile": module.SOURCE_PROFILE, "source_registration_id": "external-definition-source:neutral",
        "case_id": s["case"]["case_id"], "occurrence_id": s["case"]["occurrence_id"],
        "packet": deepcopy(packet), "input": raw, "bridge": bridge,
        "source": deepcopy(prepared["binding"]["source"]),
        "source_entity": prepared["binding"]["role_definition"]["source_entity"],
        "legacy_membership": {"member": deepcopy(s["files"][raw["path"]]), "case_ids": ["case-1"]},
        "permitted_use": deepcopy(module.DEFINITION_USE),
        "source_kind": classification["source_kind"], "source_review": source_review,
        "role_policy_constraints": {k: deepcopy(v) for k, v in role_case["policy"].items()
                                    if k != "binding_sha256"},
        "source_navigation_only": True, "qualification_granted": False,
    }
    s["case"]["external_definition_sources"] = [row]
    s["case"]["context_classifications"] = [classification]
    s["case"]["late_policy_constraints"]["role_qualification_policy"]["source_registration_ids"] = [
        row["source_registration_id"]]
    s["selector"]["schema"] = module.SOURCE_UNION_SCHEMA
    s["manifest"]["files"] = list(s["files"].values())
    s.update(row=row, raw=raw, bridge=bridge, args=args, prepared=prepared,
             role_case=role_case, put=put, put_raw=put_raw,
             registration=registration, qualification_policy=policy)
    return s


def own(s, identity="author-a", namespace=".temp/reviewer-a"):
    case = deepcopy(s["role_case"])
    case["binding"]["evidence_id"] = identity + "-definition"
    case["binding"]["binding_id"] = identity + "-binding"
    case["explanation"]["author_id"] = identity
    case["explanation"]["text"] = identity + " independently describes the synthetic definition limitation."
    case["binding"]["explanation"] = {
        "author_id": identity, "authorship": case["explanation"]["authorship"],
        "text_sha256": roles.sha(case["explanation"]["text"].encode())}
    roles.role_factory.repin(case)
    args = roles.preparation(case, axes=["relation"])
    prepared = roles.module.prepare_role_witness(**args)
    registration, policy = roles.qualification_records(prepared)
    registration["registration_id"] = identity + "-qualified"
    policy["policy_id"] = identity + "-policy"
    policy["protocol_id"] = s["case"]["static_anchors"]["protocol_id"]
    values = roles.qualification_arguments(args, registration, policy)
    names = {"binding": "role_binding_raw", "use": "evidence_use_raw",
             "role_policy": "role_policy_raw", "qualification": "qualification_registration_raw"}
    pins = {name: s["put_raw"](namespace + "/" + name + ".json", values[key])
            for name, key in names.items()}
    policy_pin = s["put_raw"](namespace + "/policy.json", values["policy_raw"])
    proof = {"evidence_id": case["binding"]["evidence_id"],
             "kind": module.local.adapter.prior.ROLE_STRUCTURED, "input": s["raw"],
             "bridge": s["bridge"], **pins, "explanation": case["explanation"]}
    authored = {p["path"]: p["sha256"] for p in [*pins.values(), policy_pin]}
    anchors = {**deepcopy(s["case"]["static_anchors"]), "role_qualification_policy": policy_pin,
               "evidence": {proof["evidence_id"]: {k: deepcopy(proof[k]) for k in
                            module.EXTERNAL_PROOF_FIELDS - {"evidence_id"}}}}
    sidecar = {"proofs": [proof]}
    use = roles.module.role.document(values["evidence_use_raw"], values["evidence_use_sha256"])
    evidence = {"evidence_id": proof["evidence_id"], "kind": "authority",
                "summary": case["explanation"]["text"], "locator": use["locator"],
                "reference": use["reference"], "support": use["support"],
                "snapshot_sha256": s["raw"]["sha256"]}
    return {"proof": proof, "sidecar": sidecar, "anchors": anchors, "authored": authored,
            "reviewer": {"id": identity, "namespace": namespace}, "values": values,
            "evidence": evidence, "reader": module.Reader(s["tmp_path"])}


def verify(s, o):
    module.verify_static_anchors(o["reader"], s["case"], o["anchors"],
                                 o["sidecar"], o["authored"], o["reviewer"])
    module._primary_sources(roles.module.role.document(s["args"]["packet_raw"], s["args"]["packet_sha256"]),
                            o["sidecar"], s["case"]["primary_inputs"], review_profile=s["profile"],
                            reader=o["reader"], case=s["case"], authored_inputs=o["authored"],
                            reviewer=o["reviewer"])


def replay_map(s, o):
    verify(s, o)
    use, witness = module.local.adapter.prior._role_replay(
        s["tmp_path"], o["proof"], o["anchors"]["evidence"][o["proof"]["evidence_id"]],
        o["evidence"], s["case"]["packet"]["path"], s["args"]["packet_raw"],
        s["args"]["input_bytes"], s["case"]["primary_inputs"] | o["authored"],
        o["anchors"], o["reader"].raw(o["anchors"]["role_qualification_policy"]))
    result = {"authority_candidates": {o["proof"]["evidence_id"]: witness},
              "inspection_context": {}, "protocol_id": s["case"]["static_anchors"]["protocol_id"]}
    return module._mapping({"evidence": [o["evidence"]]}, o["sidecar"], result,
                           s["manifest"], s["case"], reader=o["reader"], anchors=o["anchors"])


def test_common_selector_supports_two_actual_independent_own_replays(neutral):
    s = neutral
    prior.selected(s)
    frozen = deepcopy(s["selector"]), deepcopy(s["manifest"])
    for identity, namespace in (("author-a", ".temp/reviewer-a"), ("author-b", ".temp/reviewer-b")):
        o = own(s, identity, namespace)
        mapped = replay_map(s, o)[o["proof"]["evidence_id"]]
        assert mapped["external_authority_id"] == s["row"]["source_registration_id"]
        assert mapped["representation"] == "qualified_predicate_definition"
        assert mapped["coverage"]["assertion_scope"]
        assert mapped["legacy_membership"] == s["row"]["legacy_membership"]
    assert (s["selector"], s["manifest"]) == frozen
    assert len(module.BINDING_FIELDS) == 14


@pytest.mark.parametrize("mutation", [
    lambda s: s["row"].update(profile=None),
    lambda s: s["row"].update(source_registration_id=None),
    lambda s: s["row"].update(qualification_granted=True),
    lambda s: s["row"].update(source_navigation_only=False),
    lambda s: s["row"].update(extra=True),
    lambda s: s["row"]["input"].update(sha256="f" * 64),
    lambda s: s["row"]["bridge"].update(sha256="f" * 64),
    lambda s: s["row"]["packet"].update(sha256="f" * 64),
    lambda s: s["row"].update(occurrence_id="another-occurrence"),
    lambda s: s["row"]["legacy_membership"].update(case_ids=["case-0"]),
    lambda s: s["row"]["legacy_membership"]["member"].update(evidence_ids=[]),
    lambda s: s["row"]["source"].update(original_generating_version="known"),
    lambda s: s["row"]["source"]["version"].update(kind="guessed"),
    lambda s: s["row"]["permitted_use"].update(purpose="source_report"),
    lambda s: s["row"]["permitted_use"].update(axis="claim"),
    lambda s: s["row"]["permitted_use"].update(complete_source_report=0),
    lambda s: s["row"]["role_policy_constraints"].update(capabilities=["assertion"]),
    lambda s: s["case"]["late_policy_constraints"].update(policy={}),
    lambda s: s["files"][s["row"]["source_review"]["path"]].update(evidence_ids=["legacy-source"]),
    lambda s: s["files"][s["row"]["source_review"]["path"]].update(visibility="reviewer"),
    lambda s: s["row"].update(bridge=deepcopy(s["row"]["input"])),
])
def test_neutral_source_and_schema_reject_changed_frozen_facts(neutral, mutation):
    mutation(neutral)
    with pytest.raises((ValueError, KeyError)):
        prior.selected(neutral)


def test_source_only_actual_context_never_becomes_qualified(neutral):
    s = neutral
    prior.selected(s)
    context = {"input": s["raw"], "source_kind": s["row"]["source_kind"],
               "scope": "context", "eligibility": "none", "proof_verified": False,
               "inspected_extent": "Full synthetic definition text and its direct restrictions."}
    result = {"inspection_context": {"own-inspection": context}}
    mapping = module._mapping({"evidence": [{"evidence_id": "own-inspection"}]},
                              {"proofs": []}, result, s["manifest"], s["case"])
    assert mapping["own-inspection"]["inspection"] == context
    assert mapping["own-inspection"]["eligibility"] == "none"
    assert mapping["own-inspection"]["proof_verified"] is False
    assert "coverage" not in mapping["own-inspection"]
    module.verify_static_anchors(module.Reader(s["tmp_path"]), s["case"],
        s["case"]["static_anchors"], {"proofs": []}, {}, {"id": "a", "namespace": ".temp/reviewer-a"})


@pytest.mark.parametrize("mutation", [
    lambda s, o: o["authored"].pop(o["proof"]["binding"]["path"]),
    lambda s, o: o["reviewer"].update(namespace=".temp/reviewer-b"),
    lambda s, o: o["reviewer"].update(id="another-author"),
    lambda s, o: o["proof"].update(role_policy=o["proof"]["use"]),
    lambda s, o: o["proof"].update(bridge={"path": ".temp/reviewer-a/bridge", "sha256": "f" * 64}),
    lambda s, o: o["proof"].update(kind=module.local.adapter.prior.UNION_ROLE_STRUCTURED),
    lambda s, o: o["anchors"].update(protocol_id="other"),
    lambda s, o: o["anchors"].update(role_qualification_policy=s["case"]["static_anchors"]["role_qualification_policy"]),
    lambda s, o: o["anchors"]["evidence"][o["proof"]["evidence_id"]].update(binding=o["proof"]["use"]),
    lambda s, o: o["authored"].update(s["case"]["primary_inputs"]),
    lambda s, o: o["sidecar"]["proofs"].append(deepcopy(o["proof"])),
])
def test_own_closure_and_independent_static_selection_refuse(neutral, mutation):
    o = own(neutral)
    mutation(neutral, o)
    with pytest.raises(ValueError):
        verify(neutral, o)


@pytest.mark.parametrize("field", ["source_origin", "independence", "explanation_authorship",
                                   "bridge_origin", "bridge_independence"])
def test_actual_shared_qualifier_still_requires_every_review(neutral, field):
    o = own(neutral)
    raw = roles.module.role.document(o["values"]["qualification_registration_raw"],
                                    o["values"]["qualification_registration_sha256"])
    raw[field].update(status="UNESTABLISHED", review_receipt_sha256=None)
    values = deepcopy(o["values"])
    policy = roles.module.role.document(values["policy_raw"], values["expected_policy_sha256"])
    changed = roles.encode(raw)
    values.update(qualification_registration_raw=changed, qualification_registration_sha256=roles.sha(changed))
    policy["registrations"][0]["sha256"] = roles.sha(changed)
    values.update(policy_raw=roles.encode(policy), expected_policy_sha256=roles.sha(roles.encode(policy)))
    with pytest.raises(roles.module.RoleCompositionError):
        roles.module.compose_role_witness(**values)


@pytest.mark.parametrize("change", ["membership", "runtime", "receipt", "empty"])
def test_actual_shared_qualifier_policy_is_not_a_wildcard(neutral, change):
    o = own(neutral)
    values = deepcopy(o["values"])
    policy = roles.module.role.document(values["policy_raw"], values["expected_policy_sha256"])
    if change == "membership":
        policy["registrations"][0]["sha256"] = "e" * 64
    elif change == "runtime":
        policy["replay_implementation_sha256s"] = ["e" * 64]
    elif change == "receipt":
        policy["review_receipt_sha256s"] = ["e" * 64]
    else:
        policy["registrations"] = []
        policy["review_receipt_sha256s"] = []
    raw = roles.encode(policy)
    values.update(policy_raw=raw, expected_policy_sha256=roles.sha(raw))
    with pytest.raises(roles.module.RoleCompositionError):
        roles.module.compose_role_witness(**values)


@pytest.mark.parametrize("part", ["version", "source_entity", "assertion_scope", "source_report",
                                  "approval", "context_coverage"])
def test_actual_typed_witness_cannot_expand_frozen_source_or_coverage(neutral, part):
    s, o = neutral, own(neutral)
    verify(s, o)
    witness = roles.module.compose_role_witness(**o["values"])
    if part == "version":
        witness["binding"]["source"]["version"]["value"] = "different"
    elif part == "source_entity":
        witness["binding"]["role_definition"]["source_entity"] = "https://example.invalid/other"
    elif part == "assertion_scope":
        witness["qualification"]["eligible_coverage"][0]["assertion_scope"] = "different"
    elif part == "source_report":
        witness["qualification"]["eligible_coverage"][0]["purpose"] = "source_report"
    elif part == "approval":
        witness["scientific_approval"] = True
    else:
        witness["qualification"]["context_coverage"] = [{}]
    result = {"authority_candidates": {o["proof"]["evidence_id"]: witness},
              "inspection_context": {}, "protocol_id": s["case"]["static_anchors"]["protocol_id"]}
    with pytest.raises(ValueError):
        module._mapping({"evidence": [o["evidence"]]}, o["sidecar"], result,
                        s["manifest"], s["case"], reader=o["reader"], anchors=o["anchors"])


def test_source_branch_does_not_change_existing_schema_or_default_primary_rule(neutral):
    s, o = neutral, own(neutral)
    packet = roles.module.role.document(s["args"]["packet_raw"], s["args"]["packet_sha256"])
    with pytest.raises(ValueError, match="outside frozen primary"):
        module._primary_sources(packet, o["sidecar"], s["case"]["primary_inputs"],
                                review_profile=s["profile"])
    assert module.profile_fields(s["profile"])[0] == module.UNION_SCHEMA
    assert module.profile_fields(s["profile"], external=True)[0] == module.EXTERNAL_UNION_SCHEMA
    assert module.profile_fields(s["profile"], source_association=True)[0] == module.SOURCE_UNION_SCHEMA
    with pytest.raises(ValueError, match="explicit union"):
        module.profile_fields(module.local.adapter.PROFILE, source_association=True)


@pytest.fixture
def pending_author(neutral, monkeypatch):
    import importlib.util
    import subprocess
    import sys
    from pathlib import Path

    source = prior.ADHOC / "author_science_context_review_20261202.py"
    spec = importlib.util.spec_from_file_location("neutral_pending_author", source)
    author = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(author)
    monkeypatch.setitem(sys.modules, "scientific_review_context_binding_20261202", module)
    # Only mechanical Git observation is synthetic. Source/own-policy guards execute.
    monkeypatch.setattr(author.subprocess, "run",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 0))
    monkeypatch.setattr(author.subprocess, "check_output", lambda *a, **kw: "synthetic-head\n")
    s, o = neutral, own(neutral)
    for name, path in ((author.AUTHOR_HELPER, source),
                       (author.prior.AUTHOR_HELPER, Path(author.prior.__file__))):
        s["put_raw"](name, path.read_bytes(), role="proof_adapter")
    namespace = o["reviewer"]["namespace"]
    identity = {"id": o["reviewer"]["id"], "model": "synthetic-model",
                "session_id": "synthetic-session", "historical_exposure": "synthetic-exposed"}
    assessments = []
    for axis, categories in author.CATEGORIES.items():
        category = next(c for c in categories if c != "UNASSESSED")
        dims = {"axis": axis, "category": category, "scope": "Synthetic assertion."}
        dims.update({key: "synthetic" for key in author.DETAILS[axis] - dims.keys()})
        if axis == "claim":
            dims["assertion_scope"] = "Synthetic assertion."
        assessments.append({"assessment_id": axis, "target_ids": [s["case"]["occurrence_id"]],
                            "dimensions": [{"name": k, "value": v, "evidence_ids": []}
                                           for k, v in dims.items()],
                            "outcome": categories[category], "evidence_ids": []})
    authored = {"review_profile": s["profile"], "assessment_representation": "canonical",
                "case_id": s["case"]["case_id"], "reviewer_slot": "reviewer-a",
                "reviewer_identity": identity, "review": {
                    "reviewer": {"identity": identity["id"], "model": identity["model"], "kind": "agent"},
                    "findings": []},
                "authored_inputs": deepcopy(o["authored"]), "assessments": assessments,
                "assertion_scope": "Synthetic assertion.", "proofs": [],
                "structured_proofs": [{"proof": o["proof"], "canonical_evidence": o["evidence"]}],
                "inspection_entries": [], "accessed_at": "2000-01-01",
                "ownership_note": "Synthetic definition only."}
    spec_pin = s["put"](namespace + "/spec.json", authored)
    s["manifest"]["files"] = list(s["files"].values())
    return s, o, author, authored, spec_pin, namespace + "/draft"


def author_run(data):
    s, o, author, authored, spec_pin, output = data
    return author._assemble_v4(
        module.Reader(s["tmp_path"]), selector_pin=s["selector_pin"],
        manifest_pin=s["manifest_pin"], spec_pin=spec_pin, output=output,
        selector=s["selector"], manifest=s["manifest"], files=s["files"], authored=authored,
        declaration=s["selector"]["reviewers"]["reviewer-a"], review_profile=s["profile"])


def test_pending_author_keeps_all_six_judgments_and_own_closure(pending_author):
    s, o, author, authored, spec_pin, output = pending_author
    before = deepcopy(authored["assessments"])
    result = author_run(pending_author)
    review = module.Reader(s["tmp_path"]).json(result["review"])
    assert review["assessments"] == before
    assert result["whole_native_validation_calls"] == 0
    assert result["scientific_approval"] is False
    assert all(result["authored_inputs"][path] == sha for path, sha in o["authored"].items())
    assert result["source_inputs"] == s["case"]["primary_inputs"] | result["authored_inputs"]


def test_author_rejects_late_policy_drift_before_any_generated_output(pending_author):
    s, o, author, authored, spec_pin, output = pending_author
    value = o["reader"].json(o["proof"]["role_policy"])
    value["capabilities"] = ["identifier_bridge"]
    pin = s["put"](o["proof"]["role_policy"]["path"], value)
    o["proof"]["role_policy"] = pin
    authored["authored_inputs"][pin["path"]] = pin["sha256"]
    with pytest.raises(ValueError, match="frozen source constraints"):
        author_run(pending_author)
    assert not (s["tmp_path"] / output).exists()


@pytest.mark.parametrize("defect", ["extra", "missing", "duplicate", "cycle", "peer"])
def test_complete_receiver_closure_refuses_before_native_replay(neutral, monkeypatch, defect):
    s, o = neutral, own(neutral)
    ns = o["reviewer"]["namespace"]
    proof_pin = s["put"](ns + "/proofs.json", o["sidecar"])
    authored = {**o["authored"], proof_pin["path"]: proof_pin["sha256"]}
    primary = s["case"]["primary_inputs"]
    closure = primary | authored
    review = {"reviewer": {"identity": o["reviewer"]["id"], "model": "fixture", "kind": "agent"},
              "source": {"inputs": [{"path": p, "sha256": h} for p, h in closure.items()]}}
    anchors = {**o["anchors"], "packet": s["case"]["packet"], "proofs": proof_pin,
               "source_inputs": deepcopy(closure)}
    if defect == "extra":
        authored[ns + "/extra.json"] = "e" * 64
    elif defect == "missing":
        authored.pop(o["proof"]["binding"]["path"])
    elif defect == "duplicate":
        review["source"]["inputs"].append(deepcopy(review["source"]["inputs"][0]))
    elif defect == "cycle":
        authored[ns + "/anchors.json"] = "e" * 64
    else:
        peer = s["put"](".temp/reviewer-b/late.json", {"peer": True})
        authored[peer["path"]] = peer["sha256"]
        anchors["source_inputs"][peer["path"]] = peer["sha256"]
        review["source"]["inputs"].append(peer)
    registration = {"synthetic": True}
    values = {"review": review, "anchors": anchors, "registration": registration}
    binding = {"reviewer": {**o["reviewer"], "model": "fixture"},
               "proofs": proof_pin, "authored_inputs": authored}
    for key, value in values.items():
        binding[key] = s["put"](ns + "/" + key + ".json", value)
        binding[key + "_sha256"] = module.digest(value)
    def unexpected(*a, **kw):
        pytest.fail("Closure refusal must precede native authorization/replay")
    monkeypatch.setattr(module.local, "_authorize", unexpected)
    with pytest.raises(ValueError):
        module._replay_case(module.Reader(s["tmp_path"]), s["runtime"], s["selector_pin"],
                            s["manifest_pin"], {"path": ns + "/case-binding.json", "sha256": "b" * 64},
                            binding, s["case"], s["manifest"], review_profile=s["profile"])


def test_no_proof_cannot_select_own_policy(neutral):
    s, o = neutral, own(neutral)
    with pytest.raises(ValueError, match="No own proof"):
        module.verify_static_anchors(o["reader"], s["case"], o["anchors"], {"proofs": []},
                                     o["authored"], o["reviewer"])




def emitted_source_context(s, *, catalog_kind=None):
    """Compose the real context emitter with the real external-source mapper."""
    adapter = module.local.adapter
    row = s["row"]
    eid = "synthetic-source-inspection"
    scope = "Synthetic retained assertion for metadata composition."
    evidence = {
        "evidence_id": eid, "kind": adapter.SOURCE_KINDS[row["source_kind"]],
        "reference": row["source"]["reference"], "support": "context_only",
        "snapshot_sha256": row["input"]["sha256"],
    }
    review = {
        "evidence": [evidence], "findings": [], "finished_at": "2000-01-01T00:00:00Z",
        "assessments": [{
            "evidence_ids": [eid],
            "dimensions": [
                {"name": "axis", "value": "relation", "evidence_ids": [eid]},
                {"name": "scope", "value": scope, "evidence_ids": [eid]},
            ],
        }],
    }
    details = {
        "origin": "Synthetic source fixture", "identifiers": [],
        "representation_sha256s": [row["input"]["sha256"]],
        "source_review": deepcopy(row["source_review"]),
        "inspected_extent": "Whole synthetic source",
        "observations": ["Synthetic context inspected"],
        "inferences": ["No proof capability inferred"],
        "limitations": ["Synthetic metadata regression only"],
        "exposure": "Exposed fixture", "inspected_at": None,
        "inspection_time_basis": "Historical inspection time is unknown in this fixture",
    }
    entry = {
        "evidence_id": eid, "input": deepcopy(row["input"]),
        "source_kind": row["source_kind"] if catalog_kind is None else catalog_kind,
        "canonical_evidence": deepcopy(evidence), "axes": ["relation"],
        "dimensions": {"relation": ["axis", "scope"]}, "finding_ids": [],
        "inspection": details, "eligibility": "none",
    }
    catalog_pin = s["put"](".temp/source-kind-regression/catalog.json", {
        "profile": adapter.CATALOG_PROFILE, "occurrence_id": s["case"]["occurrence_id"],
        "assertion_scope": scope, "entries": [entry],
    })
    sidecar = {
        "profile": adapter.NONPAPER_PROFILE, "occurrence_id": s["case"]["occurrence_id"],
        "proofs": [], "inspection_catalog": catalog_pin,
    }
    trusted = {
        "evidence": {},
        "inspection": {
            "catalog": catalog_pin,
            "sources": {eid: {
                "input": deepcopy(row["input"]), "source_kind": row["source_kind"],
                "inspection_sha256": module.digest(details),
            }},
            "paper_exclusions": {"sha256s": [], "identifiers": [], "references": []},
        },
    }
    before = deepcopy(review)
    contexts = adapter._inspection_context(
        s["tmp_path"], review, sidecar,
        s["case"]["primary_inputs"] | {catalog_pin["path"]: catalog_pin["sha256"]},
        trusted, s["case"]["occurrence_id"], review_profile=adapter.NONPAPER_PROFILE,
    )
    assert review == before
    return review, sidecar, {"inspection_context": contexts}, eid


def test_source_kind_emitter_output_maps_without_proof_capability(neutral):
    s = neutral
    frozen = deepcopy(s["case"]), deepcopy(s["manifest"])
    review, sidecar, result, eid = emitted_source_context(s)
    mapped = module._mapping(review, sidecar, result, s["manifest"], s["case"])[eid]
    assert mapped["source_kind"] == s["row"]["source_kind"]
    assert mapped["inspection"] == result["inspection_context"][eid]
    assert mapped["inspection"]["source_kind"] == s["row"]["source_kind"]
    assert mapped["scope"] == "context"
    assert mapped["eligibility"] == "none" and mapped["proof_verified"] is False
    assert "coverage" not in mapped
    assert (s["case"], s["manifest"]) == frozen


@pytest.mark.parametrize("source_kind", ["taxon_authority", None])
def test_source_kind_emitter_output_mismatch_or_omission_refuses(neutral, source_kind):
    s = neutral
    review, sidecar, result, eid = emitted_source_context(s)
    if source_kind is None:
        result["inspection_context"][eid].pop("source_kind", None)
    else:
        assert source_kind != s["row"]["source_kind"]
        result["inspection_context"][eid]["source_kind"] = source_kind
    with pytest.raises(ValueError, match="Source-only inspection cannot grant proof scope"):
        module._mapping(review, sidecar, result, s["manifest"], s["case"])


def test_source_kind_emitter_rejects_catalog_caller_mismatch(neutral):
    adapter = module.local.adapter
    assert neutral["row"]["source_kind"] != "taxon_authority"
    with pytest.raises(adapter.ReviewError, match="Context source classification differs"):
        emitted_source_context(neutral, catalog_kind="taxon_authority")
