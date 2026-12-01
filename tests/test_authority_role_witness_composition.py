"""Synthetic role integration controls; issues220/228/267,2026-12-01.
No real source, registered protocol, scientific qualification or campaign SAVE.
"""
import os
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import test_authority_role_definition_candidate as role_factory
import test_authority_witness_composition as fact_factory

from edgemech import authority_role_witness_composition as module

role_case = role_factory.case


def encode(value):
    return module.canonical(value)


def sha(raw):
    return module.digest(raw)


def preparation(case, *, scope="exact", support="supports", axes=None):
    actual = role_factory.run(case)
    use = {"profile": module.USE_PROFILE, "evidence_id": actual["evidence_id"],
           "role_binding_sha256": case["binding_sha256"], "role_replay_sha256": sha(encode(actual)),
           "original_field": actual["original_field"], "original_id": actual["original_id"],
           "source_entity": actual["source_entity"], "definition_source_sha256": sha(case["source_raw"]),
           "bridge_source_sha256": sha(case["bridge_raw"]), "reference": case["binding"]["source"]["reference"],
           "locator": "Synthetic direct selected property and annotated definition",
           "axes": ["relation", "claim"] if axes is None else axes, "scope": scope, "support": support,
           "scope_rationale": "Synthetic review declares its exact original relation scope.",
           "inspected_extent": "Full selected property, direct restrictions, ontology and direct selected axioms.",
           "explanation_sha256": sha(case["explanation"]["text"].encode())}
    runtime = module.runtime_manifest()
    return {**deepcopy(case["original"]), "definition_source_raw": case["source_raw"], "bridge_raw": case["bridge_raw"],
            "role_binding_raw": encode(case["binding"]), "role_binding_sha256": case["binding_sha256"],
            "role_policy_raw": encode(case["policy"]), "role_policy_sha256": case["policy_sha256"],
            "explanation": deepcopy(case["explanation"]), "evidence_use_raw": encode(use), "evidence_use_sha256": sha(encode(use)),
            "expected_runtime": runtime, "expected_runtime_sha256": sha(encode(runtime))}


def change_use(args, key, value):
    use = module.role.document(args["evidence_use_raw"], args["evidence_use_sha256"])
    use[key] = value
    args["evidence_use_raw"] = encode(use)
    args["evidence_use_sha256"] = sha(args["evidence_use_raw"])


def qualification_records(prepared, *, disposition="QUALIFIED_EXACT"):
    registration, policy = fact_factory.qualification_records(prepared, disposition=disposition)
    registration.update(profile=module.qualification.PROFILE, registration_id="synthetic-role-qualified")
    registration["bridge_origin"] = deepcopy(registration["source_origin"])
    registration["bridge_independence"] = deepcopy(registration["independence"])
    policy.update(profile=module.qualification.POLICY_PROFILE, policy_id="synthetic-role-policy")
    return registration, policy


def qualification_arguments(args, registration, policy):
    result = deepcopy(args)
    raw = encode(registration)
    policy = deepcopy(policy)
    policy["registrations"] = [{"registration_id": registration["registration_id"], "sha256": sha(raw)}]
    policy_raw = encode(policy)
    result.update(qualification_registration_raw=raw, qualification_registration_sha256=sha(raw),
                  policy_raw=policy_raw, expected_policy_sha256=sha(policy_raw))
    return result


def test_positive_preparation_derives_distinct_original_and_source_binding(role_case):
    args = preparation(role_case)
    result = module.prepare_role_witness(**args)
    binding, replay = result["binding"], result["candidate_replay"]
    assert binding["entity"] == "RO:0002215"
    assert binding["role_definition"]["source_entity"] == role_factory.ENTITY
    assert binding["entity"] != binding["role_definition"]["source_entity"]
    assert binding["original_field"] == "relation"
    assert binding["packet_binding"]["original_fields"]["predicate"] == "biolink:capable_of"
    assert binding["source"]["format"] == "rdfxml_role_definition_context"
    assert binding["source"]["version"]["value"] == replay["definition_replay"]["version_iri"]
    assert binding["role_definition"]["definition_locator"] == {
        "property_iri": role_factory.ENTITY, "field_iri": module.role.DEFINITION}
    assert replay == role_factory.run(role_case)
    assert replay["native_admission"] is False and replay["qualified_capabilities"] == []
    assert result["verified_quotes"] == result["production_credit"] == result["calibration_credit"] == 0
    assert not result["native_profile_admitted"] and not result["scientific_approval"]


def test_entire_actual_definition_bridge_and_authored_use_are_fingerprinted(role_case):
    result = module.prepare_role_witness(**preparation(role_case))
    replay = result["candidate_replay"]
    assert result["context"]["role_replay"] == replay
    assert result["context"]["evidence_use"] == result["evidence_use"]
    assert result["binding"]["replay"]["definition_sha256"] == sha(encode(replay["definition_replay"]))
    assert result["binding"]["replay"]["context_sha256"] == sha(encode(result["context"]))
    assert result["binding"]["role_definition"]["bridge"]["replay_sha256"] == sha(encode(replay["bridge_replay"]))
    assert result["binding"]["replay"]["facts_sha256"] == sha(encode(result["selected_facts"]))
    assert any(item["inspected"] is False for item in replay["definition_replay"]["external_references"])


@pytest.mark.parametrize("key", ["definition_source_raw", "bridge_raw", "role_binding_raw", "role_policy_raw", "evidence_use_raw"])
def test_actual_source_and_independent_input_pin_drift_refuses(role_case, key):
    args = preparation(role_case)
    args[key] += b" "
    with pytest.raises(module.RoleCompositionError):
        module.prepare_role_witness(**args)


@pytest.mark.parametrize("key,value", [
    ("role_replay_sha256", "0" * 64), ("role_binding_sha256", "0" * 64),
    ("original_field", "predicate"), ("original_id", "biolink:capable_of"),
    ("source_entity", "https://example.invalid/wrong"), ("evidence_id", "unanchored"),
    ("definition_source_sha256", "0" * 64), ("bridge_source_sha256", "0" * 64),
    ("reference", "https://example.invalid/other"), ("explanation_sha256", "0" * 64),
    ("axes", ["subject_node"]), ("axes", ["relation", "relation"]),
    ("scope", "all"), ("support", "proven"), ("unexpected", True),
])
def test_reviewed_use_cannot_replace_actual_replay_identity_or_scope(role_case, key, value):
    args = preparation(role_case)
    change_use(args, key, value)
    with pytest.raises(module.RoleCompositionError):
        module.prepare_role_witness(**args)


def test_context_use_cannot_assert_support(role_case):
    with pytest.raises(module.RoleCompositionError, match="Context role evidence"):
        module.prepare_role_witness(**preparation(role_case, scope="context", support="supports"))


def test_authored_explanation_changes_are_not_adopted(role_case):
    args = preparation(role_case)
    args["explanation"]["text"] = "A different authored explanation."
    with pytest.raises(module.RoleCompositionError):
        module.prepare_role_witness(**args)


def test_runtime_expected_map_and_digest_are_independently_required(role_case):
    args = preparation(role_case)
    args["expected_runtime"]["components"]["role_definition_replay"] = "0" * 64
    args["expected_runtime_sha256"] = sha(encode(args["expected_runtime"]))
    with pytest.raises(module.RoleCompositionError, match="Actual role implementation differs"):
        module.prepare_role_witness(**args)


@pytest.mark.parametrize("which", ["definition_source_raw", "bridge_raw"])
def test_source_or_bridge_original_body_copy_refuses(role_case, which):
    args = preparation(role_case)
    if which == "definition_source_raw":
        # Copy the actual original input under an authority name; the closure
        # guard must reject it before attempting an RDF/XML interpretation.
        raw = role_case["original"]["input_bytes"]["source.json"]
        role_case["source_raw"] = raw
        role_case["binding"]["source"]["sha256"] = sha(raw)
        role_case["binding"]["definition_replay"]["source_sha256"] = sha(raw)
        args["definition_source_raw"] = raw
    else:
        role_case["original"] = fact_factory.original_inputs(
            field="relation", entity="RO:0002215", body=role_case["bridge_raw"])
        role_case["binding"]["packet_binding"] = role_factory.derive_source_binding(**role_case["original"])
    role_factory.repin(role_case)
    args.update(deepcopy(role_case["original"]))
    args.update(role_binding_raw=encode(role_case["binding"]), role_binding_sha256=role_case["binding_sha256"],
                role_policy_raw=encode(role_case["policy"]), role_policy_sha256=role_case["policy_sha256"])
    with pytest.raises(module.RoleCompositionError, match="retained original-source copy"):
        module.prepare_role_witness(**args)


def test_unchanged_context_preparation_cannot_qualify_itself(role_case):
    result = module.prepare_role_witness(**preparation(role_case, scope="context", support="context_only"))
    assert result["status"] == "ROLE_QUALIFICATION_BINDING_PREPARED_UNREGISTERED"
    assert "qualification" not in result
    assert result["candidate_replay"]["bridge_authority_authenticated"] is False


def test_separately_qualified_definition_does_not_rewrite_role_candidate_flags(role_case):
    args = preparation(role_case)
    prepared = module.prepare_role_witness(**args)
    registration, policy = qualification_records(prepared)
    result = module.compose_role_witness(**qualification_arguments(args, registration, policy))
    assert result["candidate_replay"] == prepared["candidate_replay"]
    assert result["candidate_replay"]["qualified_capabilities"] == []
    assert result["qualification"]["eligible_coverage"][0]["original_field"] == "relation"
    assert result["binding"]["entity"] == "RO:0002215"
    assert not result["native_profile_admitted"] and not result["scientific_approval"]
    assert result["verified_quotes"] == result["calibration_credit"] == result["production_credit"] == 0


@pytest.mark.parametrize("scope,disposition", [("context", "CONTEXT_ONLY"), ("partial", "PARTIAL")])
def test_context_or_partial_without_independent_prerequisites_stays_ineligible(role_case, scope, disposition):
    args = preparation(role_case, scope=scope, support="context_only" if scope == "context" else "partial")
    prepared = module.prepare_role_witness(**args)
    registration, policy = qualification_records(prepared, disposition=disposition)
    for key in ("source_origin", "independence", "explanation_authorship", "bridge_origin", "bridge_independence"):
        registration[key].update(status="UNESTABLISHED", review_receipt_sha256=None)
    result = module.compose_role_witness(**qualification_arguments(args, registration, policy))
    assert result["qualification"]["eligible_coverage"] == []
    assert result["qualification"]["context_coverage"][0]["scope"] == scope


@pytest.mark.parametrize("key", ["source_origin", "independence", "explanation_authorship", "bridge_origin", "bridge_independence"])
def test_exact_eligibility_requires_every_actual_review_prerequisite(role_case, key):
    args = preparation(role_case)
    registration, policy = qualification_records(module.prepare_role_witness(**args))
    registration[key].update(status="UNESTABLISHED", review_receipt_sha256=None)
    with pytest.raises(module.RoleCompositionError):
        module.compose_role_witness(**qualification_arguments(args, registration, policy))


@pytest.mark.parametrize("change", ["scope", "axis"])
def test_shared_qualification_cannot_broaden_explicit_evidence_use(role_case, change):
    args = preparation(role_case, scope="partial" if change == "scope" else "exact", axes=["relation"])
    registration, policy = qualification_records(module.prepare_role_witness(**args))
    if change == "axis":
        registration["coverage"].append({**registration["coverage"][0], "coverage_id": "report-definition",
                                          "purpose": "source_report", "axis": "claim"})
    with pytest.raises(module.RoleCompositionError, match="broadens authored axes/scope"):
        module.compose_role_witness(**qualification_arguments(args, registration, policy))


@pytest.mark.parametrize("key", ["policy_raw", "qualification_registration_raw"])
def test_expected_qualification_and_policy_bytes_cannot_self_repin(role_case, key):
    args = preparation(role_case)
    registration, policy = qualification_records(module.prepare_role_witness(**args))
    combined = qualification_arguments(args, registration, policy)
    combined[key] += b" "
    with pytest.raises(module.RoleCompositionError):
        module.compose_role_witness(**combined)


def test_old_shared_contract_still_refuses_rdfxml_definition_eligibility(role_case):
    prepared = module.prepare_role_witness(**preparation(role_case))
    legacy = deepcopy(prepared)
    legacy["binding"].pop("role_definition")
    legacy["binding"]["source"]["format"] = "rdfxml_named_axioms"
    registration, policy = fact_factory.qualification_records(legacy)
    raw = encode(registration)
    policy["registrations"] = [{"registration_id": registration["registration_id"], "sha256": sha(raw)}]
    old = module.original.qualification
    with pytest.raises(old.QualificationError, match="Unsupported definition replay format"):
        old.validate_authority_qualification(raw, encode(policy), expected_registration_sha256=sha(raw),
                                             expected_policy_sha256=sha(encode(policy)), binding=legacy["binding"])


@pytest.mark.parametrize("damage", [False, True])
def test_fresh_process_actual_role_source_drift_after_replay_refuses(tmp_path, damage):
    copied = tmp_path / "src/edgemech"
    shutil.copytree(Path(module.__file__).parent, copied, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(Path(__file__), tmp_path / "fixture_factory.py")
    expected = tmp_path / "expected.json"
    expected.write_bytes(encode(module.runtime_manifest()))
    program = tmp_path / "check_role_runtime.py"
    program.write_text(
        "import hashlib,json,sys\n"
        "from pathlib import Path\n"
        "import fixture_factory as fixture\n"
        "from edgemech import authority_role_witness_composition as comp\n"
        "args=fixture.preparation(fixture.role_factory.case.__wrapped__())\n"
        "raw=Path(sys.argv[1]).read_bytes()\n"
        "args['expected_runtime']=json.loads(raw)\n"
        "args['expected_runtime_sha256']=hashlib.sha256(raw).hexdigest()\n"
        "actual=comp.role.bind_role_definition_candidate\n"
        "def replay(**keywords):\n"
        "    result=actual(**keywords)\n"
        "    print('ACTUAL_ROLE_REPLAY_COMPLETED',flush=True)\n"
        "    if sys.argv[2]=='damage':\n"
        "        path=Path(comp.role.__file__)\n"
        "        path.write_bytes(path.read_bytes()+b'\\n# Synthetic drift after actual replay.\\n')\n"
        "    return result\n"
        "comp.role.bind_role_definition_candidate=replay\n"
        "comp.prepare_role_witness(**args)\n")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tmp_path / "src") + os.pathsep + str(Path(__file__).parent) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    result = subprocess.run([sys.executable, "-B", str(program), str(expected), "damage" if damage else "unchanged"],
                            env=env, capture_output=True, check=False, timeout=30)
    assert b"ACTUAL_ROLE_REPLAY_COMPLETED" in result.stdout
    if damage:
        assert result.returncode != 0 and b"Actual role implementation differs" in result.stderr
    else:
        assert result.returncode == 0, result.stderr.decode()
