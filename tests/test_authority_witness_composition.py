"""Synthetic composition controls; issues220/228/267, 2026-12-01.

No campaign source, scientific adjudication, native save or quotation allocation.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from edgemech import authority_definition_candidate as definition
from edgemech import authority_fact_candidate as fact
from edgemech import authority_proof_candidate as predecessor
from edgemech import authority_witness_composition as comp
from edgemech.authority_source_binding import derive_source_binding
from edgemech.occurrence_packet import _assemble

EXPLANATION = "An independently authored synthetic explanation retains the selected scope limitation."
OBO = b'''format-version: 1.2
data-version: fixture/1
[Term]
id: TEST:2
name: parent
def: "A synthetic parent process." []

[Term]
id: TEST:42
name: selected
def: "A synthetic selected process with a limited scope." [REF:1] {IAO:0000119="REF:2"}
comment: This restrictive context must remain bound.
is_a: TEST:2 ! parent
'''
BIOLINK = b'''version: fixture/1
default_prefix: biolink
prefixes:
  biolink: https://w3id.org/biolink/vocab/
classes:
  named thing:
    description: A synthetic entity.
  occurrent:
    description: A synthetic process.
slots:
  related to:
    description: A parent relation with a restricted scope.
  capable of:
    is_a: related to
    description: A synthetic capability with an explicit limitation.
    domain: named thing
    range: occurrent
    exact_mappings:
      - RO:0002215
enums:
  fixture:
    permissible_values:
      1:
        description: A legitimate numeric label.
'''


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def original_inputs(field="object", entity="TEST:42", body=None):
    edge = {
        "occurrence_id": "urn:fixture:composition:197", "subject": "TEST:7",
        "predicate": "biolink:capable_of", "relation": "RO:0002215", "object": "TEST:42",
        "origin_transform": "fixture/edges.tsv", "transform_row_number": 1,
        "subject_label": "Synthetic subject", "object_label": "Synthetic process",
        "subject_category": "biolink:OrganismTaxon", "object_category": "biolink:BiologicalProcess",
    }
    edge[field] = entity
    edge.update(original_subject_node={"id": edge["subject"]},
                original_object_node={"id": edge["object"]})
    body = encoded({"source_observation": "synthetic"}) if body is None else body
    source = {"edge": edge, "records": [
        {"text": body.decode(), "text_sha256": sha(body),
         "source_relative_path": "original.json", "locator": "row1"}]}
    return persist_original(edge, source)


def persist_original(edge, source):
    occurrence_raw, source_raw = encoded(edge), encoded(source)
    occurrence = {"path": "occurrence.json", "sha256": sha(occurrence_raw)}
    source_pin = {"path": "source.json", "sha256": sha(source_raw)}
    packet_raw = encoded(_assemble(edge, source, occurrence, source_pin))
    return {"packet_raw": packet_raw, "packet_path": "packet.json", "packet_sha256": sha(packet_raw),
            "input_bytes": {"occurrence.json": occurrence_raw, "source.json": source_raw}}


def example(kind="obo", *, definition_enabled=True, field="object", scope="exact"):
    raw = OBO if kind == "obo" else BIOLINK
    entity = "TEST:42" if kind == "obo" else "biolink:capable_of"
    if kind == "biolink":
        field = "predicate"
    role = predecessor.FIELD_ROLES[field]
    original = original_inputs(field, entity)
    packet = derive_source_binding(**original)
    source_format = "obo_term_links" if kind == "obo" else "biolink_model_fields"
    facts = ([{"field": "id", "expected": entity}] if kind == "obo"
             else [{"field": "is_a", "expected": "related to"}])
    source = {"identity": "fixture:authority", "reference": "https://example.invalid/authority",
              "sha256": sha(raw), "format": source_format,
              "version": {"kind": "embedded", "value": "fixture/1"}}
    registration = {
        "profile": predecessor.REGISTRATION_PROFILE, "registration_id": "fixture-binding-197",
        "status": "PROPOSED_UNREGISTERED", "packet_binding": deepcopy(packet), "source": source,
        "entity": entity, "original_field": field, "original_role": role,
        "witness_role": "relation_statement" if role == "predicate" else "entity_statement",
        "allowed_facts": facts, "version_role": "inspected_retained_release",
        "original_generating_version": "NOT_ESTABLISHED", "definition_coverage": "UNSUPPORTED",
        "independence": {"role": "independent_authority_declared",
                         "basis": "Synthetic independently recorded origin.",
                         "origin_witness_locator": "fixture/origin"},
        "explanation": {"author_id": "fixture-author", "authorship": "independently_authored_declared",
                        "text_sha256": sha(EXPLANATION.encode())},
    }
    sidecar = {
        "profile": predecessor.PROFILE, "kind": "authority_facts", "evidence_kind": "authority",
        "evidence_id": "fixture-evidence-197", "occurrence_id": packet["occurrence_id"],
        "registration_id": registration["registration_id"], "registration_sha256": None,
        "source_identity": source["identity"], "reference": source["reference"],
        "original_field": field, "original_role": role, "witness_role": registration["witness_role"],
        "version_role": "inspected_retained_release", "definition_coverage": "UNSUPPORTED",
        "scope": scope, "scope_rationale": "Synthetic selected witness scope only.",
        "support": "supports", "axes": ["relation" if role == "predicate" else role + "_node"],
        "locator": "fixture selected entity", "inspected_extent": "Synthetic selected facts and context.",
        "explanation": {"author_id": "fixture-author", "authorship": "independently_authored_declared",
                        "text": EXPLANATION},
        "descriptor": {"profile": fact.PROFILE, "format": source_format, "input_sha256": sha(raw),
                       "entity": entity, "version": deepcopy(source["version"]),
                       "facts": deepcopy(facts), "explanation": EXPLANATION},
    }
    definition_record = None
    if definition_enabled:
        descriptor = {
            "profile": definition.PROFILE,
            "format": "obo_definition" if kind == "obo" else "biolink_description",
            "input_sha256": sha(raw), "entity": entity, "version": deepcopy(source["version"]),
            "selector": ({"collection": "Term", "key": entity, "field": "def"} if kind == "obo"
                         else {"collection": "slots", "key": "capable of", "field": "description"}),
        }
        definition_record = {
            "profile": definition.REGISTRATION_PROFILE, "registration_id": "fixture-definition-197",
            "status": "PROPOSED_UNREGISTERED", "binding_registration_sha256": None,
            "binding_sidecar_sha256": None, "descriptor": descriptor,
            "expected_replay": definition.extract_definition_candidate(raw, descriptor),
            "semantic_coverage": "REQUIRES_INDEPENDENT_REVIEW",
        }
    return {"original": original, "authority_raw": raw, "registration": registration,
            "sidecar": sidecar, "definition": definition_record}


def preparation(case):
    registration = encoded(case["registration"])
    sidecar = deepcopy(case["sidecar"])
    sidecar["registration_sha256"] = sha(registration)
    runtime = comp.runtime_manifest()
    args = {**deepcopy(case["original"]), "authority_raw": case["authority_raw"],
            "binding_registration_raw": registration, "binding_registration_sha256": sha(registration),
            "binding_sidecar": sidecar, "expected_runtime": runtime,
            "expected_runtime_sha256": sha(encoded(runtime))}
    if case["definition"] is not None:
        record = deepcopy(case["definition"])
        record["binding_registration_sha256"] = sha(registration)
        record["binding_sidecar_sha256"] = sha(encoded(sidecar))
        raw = encoded(record)
        args.update(definition_registration_raw=raw, definition_registration_sha256=sha(raw))
    return args


def qualification_records(prepared, *, disposition="QUALIFIED_EXACT"):
    binding = prepared["binding"]
    field = binding["original_field"]
    role = predecessor.FIELD_ROLES[field]
    if binding["replay"]["definition_sha256"] is not None:
        purpose, dimension = "definition", "definition"
    elif role == "predicate":
        purpose, dimension = "modeling", "direction"
    else:
        purpose, dimension = "identity", "identity"
    independently_reviewed = {
        "status": "INDEPENDENTLY_REVIEWED", "basis": "Synthetic independent review.",
        "review_receipt_sha256": sha(b"origin-review")}
    coverage = {
        "coverage_id": "fixture-coverage", "purpose": purpose, "original_field": field,
        "original_id": binding["entity"], "semantic_role": role,
        "axis": "relation" if role == "predicate" else role + "_node",
        "dimension": dimension, "assertion_scope": "Synthetic original assertion.",
        "scope": {"QUALIFIED_EXACT": "exact", "PARTIAL": "partial", "CONTEXT_ONLY": "context"}[disposition],
        "disposition": disposition,
        "review_receipt_sha256": sha(b"semantic-review") if disposition == "QUALIFIED_EXACT" else None,
    }
    registration = {
        "profile": comp.qualification.PROFILE, "registration_id": "fixture-qualified-197",
        "status": "SCOPED_REVIEW_RECORD_NOT_NATIVE_ADMISSION", "binding": deepcopy(binding),
        "source_origin": deepcopy(independently_reviewed), "independence": deepcopy(independently_reviewed),
        "explanation_authorship": deepcopy(independently_reviewed), "coverage": [coverage],
    }
    policy = {
        "profile": comp.qualification.POLICY_PROFILE, "policy_id": "fixture-policy-197",
        "scope": "QUALIFICATION_CONTRACT_ONLY_NOT_NATIVE_ADMISSION",
        "protocol_id": "fixture-unregistered-prospective-protocol", "registrations": [],
        "review_receipt_sha256s": [sha(b"origin-review"), sha(b"semantic-review")],
        "replay_implementation_sha256s": [binding["replay"]["implementation_sha256"]],
    }
    return registration, policy


def qualify_arguments(args, registration, policy):
    args = deepcopy(args)
    registration_raw = encoded(registration)
    policy = deepcopy(policy)
    policy["registrations"] = [{"registration_id": registration["registration_id"],
                               "sha256": sha(registration_raw)}]
    policy_raw = encoded(policy)
    args.update(qualification_registration_raw=registration_raw,
                qualification_registration_sha256=sha(registration_raw),
                policy_raw=policy_raw, expected_policy_sha256=sha(policy_raw))
    return args


def composition(case=None, *, disposition="QUALIFIED_EXACT"):
    args = preparation(example() if case is None else case)
    prepared = comp.prepare_authority_witness(**args)
    registration, policy = qualification_records(prepared, disposition=disposition)
    return qualify_arguments(args, registration, policy), prepared, registration, policy


@pytest.mark.parametrize("kind", ["obo", "biolink"])
def test_actual_definition_composition_preserves_context_and_all_candidate_limits(kind):
    args, prepared, _, _ = composition(example(kind))
    before = deepcopy(args)
    result = comp.compose_authority_witness(**args)
    assert args == before
    replay = result["candidate_replay"]
    assert replay["status"] == "CANDIDATE_DEFINITION_REPLAY_ONLY"
    assert replay["semantic_coverage"] == "REQUIRES_INDEPENDENT_REVIEW"
    assert result["qualification"]["eligible_coverage"]
    actual = definition.bind_definition_candidate(
        args["authority_raw"], args["binding_registration_raw"], args["binding_registration_sha256"],
        prepared["binding"]["packet_binding"], args["binding_sidecar"],
        args["definition_registration_raw"], args["definition_registration_sha256"])
    assert replay == actual
    assert result["binding"]["replay"]["facts_sha256"] == sha(encoded(actual["facts"]))
    assert result["binding"]["replay"]["definition_sha256"] == sha(encoded(actual["definition_replay"]))
    assert result["binding"]["replay"]["context_sha256"] == sha(encoded(result["context"]))
    assert result["context"]["candidate_replay"] == actual
    assert result["binding"]["explanation"]["text_sha256"] == sha(EXPLANATION.encode())
    assert result["complete_source_report"] is False
    for record in (result, replay, result["qualification"]):
        assert record["native_profile_admitted"] is record["scientific_approval"] is False
        assert record["verified_quotes"] == record["calibration_credit"] == record["production_credit"] == 0
    assert result["quotation_or_license_disposition"] == "UNCHANGED_EXTERNAL_OBLIGATIONS"


@pytest.mark.parametrize("field", ["subject", "predicate", "relation", "object"])
def test_valid_fact_roles_remain_distinct_without_definition_credit(field):
    args, _, _, _ = composition(example(definition_enabled=False, field=field))
    result = comp.compose_authority_witness(**args)
    assert result["candidate_replay"]["status"] == "CANDIDATE_BINDING_REPLAY_ONLY"
    assert result["binding"]["original_field"] == field
    assert result["binding"]["entity"] == "TEST:42"
    assert result["binding"]["replay"]["definition_sha256"] is None
    assert result["context"]["extent"] == "SELECTED_FACT_REPLAY_ONLY_NO_DEFINITION"
    assert result["candidate_replay"]["complete_definition_coverage"] is False


@pytest.mark.parametrize("scope,disposition", [("context", "CONTEXT_ONLY"), ("partial", "PARTIAL")])
def test_valid_context_controls_never_gain_exact_eligibility(scope, disposition):
    args, _, registration, policy = composition(example(scope=scope), disposition=disposition)
    for name in ("source_origin", "independence", "explanation_authorship"):
        registration[name].update(status="UNESTABLISHED", review_receipt_sha256=None)
    result = comp.compose_authority_witness(**qualify_arguments(args, registration, policy))
    assert result["qualification"]["eligible_coverage"] == []
    assert len(result["qualification"]["context_coverage"]) == 1


@pytest.mark.parametrize("scope", ["partial", "context"])
def test_exact_qualification_cannot_broaden_partial_candidate(scope):
    args, _, _, _ = composition(example(scope=scope))
    with pytest.raises(comp.CompositionError, match="broadens"):
        comp.compose_authority_witness(**args)


def test_qualification_cannot_add_undeclared_axis():
    args, _, registration, policy = composition()
    entry = deepcopy(registration["coverage"][0])
    entry.update(coverage_id="source-report", purpose="source_report", axis="claim")
    registration["coverage"].append(entry)
    with pytest.raises(comp.CompositionError, match="undeclared evidence axis"):
        comp.compose_authority_witness(**qualify_arguments(args, registration, policy))


@pytest.mark.parametrize("part", ["packet", "occurrence.json", "source.json", "authority"])
def test_actual_source_drift_refuses_before_qualification(part):
    args, _, _, _ = composition()
    if part == "authority":
        args["authority_raw"] += b" "
    elif part == "packet":
        args["packet_raw"] += b" "
    else:
        args["input_bytes"][part] += b" "
    with pytest.raises(comp.CompositionError, match="Actual authority replay refused"):
        comp.compose_authority_witness(**args)


@pytest.mark.parametrize("field", ["subject", "predicate", "relation", "object"])
def test_original_packet_projection_cannot_retarget_a_field(field):
    args = preparation(example())
    packet = json.loads(args["packet_raw"])
    packet["original_assertion"][field] = "OTHER:1"
    args["packet_raw"] = encoded(packet)
    args["packet_sha256"] = sha(args["packet_raw"])
    with pytest.raises(comp.CompositionError, match="differs from replayed"):
        comp.prepare_authority_witness(**args)


def test_submitted_packet_closure_cannot_override_actual_source_bytes():
    case = example()
    case["registration"]["packet_binding"]["source_instances"][-1]["sha256"] = sha(b"fake body")
    with pytest.raises(comp.CompositionError, match="Packet role/source-instance"):
        comp.prepare_authority_witness(**preparation(case))


def test_supported_json_biolink_body_copy_is_excluded_under_changed_wrapper():
    # JSON is valid YAML, so the selected source is mechanically replayable when independent.
    model = {"version": "fixture/1", "default_prefix": "biolink",
             "prefixes": {"biolink": "https://w3id.org/biolink/vocab/"},
             "slots": {"capable of": {"is_a": "related to"},
                                            "related to": {"description": "Synthetic parent."}}}
    raw = encoded(model)
    case = example("biolink", definition_enabled=False)
    case["authority_raw"] = raw
    case["registration"]["source"]["sha256"] = case["sidecar"]["descriptor"]["input_sha256"] = sha(raw)
    case["original"] = original_inputs("predicate", "biolink:capable_of", raw)
    case["registration"]["packet_binding"] = derive_source_binding(**case["original"])
    with pytest.raises(comp.CompositionError, match="original-source copy"):
        comp.prepare_authority_witness(**preparation(case))


@pytest.mark.parametrize("mode", ["missing", "extra"])
def test_input_membership_cannot_hide_or_add_original_source(mode):
    args = preparation(example())
    if mode == "missing":
        del args["input_bytes"]["source.json"]
    else:
        args["input_bytes"]["extra.json"] = b"{}"
    with pytest.raises(comp.CompositionError):
        comp.prepare_authority_witness(**args)


@pytest.mark.parametrize("where", ["binding", "definition"])
def test_expected_predecessor_registration_pin_is_not_taken_from_changed_bytes(where):
    args = preparation(example())
    key = where + "_registration_raw"
    args[key] += b" "
    with pytest.raises(comp.CompositionError, match="registration|Registration"):
        comp.prepare_authority_witness(**args)


@pytest.mark.parametrize("missing", ["bytes", "hash"])
def test_definition_bytes_and_expected_pin_are_all_or_none(missing):
    args = preparation(example())
    args["definition_registration_" + ("raw" if missing == "bytes" else "sha256")] = None
    with pytest.raises(comp.CompositionError, match="supplied together"):
        comp.prepare_authority_witness(**args)


@pytest.mark.parametrize("part", ["facts_sha256", "definition_sha256", "context_sha256"])
def test_qualification_cannot_supply_its_own_replay_fingerprint(part):
    args, _, registration, policy = composition()
    registration["binding"]["replay"][part] = sha(b"unrelated content")
    with pytest.raises(comp.CompositionError, match="Caller-derived binding differs"):
        comp.compose_authority_witness(**qualify_arguments(args, registration, policy))


@pytest.mark.parametrize("field", ["original_field", "entity", "version"])
def test_qualification_cannot_substitute_role_entity_or_version(field):
    args, _, registration, policy = composition()
    if field == "version":
        registration["binding"]["source"]["version"]["value"] = "fixture/2"
    else:
        registration["binding"][field] = "relation" if field == "original_field" else "TEST:99"
    with pytest.raises(comp.CompositionError, match="Caller-derived binding differs"):
        comp.compose_authority_witness(**qualify_arguments(args, registration, policy))


@pytest.mark.parametrize("mode", ["changed_text", "changed_author", "nonstring_key"])
def test_authored_explanation_is_bound_without_json_key_coercion(mode):
    args = preparation(example())
    if mode == "changed_text":
        args["binding_sidecar"]["explanation"]["text"] += " Changed."
    elif mode == "changed_author":
        args["binding_sidecar"]["explanation"]["author_id"] = "different-author"
    else:
        args["binding_sidecar"]["explanation"] = {1: "coerced key"}
    with pytest.raises(comp.CompositionError):
        comp.prepare_authority_witness(**args)


@pytest.mark.parametrize("change", ["context", "modifier", "external_reference"])
def test_changed_definition_context_cannot_be_replaced_by_stale_fingerprint(change):
    case = example()
    substitutions = {
        "context": (b"restrictive context", b"expanded context"),
        "modifier": (b'IAO:0000119="REF:2"', b'IAO:0000119="REF:3"'),
        "external_reference": (b"[REF:1]", b"[REF:9]"),
    }
    old, new = substitutions[change]
    case["authority_raw"] = case["authority_raw"].replace(old, new)
    digest = sha(case["authority_raw"])
    case["registration"]["source"]["sha256"] = digest
    case["sidecar"]["descriptor"]["input_sha256"] = digest
    case["definition"]["descriptor"]["input_sha256"] = digest
    case["definition"]["expected_replay"]["source_sha256"] = digest
    with pytest.raises(comp.CompositionError, match="required context differs"):
        comp.prepare_authority_witness(**preparation(case))


def test_identifier_only_replay_cannot_claim_definition_capability():
    args, _, registration, policy = composition(example(definition_enabled=False))
    registration["coverage"][0].update(purpose="definition", dimension="definition")
    with pytest.raises(comp.CompositionError, match="lacks actual definition replay"):
        comp.compose_authority_witness(**qualify_arguments(args, registration, policy))


@pytest.mark.parametrize("name", ["source_origin", "independence", "explanation_authorship"])
def test_missing_independent_review_cannot_qualify_an_exact_witness(name):
    args, _, registration, policy = composition()
    registration[name].update(status="UNESTABLISHED", review_receipt_sha256=None)
    with pytest.raises(comp.CompositionError, match="requires independent origin"):
        comp.compose_authority_witness(**qualify_arguments(args, registration, policy))


@pytest.mark.parametrize("where", ["registration", "policy"])
def test_qualification_expected_pins_are_separate_trust_anchors(where):
    args, _, _, _ = composition()
    key = "qualification_registration_raw" if where == "registration" else "policy_raw"
    args[key] += b" "
    with pytest.raises(comp.CompositionError, match="digest differs"):
        comp.compose_authority_witness(**args)


def test_policy_must_recognize_actual_implementation_aggregate():
    args, _, registration, policy = composition()
    policy["replay_implementation_sha256s"] = [sha(b"different runtime")]
    with pytest.raises(comp.CompositionError, match="implementation is outside"):
        comp.compose_authority_witness(**qualify_arguments(args, registration, policy))


@pytest.mark.parametrize("change", ["component", "dependency", "interpreter", "extra", "missing"])
def test_runtime_manifest_is_not_implicitly_adopted_from_submission(change):
    args = preparation(example())
    manifest = args["expected_runtime"]
    if change == "component":
        manifest["components"]["fact_replay"] = sha(b"different parser")
    elif change == "dependency":
        manifest["dependencies"]["PyYAML"] = "wrong"
    elif change == "interpreter":
        manifest["interpreter"]["version"] = "0.0.0"
    elif change == "extra":
        manifest["components"]["invented"] = sha(b"extra")
    else:
        del manifest["components"]["shared_qualification_schema"]
    args["expected_runtime_sha256"] = sha(encoded(manifest))
    with pytest.raises(comp.CompositionError, match="differs from expected pins"):
        comp.prepare_authority_witness(**args)


def test_runtime_manifest_digest_is_independently_required():
    args = preparation(example())
    args["expected_runtime_sha256"] = sha(b"different")
    with pytest.raises(comp.CompositionError, match="manifest digest mismatch"):
        comp.prepare_authority_witness(**args)


@pytest.mark.parametrize("damage", [False, True])
def test_fresh_process_actual_parser_drift_is_detected(tmp_path, damage):
    package = Path(comp.__file__).parent
    copied = tmp_path / "src" / "edgemech"
    shutil.copytree(package, copied, ignore=shutil.ignore_patterns("__pycache__"))
    if damage:
        parser = copied / "authority_fact_candidate.py"
        parser.write_bytes(parser.read_bytes() + b"\n# Changed implementation fixture.\n")
    expected = comp.runtime_manifest()
    manifest = tmp_path / "expected.json"
    manifest.write_bytes(encoded(expected))
    program = tmp_path / "check_runtime.py"
    program.write_text(
        "import hashlib,json,sys\n"
        "from pathlib import Path\n"
        "from edgemech.authority_witness_composition import check_runtime_binding\n"
        "raw=Path(sys.argv[1]).read_bytes()\n"
        "check_runtime_binding(json.loads(raw),hashlib.sha256(raw).hexdigest())\n")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tmp_path / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")}
    result = subprocess.run([sys.executable, "-B", str(program), str(manifest)],
                            env=env, capture_output=True, check=False, timeout=30)
    if damage:
        assert result.returncode != 0
        assert b"Replay implementation differs from expected pins" in result.stderr
    else:
        assert result.returncode == 0, result.stderr.decode()


@pytest.mark.parametrize("damage", [False, True])
def test_fresh_process_parser_drift_during_replay_is_detected(tmp_path, damage):
    copied = tmp_path / "src" / "edgemech"
    shutil.copytree(Path(comp.__file__).parent, copied,
                    ignore=shutil.ignore_patterns("__pycache__"))
    # This synthetic wrapper calls the real predecessor before modifying only
    # the disposable parser copy. Production accepts no import path or hook.
    shutil.copyfile(Path(__file__), tmp_path / "fixture_factory.py")
    manifest = tmp_path / "expected.json"
    manifest.write_bytes(encoded(comp.runtime_manifest()))
    program = tmp_path / "check_during_replay.py"
    program.write_text(
        "import hashlib,json,sys\n"
        "from pathlib import Path\n"
        "import fixture_factory as fixture\n"
        "from edgemech import authority_witness_composition as comp\n"
        "raw=Path(sys.argv[1]).read_bytes()\n"
        "args=fixture.preparation(fixture.example(definition_enabled=False))\n"
        "args['expected_runtime']=json.loads(raw)\n"
        "args['expected_runtime_sha256']=hashlib.sha256(raw).hexdigest()\n"
        "actual=comp.predecessor.bind_authority_proof_candidate\n"
        "def replay(*positional,**keywords):\n"
        "    result=actual(*positional,**keywords)\n"
        "    print('ACTUAL_PREDECESSOR_REPLAY_COMPLETED',flush=True)\n"
        "    if sys.argv[2]=='damage':\n"
        "        parser=Path(comp.fact.__file__)\n"
        "        parser.write_bytes(parser.read_bytes()+b'\\n# Drift after replay.\\n')\n"
        "    return result\n"
        "comp.predecessor.bind_authority_proof_candidate=replay\n"
        "comp.prepare_authority_witness(**args)\n")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tmp_path / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")}
    result = subprocess.run([sys.executable, "-B", str(program), str(manifest),
                             "damage" if damage else "unchanged"], env=env,
                            capture_output=True, check=False, timeout=30)
    assert b"ACTUAL_PREDECESSOR_REPLAY_COMPLETED" in result.stdout
    if damage:
        assert result.returncode != 0
        assert b"Replay implementation differs from expected pins" in result.stderr
    else:
        assert result.returncode == 0, result.stderr.decode()


def test_no_submitted_prepared_binding_parameter_is_admitted():
    args = preparation(example())
    with pytest.raises(TypeError, match="unexpected keyword"):
        comp.prepare_authority_witness(**args, binding={"forged": "replay"})


def test_native_v1_is_unchanged_and_does_not_select_composition():
    from edgemech import occurrence_review
    assert occurrence_review.PROFILE == "edgemech-occurrence-review/v1"
    source = Path(occurrence_review.__file__).read_text()
    assert "authority_witness_composition" not in source
    assert "authority_facts" not in source
