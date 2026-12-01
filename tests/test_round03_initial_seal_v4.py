"""Synthetic complete-ten real-v4 seals; no canonical SAVE or scientific answers."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from kg_microbe_reviews import ReviewError

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "src/edgemech").is_dir() and (parent / "tests").is_dir())
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts/adhoc"))
import test_round03_initial_seal as legacy_seal_tests  # noqa: E402
import test_scientific_review_binding_20261201 as foundation_case  # noqa: E402

HELPER = "scripts/adhoc/seal_m5_round03_initial_20261116.py"
NAMESPACE = foundation_case.NAMESPACE
CONFIG = NAMESPACE + "/seal-config.json"
OUTPUT = NAMESPACE + "/initial-seal"
MANIFEST = ".temp/package/seal-manifest.json"
binding_module = foundation_case.binding_module
case, mixed = foundation_case.case, foundation_case.mixed
categorical, inspected = foundation_case.categorical, foundation_case.inspected
base_package = foundation_case.package
round_inputs = legacy_seal_tests.round_inputs
legacy_round = legacy_seal_tests.authored_round
put = foundation_case.put


@pytest.fixture
def seal_module():
    adjacent = Path(__file__).with_name(Path(HELPER).name)
    default = adjacent if adjacent.is_file() else ROOT / HELPER
    path = Path(os.environ.get("EDGEMECH_SEAL_TEST_HELPER", str(default)))
    spec = importlib.util.spec_from_file_location("synthetic_v4_seal", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_case(data, index):
    item, root, module = data["case_data"][index], data["root"], data["module"].binding
    late, review, anchors = item["late"], item["review"], item["anchors"]
    selected = data["selector"]["cases"][index]
    control = NAMESPACE + "/" + selected["case_id"]
    item["spec_pin"] = put(root, control + "/spec.json", item["spec"])
    late["authored_inputs"][item["spec_pin"]["path"]] = item["spec_pin"]["sha256"]
    closure = selected["primary_inputs"] | late["authored_inputs"]
    review["source"]["inputs"] = [{"path": p, "sha256": sha, "role": "Synthetic exact source"}
                                  for p, sha in sorted(closure.items())]
    anchors.update(source_inputs=closure, review_sha256=module.digest(review))
    registration = item["registration"]
    registration.update(review_sha256=module.digest(review), anchors_sha256=module.digest(anchors))
    late.update(selector=data["selector_pin"], manifest=data["manifest_pin"])
    for name, value in (("review", review), ("anchors", anchors), ("registration", registration)):
        late[name] = put(root, control + "/" + name + ".json", value)
        late[name + "_sha256"] = module.digest(value)
    item["late_pin"] = put(root, control + "/binding.json", late)
    data["config"]["cases"][index] = {
        "case_id": selected["case_id"], "case_binding": item["late_pin"],
        "authored_spec": item["spec_pin"],
    }
    data["config_pin"] = put(root, CONFIG, data["config"])


def repin_config(data):
    data["config_pin"] = put(data["root"], CONFIG, data["config"])


def arguments(data):
    return {key: data[key] for key in ("selector_pin", "manifest_pin", "config_pin")}


def validate(data):
    return data["module"].validate_v4(data["root"], **arguments(data))


def seal(data):
    return data["module"].seal_v4(data["root"], output=OUTPUT, **arguments(data))


@pytest.fixture
def ten_cases(base_package, seal_module):
    """Extend the real unit229 case to ten complete synthetic bound reviews.

    The first case retains real fact, role, category, paper and context replay.
    Nine additional original synthetic packets receive honest unresolved model
    values, real literal/context links and exact packet fidelity. No validator
    is mocked and neither production helper issues these test-only bindings.
    """
    original = base_package
    root, module = original["root"], seal_module
    (root / ".gitignore").write_text(".temp/\n")
    (root / HELPER).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(module.__file__), root / HELPER)
    selector = deepcopy(original["selector"])
    freeze_config = json.loads((root / "freeze-config.json").read_bytes())
    freeze_config["files"].append({"path": HELPER, "role": "proof_adapter"})
    cohort = json.loads((root / module.rounds.COHORT).read_bytes())
    originals = {item["case_id"]: item for item in cohort["cases"]}
    # Unit229 froze nine packet-only scaffolds. Give each the same explicit
    # synthetic original-record shape as its real-v4 first case BEFORE the
    # complete seal fixture's freeze; keep every original edge/cohort identity.
    records = json.loads((root / "source.json").read_bytes())["records"]
    assert records
    for selected in selector["cases"][1:]:
        old_packet = json.loads((root / selected["packet"]["path"]).read_bytes())
        source_path = old_packet["inputs"]["source"]["path"]
        source_data = json.loads((root / source_path).read_bytes())
        assert source_data["records"] == []
        source_data["records"] = deepcopy(records)
        source_pin = put(root, source_path, source_data)
        packet = foundation_case.build_packet(
            source_data["edge"], source_data, occurrence_input=source_pin,
            source_input=source_pin, root=root)
        assert packet["occurrence_id"] == originals[selected["case_id"]]["occurrence_id"]
        module.rounds.packet_scope(packet, originals[selected["case_id"]])
        packet_pin = put(root, selected["packet"]["path"], packet)
        selected["packet"] = packet_pin
        selected["primary_inputs"].update(
            {pin["path"]: pin["sha256"] for pin in (source_pin, packet_pin)})
    data = {"root": root, "module": module, "selector": selector,
            "case_data": [], "config": {
                "schema": module.V4_CONFIG, "review_profile": module.binding.local.adapter.PROFILE,
                "reviewer_slot": "reviewer-a", "cases": [None] * 10,
            }}
    original_catalog = json.loads((root / original["sidecar"]["inspection_catalog"]["path"]).read_bytes())
    for index, selected in enumerate(selector["cases"]):
        cid, packet_pin = selected["case_id"], selected["packet"]
        control, oid = NAMESPACE + "/" + cid, selected["occurrence_id"]
        review, sidecar = deepcopy(original["review"]), deepcopy(original["sidecar"])
        anchors, registration = deepcopy(original["anchors"]), deepcopy(original["registration"])
        catalog = deepcopy(original_catalog)
        if index:
            sidecar["proofs"] = [p for p in sidecar["proofs"] if p["kind"] in {"packet", "jats"}]
            source = next(p for p in sidecar["proofs"] if p["kind"] == "packet")
            source.update(input=packet_pin, reference=packet_pin["path"])
            review["evidence"] = [e for e in review["evidence"]
                                  if e["evidence_id"] in {"source", "paper", "annotation"}]
            next(e for e in review["evidence"] if e["evidence_id"] == "source").update(
                reference=packet_pin["path"], snapshot_sha256=packet_pin["sha256"])
            for assessment in review["assessments"]:
                dims = {d["name"]: d for d in assessment["dimensions"]}
                axis = dims["axis"]["value"]
                if axis in {"relation", "subject_node", "object_node"}:
                    dims["category"]["value"] = "UNRESOLVED"
                    assessment["outcome"] = module.rounds.CATEGORIES[axis]["UNRESOLVED"]
                ids = ["paper", "annotation"] if axis in {"claim", "literature"} else (
                    ["source"] if axis == "source_fidelity" else [])
                assessment["evidence_ids"] = ids
                for dimension in assessment["dimensions"]:
                    dimension["evidence_ids"] = list(ids)
            shared_paths = {p["input"]["path"] for p in sidecar["proofs"] if p["kind"] != "packet"}
            shared_paths.update(e["input"]["path"] for e in catalog["entries"])
            shared_paths.update(e["inspection"]["source_review"]["path"] for e in catalog["entries"])
            selected["primary_inputs"].update({p: original["selector"]["cases"][0]["primary_inputs"][p]
                                                for p in shared_paths})
            selected["context_classifications"] = deepcopy(selector["cases"][0]["context_classifications"])
            selected["paper_exclusions"] = deepcopy(selector["cases"][0]["paper_exclusions"])
            freeze_config["cases"][index]["evidence_ids"].extend(["paper", "annotation"])
        review["review_id"] = "20000101T000000Z-" + cid
        review["targets"][0].update(target_id=oid, path=packet_pin["path"], selector="occurrence_id=" + oid)
        review["scope"]["reviewed_target_ids"] = [oid]
        for row in [*review["assessments"], *review["checks"], *review["findings"]]:
            if "target_ids" in row:
                row["target_ids"] = [oid]
        catalog["occurrence_id"] = sidecar["occurrence_id"] = oid
        catalog_pin = put(root, control + "/inspection-catalog.json", catalog)
        sidecar["inspection_catalog"] = catalog_pin
        proof_pin = put(root, control + "/proofs.json", sidecar)
        anchors.update(packet=packet_pin, proofs=proof_pin)
        anchors["inspection"]["catalog"] = catalog_pin
        if index:
            anchors["evidence"] = {p["evidence_id"]: {"kind": p["kind"], "input": p["input"]}
                                   for p in sidecar["proofs"]}
        late = deepcopy(original["binding"])
        late.update(case_id=cid, packet=packet_pin, proofs=proof_pin,
                    authored_inputs={p["path"]: p["sha256"] for p in (catalog_pin, proof_pin)})
        spec = {
            "case_id": cid, "review_profile": module.binding.local.adapter.PROFILE,
            "reviewer_slot": "reviewer-a", "assessment_representation": "canonical",
            "assertion_scope": catalog["assertion_scope"],
            "reviewer_identity": {key: late["reviewer"][key]
                                  for key in (*module.IDENTITY_KEYS, "historical_exposure")},
            "review": {key: deepcopy(value) for key, value in review.items()
                       if key not in {"source", "targets", "assessments", "evidence", "kind", "repository", "skill"}},
            "assessments": deepcopy(review["assessments"]),
            "ownership_note": "Synthetic canonical fixture only",
            "accessed_at": "2000-01-01T00:00:00Z", "proofs": [],
            "structured_proofs": [], "inspection_entries": deepcopy(catalog["entries"]),
            "authored_inputs": {},
        }
        data["case_data"].append({"review": review, "sidecar": sidecar, "anchors": anchors,
                                   "registration": registration, "late": late, "spec": spec})
    data["selector_pin"] = put(root, foundation_case.SELECTOR, selector)
    freeze_config_path = ".temp/package/seal-freeze-config.json"
    put(root, freeze_config_path, freeze_config)
    module.rounds.freeze(root, freeze_config_path, MANIFEST)
    data["manifest"] = json.loads((root / MANIFEST).read_bytes())
    data["manifest_pin"] = foundation_case.v2case.pin(root, MANIFEST)
    data["config"].update(selector=data["selector_pin"], manifest=data["manifest_pin"])
    for index in range(10):
        write_case(data, index)
    return data


def test_complete_ten_seal_and_check_preserve_values_and_typed_context(ten_cases):
    data, module = ten_cases, ten_cases["module"]
    before = [deepcopy(item["review"]) for item in data["case_data"]]
    sealed = seal(data)
    assert sealed["status"] == "V4_INITIAL_SEALED_NOT_ADMITTED"
    assert sealed["cases"] == 10 and sealed["authored_axes"] == 60
    checked = module.check_v4(data["root"], seal_pin=sealed["seal"])
    assert checked["status"] == "V4_INITIAL_SEAL_CHECKED_NOT_ADMITTED"
    assert checked["native_admission"] is checked["scientific_approval"] is False
    assert checked["calibration_credit"] == checked["production_credit"] == 0
    document = json.loads((data["root"] / sealed["seal"]["path"]).read_bytes())
    matrix = json.loads((data["root"] / document["matrix"]["path"]).read_bytes())
    for original, saved, projected in zip(before, document["validations"], matrix["cases"], strict=True):
        assert json.loads((data["root"] / saved["review"]["path"]).read_bytes()) == original
        mapping = saved["result"]["evidence_mapping"]
        assert mapping["annotation"]["representation"] == "inspection_context"
        assert mapping["annotation"]["proof_verified"] is False
        assert mapping["annotation"]["eligibility"] == "none"
        assert set(mapping) == {e["evidence_id"] for e in original["evidence"]}
        for assessment, axis in zip(original["assessments"], projected["assessments"], strict=True):
            dims = {d["name"]: d["value"] for d in assessment["dimensions"]}
            assert axis["rationale"] == assessment["summary"]
            assert all(axis[key] == dims[key] for key in ("axis", "category", "scope"))
            assert axis["dimensions"] == {k: v for k, v in dims.items() if k not in {"axis", "category", "scope"}}
    first = document["validations"][0]["result"]["validation"]
    assert first["verified_role_definition_replays"] == first["verified_category_definition_replays"] == 1
    assert not (data["root"] / OUTPUT / "matrix.json.receipt.json").exists()
    with pytest.raises(ValueError, match="Missing input"):
        module.rounds.sealed_matrix(data["root"], MANIFEST, OUTPUT + "/matrix.json")
    assert not (data["root"] / module.binding.local.shared.REPORT_ROOT).exists()


@pytest.mark.parametrize("field", ["selector_pin", "manifest_pin", "config_pin"])
def test_wrong_external_pin_refuses(ten_cases, field):
    args = arguments(ten_cases)
    args[field] = {**args[field], "sha256": "0" * 64}
    with pytest.raises(ValueError, match="Raw input pin differs"):
        ten_cases["module"].validate_v4(ten_cases["root"], **args)


@pytest.mark.parametrize("damage", ["missing_case", "duplicate_case", "extra_config", "extra_entry", "profile"])
def test_incomplete_or_unrecognized_config_never_seals(ten_cases, damage):
    config = ten_cases["config"]
    if damage == "missing_case":
        config["cases"].pop()
    elif damage == "duplicate_case":
        config["cases"][-1] = deepcopy(config["cases"][0])
    elif damage == "extra_config":
        config["approved"] = True
    elif damage == "extra_entry":
        config["cases"][0]["approved"] = True
    else:
        config["review_profile"] = "edgemech-occurrence-review/v1"
    repin_config(ten_cases)
    with pytest.raises(ValueError):
        seal(ten_cases)
    assert not (ten_cases["root"] / OUTPUT).exists()


@pytest.mark.parametrize("field", ["id", "model", "session_id", "historical_exposure", "case_id", "reviewer_slot", "review_profile"])
def test_declared_author_cannot_replace_actual_late_identity(ten_cases, field):
    item = ten_cases["case_data"][0]
    if field in item["spec"]["reviewer_identity"]:
        item["spec"]["reviewer_identity"][field] = "changed-declaration"
    else:
        item["spec"][field] = "changed-declaration"
    write_case(ten_cases, 0)
    with pytest.raises(ValueError, match="Authored spec identity/profile/case differs"):
        validate(ten_cases)


@pytest.mark.parametrize("field", ["session_id", "historical_exposure"])
def test_ten_cases_require_one_actual_session(ten_cases, field):
    item = ten_cases["case_data"][1]
    item["late"]["reviewer"][field] = item["spec"]["reviewer_identity"][field] = "another-session"
    write_case(ten_cases, 1)
    with pytest.raises(ValueError, match="actual reviewer/session differs"):
        validate(ten_cases)


@pytest.mark.parametrize("damage", ["spec_hash", "spec_outside", "repeated_review_id", "save"])
def test_unbound_spec_duplicate_identity_and_save_are_refused(ten_cases, damage):
    item = ten_cases["case_data"][0]
    if damage == "spec_hash":
        ten_cases["config"]["cases"][0]["authored_spec"]["sha256"] = "0" * 64
        repin_config(ten_cases)
    elif damage == "spec_outside":
        ten_cases["config"]["cases"][0]["authored_spec"] = put(ten_cases["root"], ".temp/other/spec.json", item["spec"])
        repin_config(ten_cases)
    elif damage == "repeated_review_id":
        ten_cases["case_data"][1]["review"]["review_id"] = item["review"]["review_id"]
        write_case(ten_cases, 1)
    else:
        item["registration"]["actions"] = ["validate", "save"]
        write_case(ten_cases, 0)
    with pytest.raises(ValueError):
        validate(ten_cases)


def test_v4_sidecar_never_uses_reviewer_session_field(ten_cases):
    item = ten_cases["case_data"][0]
    item["sidecar"]["reviewer"] = deepcopy(item["late"]["reviewer"])
    proof_pin = put(ten_cases["root"], item["late"]["proofs"]["path"], item["sidecar"])
    item["late"]["proofs"] = item["anchors"]["proofs"] = proof_pin
    item["late"]["authored_inputs"][proof_pin["path"]] = proof_pin["sha256"]
    write_case(ten_cases, 0)
    with pytest.raises(ReviewError, match="closed v4 proof envelope"):
        validate(ten_cases)


@pytest.mark.parametrize("when", ["during_last_replay", "after_seal_document"])
def test_whole_round_rechecks_earlier_case_before_completion(ten_cases, monkeypatch, when):
    module, root = ten_cases["module"], ten_cases["root"]
    target = root / ten_cases["case_data"][0]["spec_pin"]["path"]

    def drift():
        target.write_bytes(target.read_bytes() + b"\n")

    if when == "during_last_replay":
        original = module.binding.local.adapter.validate_occurrence_review
        calls = []

        def replay_then_drift(*args, **kwargs):
            result = original(*args, **kwargs)
            calls.append(result)
            if len(calls) == 10:
                drift()
            return result

        monkeypatch.setattr(module.binding.local.adapter, "validate_occurrence_review", replay_then_drift)
    else:
        original_write = module.rounds.write

        def write_then_drift(root, path, *args, **kwargs):
            result = original_write(root, path, *args, **kwargs)
            if path.endswith("initial-v4-seal.json"):
                drift()
            return result

        monkeypatch.setattr(module.rounds, "write", write_then_drift)
    with pytest.raises(ValueError, match="Raw input pin differs"):
        seal(ten_cases)
    assert not (root / OUTPUT / "matrix.v4-receipt.json").exists()


@pytest.mark.parametrize("target", ["matrix", "seal", "receipt", "source", "spec"])
def test_postseal_drift_is_refused(ten_cases, target):
    result = seal(ten_cases)
    paths = {"matrix": result["matrix"]["path"], "seal": result["seal"]["path"],
             "receipt": result["receipt"]["path"], "source": "paper.xml",
             "spec": ten_cases["case_data"][0]["spec_pin"]["path"]}
    p = ten_cases["root"] / paths[target]
    p.chmod(0o600)
    if target == "receipt":
        value = json.loads(p.read_bytes())
        value["scope"] = "changed-completion-scope"
        p.write_bytes(foundation_case.v2case.encode(value))
    else:
        p.write_bytes(p.read_bytes() + b" ")
    with pytest.raises(ValueError):
        ten_cases["module"].check_v4(ten_cases["root"], seal_pin=result["seal"])


def test_existing_or_incomplete_output_is_never_reused(ten_cases):
    output = ten_cases["root"] / OUTPUT
    output.mkdir(parents=True)
    (output / "partial").write_text("preserve")
    with pytest.raises(ValueError, match="already exists"):
        seal(ten_cases)
    assert (output / "partial").read_text() == "preserve"


@pytest.mark.parametrize("damage", [
    "title", "summary", "limitations", "assessment_summary", "dimension_definition",
    "dimension_context_link", "reserved_metadata", "missing_metadata", "extra_metadata",
])
def test_stale_authored_values_refused_after_coherent_repin(ten_cases, damage):
    """The changed review still has valid source/proof pins; its spec is stale."""
    item = ten_cases["case_data"][0]
    if damage in {"title", "summary"}:
        item["review"][damage] = "Changed valid canonical wording"
    elif damage == "limitations":
        item["review"]["limitations"] = ["Changed retained limitation"]
    elif damage == "assessment_summary":
        item["review"]["assessments"][0]["summary"] = "Changed authored assessment rationale"
    elif damage == "dimension_definition":
        item["review"]["assessments"][0]["dimensions"][0]["definition"] = "Changed dimension explanation"
    elif damage == "dimension_context_link":
        assessment = next(a for a in item["review"]["assessments"] if a["topic"] == "claim")
        dimension = next(d for d in assessment["dimensions"] if "annotation" in d["evidence_ids"])
        dimension["evidence_ids"] = [eid for eid in dimension["evidence_ids"] if eid != "annotation"]
        catalog_path = item["sidecar"]["inspection_catalog"]["path"]
        catalog = json.loads((ten_cases["root"] / catalog_path).read_bytes())
        annotation = next(e for e in catalog["entries"] if e["evidence_id"] == "annotation")
        annotation["dimensions"]["claim"].remove(dimension["name"])
        catalog_pin = put(ten_cases["root"], catalog_path, catalog)
        item["sidecar"]["inspection_catalog"] = item["anchors"]["inspection"]["catalog"] = catalog_pin
        proof_pin = put(ten_cases["root"], item["late"]["proofs"]["path"], item["sidecar"])
        item["late"]["proofs"] = item["anchors"]["proofs"] = proof_pin
        item["late"]["authored_inputs"].update({p["path"]: p["sha256"] for p in (catalog_pin, proof_pin)})
    elif damage == "reserved_metadata":
        item["spec"]["review"]["evidence"] = []
    elif damage == "missing_metadata":
        item["spec"]["review"].pop("limitations")
    else:
        item["spec"]["review"]["new_unbound_metadata"] = "extra"
    write_case(ten_cases, 0)
    with pytest.raises(ValueError, match="Authored spec contains derived|Authored canonical assessments or metadata differ"):
        validate(ten_cases)


def test_legacy_seal_and_check_remain_real_and_unchanged(seal_module, legacy_round, monkeypatch):
    root, _, _ = legacy_round
    monkeypatch.setattr(seal_module, "rounds", legacy_seal_tests.SEAL.rounds)
    result = seal_module.seal(root, "manifest-2.json", "authored.json", ".temp/legacy-seal")
    assert result["status"] == "passed" and result["cases"] == 10 and result["authored_axes"] == 60
    assert result["canonical_persistence_checked"] is False
    assert (root / ".temp/legacy-seal/matrix.json.receipt.json").is_file()
    assert not (root / ".temp/legacy-seal/matrix.v4-receipt.json").exists()
    assert seal_module.check(root, ".temp/legacy-seal/initial-seal.json") == result
