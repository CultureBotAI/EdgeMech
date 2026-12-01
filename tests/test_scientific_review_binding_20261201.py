"""Synthetic frozen ten-case selection and real v4 draft replay; no SAVE."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import test_occurrence_profile as profile_case
import test_occurrence_review_v2 as v2case
import test_occurrence_review_v4 as v4case
from kg_microbe_reviews import ReviewError

from edgemech.occurrence_packet import build_packet

ROOT = Path(__file__).resolve().parents[1]
HELPER = "scripts/adhoc/scientific_review_binding_20261201.py"
NAMESPACE = ".temp/reviewer-a"
CONTROL = NAMESPACE + "/synthetic-00"
SELECTOR = ".temp/package/execution.json"
MANIFEST = ".temp/package/manifest.json"
BINDING = CONTROL + "/binding.json"
mixed, categorical, inspected = v4case.mixed, v4case.categorical, v4case.inspected


@pytest.fixture
def case(tmp_path):
    root = tmp_path / "input"
    root.mkdir()
    return v4case.case.__wrapped__(root)


@pytest.fixture
def binding_module():
    sys.path.insert(0, str(ROOT / "scripts/adhoc"))
    # Test-only source selection permits a fresh-process, pinned pre-fix contrast.
    source = Path(os.environ.get("EDGEMECH_BINDING_TEST_HELPER", str(ROOT / HELPER)))
    spec = importlib.util.spec_from_file_location("synthetic_scientific_binding", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def put(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.chmod(0o600)
    raw = value if isinstance(value, bytes) else v2case.encode(value)
    target.write_bytes(raw)
    return v2case.pin(root, path)


def controls(data):
    """Test caller explicitly pins reviewed late objects; production never does this."""
    module, root, binding = data["module"], data["root"], data["binding"]
    for key in ("review", "anchors", "registration"):
        binding[key] = put(root, CONTROL + "/" + key + ".json", data[key])
        binding[key + "_sha256"] = module.digest(data[key])
    data["case_binding_pin"] = put(root, BINDING, binding)


def repin_selector(data):
    """Explicit test re-freeze of metadata to reach guards beyond an old raw pin."""
    root = data["root"]
    data["selector_pin"] = put(root, SELECTOR, data["selector"])
    row = next(p for p in data["manifest"]["files"] if p["path"] == SELECTOR)
    row["sha256"] = data["selector_pin"]["sha256"]
    data["manifest_pin"] = put(root, MANIFEST, data["manifest"])
    data["binding"].update(selector=data["selector_pin"], manifest=data["manifest_pin"])
    controls(data)


def run(data, **overrides):
    pins = {key: data[key] for key in ("selector_pin", "manifest_pin", "case_binding_pin")}
    pins.update(overrides)
    return data["module"].validate(data["root"], **pins)


@pytest.fixture
def package(binding_module, inspected, monkeypatch):
    """Real v4 role/category/literal/context case plus nine frozen synthetic packets.

    Only the preregistered cohort/PINS are synthetic substitutions. Neither
    round.verify nor the actual v4 validator is mocked. This validates one draft,
    while the selector and native packet verification require all ten cases.
    """
    module, (root, review, sidecar) = binding_module, inspected
    v2case.add_role(inspected)
    # Keep the agreeing fact witness. The legacy removal helper rebuilds the
    # fact policy and would discard this fixture's nested category endpoint pin.
    v4case.paper_context(inspected)
    review["reviewer"].update(identity="Synthetic A", model="synthetic-model")
    profile_case.setup_git(inspected)
    head = review["source"]["git_revision"]
    frozen = v4case.freeze(inspected)
    anchors = frozen["anchors"]

    catalog = json.loads((root / "inspection-catalog.json").read_bytes())
    catalog_pin = put(root, CONTROL + "/inspection-catalog.json", catalog)
    sidecar["inspection_catalog"] = catalog_pin
    proof_pin = put(root, CONTROL + "/proofs.json", sidecar)
    original = {p["path"]: p["sha256"] for p in review["source"]["inputs"]}
    primary = {p: sha for p, sha in original.items()
               if p not in {"proofs.json", "inspection-catalog.json"}}
    authored = {p["path"]: p["sha256"] for p in (catalog_pin, proof_pin)}
    review["source"]["inputs"] = [
        {"path": p, "sha256": sha, "role": "Synthetic exact source"}
        for p, sha in (primary | authored).items()
    ]
    anchors.update(proofs=proof_pin, source_inputs=primary | authored,
                   review_sha256=module.digest(review))
    anchors["inspection"]["catalog"] = catalog_pin
    static = {key: deepcopy(anchors[key]) for key in module.STATIC_FIELDS}
    classes = [{"input": deepcopy(e["input"]), "source_kind": e["source_kind"],
                "source_review": deepcopy(e["inspection"]["source_review"])}
               for e in catalog["entries"]]
    packet = json.loads((root / "packet.json").read_bytes())
    packet_pin = v2case.pin(root, "packet.json")
    originals, cases = [], []
    files = {path: {"path": path, "role": "source_input"} for path in primary}
    source_ids = {}
    for proof in sidecar["proofs"]:
        source_ids.setdefault(proof["input"]["path"], []).append(proof["evidence_id"])
    for entry in catalog["entries"]:
        source_ids.setdefault(entry["input"]["path"], []).append(entry["evidence_id"])
    for path, ids in source_ids.items():
        files[path]["evidence_ids"] = ids
        files[path]["role"] = "packet" if path == "packet.json" else (
            "evidence" if path == "paper.xml" else "authority")
        if files[path]["role"] == "authority":
            files[path]["version"] = "synthetic-retained-v1"
    selected_ids = [e["evidence_id"] for e in review["evidence"]]
    selected = {"case_id": "synthetic-00", "occurrence_id": packet["occurrence_id"],
                "packet": packet_pin, "primary_inputs": primary, "static_anchors": static,
                "context_classifications": classes,
                "paper_exclusions": deepcopy(anchors["inspection"]["paper_exclusions"])}
    selectors = [selected]

    def add_case(cid, value, path, ids):
        originals.append({"case_id": cid, "occurrence_id": value["occurrence_id"],
                          "original_assertion": value["original_assertion"],
                          "endpoints": {side: {"private_record_sha256":
                                       value["endpoints"][side]["record_sha256"]}
                                        for side in ("subject", "object")}})
        cases.append({"case_id": cid, "packet_path": path, "evidence_ids": ids})

    add_case("synthetic-00", packet, "packet.json", selected_ids)
    for index in range(1, 10):
        cid = f"synthetic-{index:02d}"
        edge = deepcopy(json.loads((root / "source.json").read_bytes())["edge"])
        edge.update(occurrence_id="urn:kg-microbe:occurrence:v1:" + f"{index + 1:064x}",
                    transform_row_number=index + 1)
        source_pin = put(root, f"cases/{cid}/source.json", {"edge": edge, "records": []})
        value = build_packet(edge, {"edge": edge, "records": []},
                             occurrence_input=source_pin, source_input=source_pin, root=root)
        other_packet = put(root, f"cases/{cid}/packet.json", value)
        eid = cid + "-packet"
        files[source_pin["path"]] = {"path": source_pin["path"], "role": "original_input"}
        files[other_packet["path"]] = {"path": other_packet["path"], "role": "packet",
                                       "evidence_ids": [eid]}
        add_case(cid, value, other_packet["path"], [eid])
        other_primary = {static[key]["path"]: static[key]["sha256"] for key in module.POLICY_FIELDS}
        other_primary.update({p["path"]: p["sha256"] for p in (source_pin, other_packet)})
        selectors.append({"case_id": cid, "occurrence_id": value["occurrence_id"],
                          "packet": other_packet, "primary_inputs": other_primary,
                          "static_anchors": deepcopy(static), "context_classifications": [],
                          "paper_exclusions": {"sha256s": [], "identifiers": [], "references": []}})

    rounds = module.rounds
    put(root, rounds.PROTOCOL, {"cohort_id": "synthetic-ten-case-binding"})
    put(root, rounds.COHORT, {"cases": originals})
    monkeypatch.setattr(rounds, "PINS", {
        path: v2case.pin(root, path)["sha256"] for path in (rounds.PROTOCOL, rounds.COHORT)
    })
    fixed = {"docs/record-review-profile.md", "scripts/adhoc/calibration_round_20261116.py"}
    for path in sorted(rounds.RUNTIME_PATHS | fixed | {HELPER}):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        source = Path(module.__file__) if path == HELPER else ROOT / path
        shutil.copyfile(source, root / path)
        if path not in fixed:
            files[path] = {"path": path, "role": "proof_adapter"}
    put(root, "instructions.json", {"text": "Synthetic authoring only; no scientific judgment."})
    files["instructions.json"] = {"path": "instructions.json", "role": "instructions"}
    runtime = module.runtime_manifest()
    selector = {"schema": module.SCHEMA, "review_profile": module.local.adapter.PROFILE,
                "runtime": runtime, "runtime_sha256": module.digest(runtime),
                "reviewers": {
                    "reviewer-a": {"workdir": str(root), "namespace": NAMESPACE},
                    "reviewer-b": {"workdir": str(root.parent / "other-input"),
                                   "namespace": ".temp/reviewer-b"}}, "cases": selectors}
    selector_pin = put(root, SELECTOR, selector)
    files[SELECTOR] = {"path": SELECTOR, "role": "proof_adapter"}
    put(root, "freeze-config.json", {"round_id": "synthetic-binding-round",
                                    "package_purpose": "scientific_calibration_candidate",
                                    "files": list(files.values()), "cases": cases})
    rounds.freeze(root, "freeze-config.json", MANIFEST)
    manifest_pin = v2case.pin(root, MANIFEST)
    registration = {
        "profile": module.local.REGISTRATION_PROFILE, "registration_id": "synthetic-case-binding",
        "review_profile": module.local.adapter.PROFILE, "root": str(root), "git_head": head,
        "repository": review["repository"], "review_sha256": module.digest(review),
        "anchors_sha256": module.digest(anchors),
        "runtime_sha256": module.digest(runtime["local_actions"]),
        "protocol": deepcopy(anchors["protocol"]), "protocol_id": anchors["protocol_id"],
        "actions": ["validate"], "storage_authorization": None,
    }
    binding = {"schema": module.CASE_SCHEMA, "selector": selector_pin,
               "manifest": manifest_pin, "case_id": "synthetic-00", "packet": packet_pin,
               "reviewer": {"slot": "reviewer-a", "id": "Synthetic A", "model": "synthetic-model",
                            "session_id": "synthetic-session", "namespace": NAMESPACE,
                            "historical_exposure": "Synthetic fixture; no actual scientific reviewer"},
               "proofs": proof_pin, "authored_inputs": authored}
    data = {"module": module, "root": root, "review": review, "sidecar": sidecar,
            "anchors": anchors, "registration": registration, "binding": binding,
            "selector": selector, "manifest": json.loads((root / MANIFEST).read_bytes()),
            "selector_pin": selector_pin, "manifest_pin": manifest_pin}
    controls(data)
    return data


def test_real_v4_preserves_whole_six_axis_review_and_context_without_credit(package):
    before = deepcopy(package["review"])
    original_bytes = {p: (package["root"] / p).read_bytes()
                      for p in package["anchors"]["source_inputs"]}
    result = run(package)
    nested = result["validation"]
    assert result["status"] == "TRUSTED_BINDING_REPLAYED_NOT_ADMITTED"
    assert package["review"] == before
    assert json.loads((package["root"] / package["binding"]["review"]["path"]).read_bytes()) == before
    assert len(nested["assessments"]) == 6
    assert nested["verified_evidence"] == len(package["sidecar"]["proofs"])
    assert nested["verified_role_definition_replays"] == nested["verified_category_definition_replays"] == 1
    assert nested["verified_quotes"] == 2 and nested["inspected_context_entries"] == 1
    mapped = result["evidence_mapping"]
    assert mapped["annotation"]["representation"] == "inspection_context"
    assert mapped["annotation"]["eligibility"] == "none" and not mapped["annotation"]["proof_verified"]
    assert mapped["paper"]["representation"] == "proof" and mapped["paper"]["proof_verified"]
    assert set(mapped) == {e["evidence_id"] for e in before["evidence"]}
    assert all(nested[key] is False for key in package["module"].local.FALSE_FIELDS)
    assert all(nested[key] == 0 for key in package["module"].local.ZERO_FIELDS)
    assert result["scientific_approval"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    assert result["canonical_persistence"] == "not_attempted"
    assert not (package["root"] / package["module"].local.shared.REPORT_ROOT).exists()
    assert original_bytes == {p: (package["root"] / p).read_bytes() for p in original_bytes}
    assert len(package["module"].rounds.verify(package["root"], MANIFEST)["packet_replay"]) == 10


@pytest.mark.parametrize("key", ["selector_pin", "manifest_pin", "case_binding_pin"])
def test_external_raw_pins_cannot_be_adopted_from_files(package, key):
    wrong = {**package[key], "sha256": "0" * 64}
    with pytest.raises(ValueError, match="Raw input pin differs"):
        run(package, **{key: wrong})


@pytest.mark.parametrize("field", ["review_sha256", "anchors_sha256", "registration_sha256"])
def test_expected_object_digest_is_required_separately(package, field):
    package["binding"][field] = "0" * 64
    package["case_binding_pin"] = put(package["root"], BINDING, package["binding"])
    with pytest.raises(ValueError, match="Late object digest differs"):
        run(package)


@pytest.mark.parametrize("record,field", [
    ("binding", "anchors_sha256"), ("binding", "reviewer"),
    ("selector", "runtime_sha256"), ("selector", "cases"),
])
@pytest.mark.parametrize("damage", ["missing", "extra"])
def test_closed_records_refuse_missing_and_extra_fields(package, record, field, damage):
    value = package[record]
    if damage == "missing":
        value.pop(field)
    else:
        value["unrecognized"] = True
    if record == "selector":
        repin_selector(package)
    else:
        package["case_binding_pin"] = put(package["root"], BINDING, value)
    with pytest.raises(ValueError, match="Invalid closed"):
        run(package)


@pytest.mark.parametrize("field", [
    "protocol_id", "policy", "role_qualification_policy", "category_qualification_policy",
    "runtime_sha256", "adapter_runtime_sha256",
])
def test_repinning_late_static_trust_cannot_replace_package_policy(package, field):
    value = package["anchors"][field]
    package["anchors"][field] = ({**value, "sha256": "0" * 64} if isinstance(value, dict)
                                  else "changed" if field == "protocol_id" else "0" * 64)
    controls(package)
    with pytest.raises(ValueError, match="Late static anchor differs"):
        run(package)


@pytest.mark.parametrize("damage", ["kind", "paper_exclusions", "source_review"])
def test_late_context_classification_and_provenance_are_caller_bound(package, damage):
    if damage == "kind":
        package["anchors"]["inspection"]["sources"]["annotation"]["source_kind"] = "database_record"
    elif damage == "paper_exclusions":
        package["anchors"]["inspection"]["paper_exclusions"]["sha256s"] = []
    else:
        path = package["anchors"]["inspection"]["catalog"]["path"]
        catalog = json.loads((package["root"] / path).read_bytes())
        catalog["entries"][0]["inspection"]["source_review"]["sha256"] = "0" * 64
        new = put(package["root"], path, catalog)
        package["anchors"]["inspection"]["catalog"] = new
        package["binding"]["authored_inputs"][path] = new["sha256"]
        package["anchors"]["source_inputs"][path] = new["sha256"]
        next(row for row in package["review"]["source"]["inputs"]
             if row["path"] == path)["sha256"] = new["sha256"]
        package["anchors"]["review_sha256"] = package["module"].digest(package["review"])
        package["registration"]["review_sha256"] = package["anchors"]["review_sha256"]
        package["registration"]["anchors_sha256"] = package["module"].digest(package["anchors"])
    controls(package)
    with pytest.raises(ValueError, match="Late (context|paper)"):
        run(package)


def test_authored_map_cannot_replace_primary_even_with_same_hash(package):
    package["binding"]["authored_inputs"].update({"packet.json": package["binding"]["packet"]["sha256"]})
    controls(package)
    with pytest.raises(ValueError, match="replace frozen primary"):
        run(package)


@pytest.mark.parametrize("damage", ["omit", "extra", "control", "other_namespace"])
def test_complete_source_closure_and_control_partition(package, damage):
    authored = package["binding"]["authored_inputs"]
    if damage == "omit":
        authored.pop(package["binding"]["proofs"]["path"])
    elif damage == "extra":
        authored[CONTROL + "/extra.json"] = "0" * 64
    elif damage == "control":
        authored[package["binding"]["review"]["path"]] = package["binding"]["review"]["sha256"]
    else:
        extra = put(package["root"], ".temp/reviewer-b/foreign.json", {"synthetic": True})
        authored[extra["path"]] = extra["sha256"]
        package["anchors"]["source_inputs"][extra["path"]] = extra["sha256"]
        package["review"]["source"]["inputs"].append({**extra, "role": "Synthetic foreign input"})
        package["anchors"]["review_sha256"] = package["module"].digest(package["review"])
        package["registration"]["review_sha256"] = package["anchors"]["review_sha256"]
        package["registration"]["anchors_sha256"] = package["module"].digest(package["anchors"])
    controls(package)
    with pytest.raises(ValueError, match="closure|cyclic|namespace"):
        run(package)


@pytest.mark.parametrize("field,value", [
    ("id", "Other reviewer"), ("model", "unknown"), ("session_id", ""),
    ("historical_exposure", ""), ("namespace", ".temp/reviewer-b"), ("slot", "reviewer-b"),
])
def test_actual_identity_and_namespace_cannot_drift(package, field, value):
    package["binding"]["reviewer"][field] = value
    controls(package)
    with pytest.raises(ValueError, match="reviewer|Reviewer|Canonical"):
        run(package)


@pytest.mark.parametrize("key", ["review", "proofs", "anchors", "registration"])
def test_control_files_must_stay_in_selected_reviewer_namespace(package, key):
    package["binding"][key]["path"] = ".temp/reviewer-b/borrowed.json"
    package["case_binding_pin"] = put(package["root"], BINDING, package["binding"])
    with pytest.raises(ValueError, match="escapes reviewer namespace"):
        run(package)


@pytest.mark.parametrize("path", ["paper.xml", CONTROL + "/proofs.json", CONTROL + "/review.json"])
def test_actual_raw_drift_is_rejected(package, path):
    put(package["root"], path, (package["root"] / path).read_bytes() + b"\n")
    with pytest.raises(ValueError, match="[Pp]in|changed"):
        run(package)


@pytest.mark.parametrize("raw", [b'{"schema":1,"schema":2}', b'{"schema":NaN}'])
def test_duplicate_or_nonfinite_binding_json_refuses(package, raw):
    package["case_binding_pin"] = put(package["root"], BINDING, raw)
    with pytest.raises(ValueError, match="[Dd]uplicate|Nonfinite"):
        run(package)


@pytest.mark.parametrize("damage", ["runtime", "profile", "missing_case", "duplicate_case", "workdir", "namespace"])
def test_rebound_selector_still_enforces_fixed_runtime_and_ten_case_scope(package, damage):
    selector = package["selector"]
    if damage == "runtime":
        selector["runtime"]["helper_sha256"] = "0" * 64
        selector["runtime_sha256"] = package["module"].digest(selector["runtime"])
    elif damage == "profile":
        selector["review_profile"] = "edgemech-occurrence-review/v1"
    elif damage == "missing_case":
        selector["cases"].pop()
    elif damage == "duplicate_case":
        selector["cases"][-1] = deepcopy(selector["cases"][0])
    else:
        selector["reviewers"]["reviewer-b"][damage] = selector["reviewers"]["reviewer-a"][damage]
    repin_selector(package)
    with pytest.raises(ValueError, match="runtime|profile|ten original|cohort|overlap"):
        run(package)


@pytest.mark.parametrize("member", [SELECTOR, HELPER])
def test_selector_and_consumer_must_belong_to_exact_frozen_manifest(package, member):
    package["manifest"]["files"] = [p for p in package["manifest"]["files"] if p["path"] != member]
    package["manifest_pin"] = put(package["root"], MANIFEST, package["manifest"])
    package["binding"]["manifest"] = package["manifest_pin"]
    controls(package)
    with pytest.raises(ValueError, match="not in the frozen runtime"):
        run(package)


def test_missing_original_manifest_case_refuses_native_round_verification(package):
    package["manifest"]["cases"].pop()
    package["manifest_pin"] = put(package["root"], MANIFEST, package["manifest"])
    package["binding"]["manifest"] = package["manifest_pin"]
    controls(package)
    with pytest.raises(ValueError, match="[Cc]ase|cohort"):
        run(package)


@pytest.mark.parametrize("damage", ["packet", "evidence"])
def test_primary_sources_cannot_borrow_from_another_original_case(package, damage):
    selected, other = package["selector"]["cases"][:2]
    if damage == "packet":
        selected["primary_inputs"][other["packet"]["path"]] = other["packet"]["sha256"]
    else:
        other["primary_inputs"]["paper.xml"] = selected["primary_inputs"]["paper.xml"]
    repin_selector(package)
    with pytest.raises(ValueError, match="another original case|another case packet"):
        run(package)


@pytest.mark.parametrize("damage", ["save", "storage", "no_git"])
def test_foundation_never_accepts_save_authority(package, damage):
    if damage == "save":
        package["registration"]["actions"] = ["validate", "save"]
    elif damage == "storage":
        package["registration"]["storage_authorization"] = {"action": "append_shared_review_pair"}
    else:
        package["registration"]["git_head"] = None
    controls(package)
    with pytest.raises(ValueError, match="Foundation permits validation only"):
        run(package)
    assert not (package["root"] / package["module"].local.shared.REPORT_ROOT).exists()


@pytest.mark.parametrize("damage", ["head", "origin"])
def test_git_identity_changed_after_real_v4_replay_refuses(package, monkeypatch, damage):
    module, root = package["module"], package["root"]
    real_validate = module.local.adapter.validate_occurrence_review
    before = {path: (root / path).read_bytes() for path in package["anchors"]["source_inputs"]}
    completed = []

    def validate_then_change_identity(*args, **kwargs):
        result = real_validate(*args, **kwargs)
        completed.append(result)
        if damage == "head":
            profile_case.git(root, "-c", "user.name=Synthetic", "-c",
                             "user.email=synthetic@example.invalid", "commit", "--allow-empty",
                             "-qm", "Synthetic identity drift after successful v4 replay")
        else:
            profile_case.git(root, "remote", "set-url", "origin",
                             "https://github.com/Synthetic/Other.git")
        return result

    monkeypatch.setattr(module.local.adapter, "validate_occurrence_review", validate_then_change_identity)
    with pytest.raises(ReviewError, match="Current (Git head|origin) differs"):
        run(package)
    assert len(completed) == 1
    assert completed[0]["status"] == "OFFLINE_V4_INSPECTION_CANDIDATE_VALIDATED_NOT_ADMITTED"
    assert before == {path: (root / path).read_bytes() for path in before}
    assert not (root / module.local.shared.REPORT_ROOT).exists()


def relocate_nested_raw_source(data, source_pin):
    """Move unchanged synthetic bytes and rebind every dependent transport pin.

    The old raw member stays in the manifest. The adversarial selector removes
    it from this case's primary set and instead accepts an authored copy. No
    qualification bytes, scientific statement, scope or assessment is changed.
    """
    module, root = data["module"], data["root"]
    original = deepcopy(source_pin)
    raw = (root / original["path"]).read_bytes()
    moved = put(root, CONTROL + "/relocated/" + Path(original["path"]).name, raw)
    assert moved["sha256"] == original["sha256"]

    def replace(value):
        if isinstance(value, dict):
            if value == original:
                return deepcopy(moved)
            return {key: replace(item) for key, item in value.items()}
        if isinstance(value, list):
            return [replace(item) for item in value]
        return value

    selected = data["selector"]["cases"][0]
    assert selected["primary_inputs"].pop(original["path"]) == original["sha256"]
    data["binding"]["authored_inputs"][moved["path"]] = moved["sha256"]
    data["sidecar"] = replace(data["sidecar"])
    data["anchors"]["evidence"] = replace(data["anchors"]["evidence"])
    proof_pin = put(root, data["binding"]["proofs"]["path"], data["sidecar"])
    data["binding"]["proofs"] = proof_pin
    data["binding"]["authored_inputs"][proof_pin["path"]] = proof_pin["sha256"]
    data["anchors"]["proofs"] = proof_pin
    closure = selected["primary_inputs"] | data["binding"]["authored_inputs"]
    data["anchors"]["source_inputs"] = closure
    for row in data["review"]["source"]["inputs"]:
        if row["path"] == original["path"]:
            row.update(moved)
        row["sha256"] = closure[row["path"]]
    assert {row["path"]: row["sha256"] for row in data["review"]["source"]["inputs"]} == closure
    data["anchors"]["review_sha256"] = module.digest(data["review"])
    data["registration"]["review_sha256"] = data["anchors"]["review_sha256"]
    data["registration"]["anchors_sha256"] = module.digest(data["anchors"])
    repin_selector(data)
    assert (root / original["path"]).read_bytes() == raw == (root / moved["path"]).read_bytes()
    assert any(row["path"] == original["path"] and row["sha256"] == original["sha256"]
               for row in data["manifest"]["files"])


@pytest.mark.parametrize("source", [
    "category_prefix_context", "category_prefix_map", "category_endpoint",
    "role_bridge", "role_policy",
])
def test_nested_raw_sources_cannot_move_to_authored_input_closure(package, source):
    category = next(p for p in package["sidecar"]["proofs"] if p["evidence_id"] == "category")
    role = next(p for p in package["sidecar"]["proofs"] if p["evidence_id"] == "role-relation")
    sources = {
        "category_prefix_context": category["prefix_context"],
        "category_prefix_map": category["prefix_maps"][0]["input"],
        "category_endpoint": category["endpoint"]["input"],
        "role_bridge": role["bridge"],
        "role_policy": role["role_policy"],
    }
    before = deepcopy(package["review"])
    relocate_nested_raw_source(package, sources[source])
    assert {key: value for key, value in package["review"].items() if key != "source"} == {
        key: value for key, value in before.items() if key != "source"
    }
    assert {key: value for key, value in package["review"]["source"].items() if key != "inputs"} == {
        key: value for key, value in before["source"].items() if key != "inputs"
    }
    with pytest.raises(ValueError, match="Raw or interpretation source is outside frozen primary inputs"):
        run(package)
    assert not (package["root"] / package["module"].local.shared.REPORT_ROOT).exists()


def test_canonical_source_rows_cannot_duplicate_a_pinned_input(package):
    package["review"]["source"]["inputs"].append(deepcopy(package["review"]["source"]["inputs"][0]))
    package["anchors"]["review_sha256"] = package["module"].digest(package["review"])
    package["registration"]["review_sha256"] = package["anchors"]["review_sha256"]
    package["registration"]["anchors_sha256"] = package["module"].digest(package["anchors"])
    controls(package)
    with pytest.raises(ValueError, match="Canonical source inputs are not the unique complete closure"):
        run(package)
