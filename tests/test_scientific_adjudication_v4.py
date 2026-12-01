"""Synthetic fixed-stage adjudication with real v4 replay; no canonical SAVE.

2026-12-01, issues220/228/267. Private draft: execution requires the separately
reviewed candidate modules together. Test-only source overrides support exact
fresh-process guard contrasts and freeze the actually imported bytes.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents
            if (p / "src/edgemech").is_dir() and (p / "tests").is_dir())
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts/adhoc"))
import test_calibration_round_v4 as comparison_cases  # noqa: E402
import test_round03_initial_seal_v4 as seal_cases  # noqa: E402

STAGE = ".temp/package/adjudication-execution.json"
NS = ".temp/adjudicator"
CONTEXT = NS + "/context.json"
CONFIG = NS + "/final-config.json"
case, mixed = seal_cases.case, seal_cases.mixed
categorical, inspected = seal_cases.categorical, seal_cases.inspected
base_package, ten_cases = seal_cases.base_package, seal_cases.ten_cases
seal_module = seal_cases.seal_module
comparison_module = comparison_cases.comparison_module
put = seal_cases.put


def load_candidate(name, variable):
    adjacent = Path(__file__).with_name(name + ".py")
    path = Path(os.environ.get(variable, str(adjacent if adjacent.is_file()
                                            else ROOT / "scripts/adhoc" / (name + ".py"))))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def binding_module(monkeypatch):
    module = load_candidate("scientific_review_binding_20261201", "EDGEMECH_BINDING_TEST_HELPER")
    monkeypatch.setitem(sys.modules, "scientific_review_binding_20261201", module)
    return module


@pytest.fixture
def author_module(binding_module, monkeypatch):
    module = load_candidate("author_m5_review_data_20261116", "EDGEMECH_ADJUDICATION_AUTHOR_TEST_HELPER")
    monkeypatch.setitem(sys.modules, "author_m5_review_data_20261116", module)
    return module


@pytest.fixture
def adjudication_module(binding_module, seal_module, author_module, monkeypatch):
    monkeypatch.setitem(sys.modules, "seal_m5_round03_initial_20261116", seal_module)
    module = load_candidate("scientific_adjudication_v4_20261201", "EDGEMECH_ADJUDICATION_TEST_HELPER")
    monkeypatch.setitem(sys.modules, "scientific_adjudication_v4_20261201", module)
    return module


def write_final(data, index):
    item, root, module = data["cases"][index], data["root"], data["module"]
    late, review, anchors = item["late"], item["review"], item["anchors"]
    cid = late["case_id"]
    selected = next(c for c in data["initial_selector"]["cases"] if c["case_id"] == cid)
    prefix = NS + "/" + cid
    catalog_pin = put(root, prefix + "/inspection-catalog.json", item["catalog"])
    item["sidecar"]["inspection_catalog"] = anchors["inspection"]["catalog"] = catalog_pin
    proof_pin = put(root, prefix + "/proofs.json", item["sidecar"])
    late["proofs"] = anchors["proofs"] = proof_pin
    spec_pin = put(root, prefix + "/spec.json", item["spec"])
    late["authored_inputs"] = {p["path"]: p["sha256"] for p in (catalog_pin, proof_pin, spec_pin)}
    closure = selected["primary_inputs"] | late["authored_inputs"]
    review["source"]["inputs"] = [{"path": path, "sha256": sha, "role": "Synthetic final input"}
                                   for path, sha in sorted(closure.items())]
    anchors.update(source_inputs=closure, review_sha256=module.binding.digest(review))
    item["registration"].update(root=str(root), review_sha256=module.binding.digest(review),
                                 anchors_sha256=module.binding.digest(anchors))
    late.update(schema=module.CASE_SCHEMA, selector=data["selector_pin"],
                manifest=data["manifest_pin"], stage_context=data["context_pin"])
    for key in ("review", "anchors", "registration"):
        late[key] = put(root, prefix + "/" + key + ".json", item[key])
        late[key + "_sha256"] = module.binding.digest(item[key])
    entry = {"case_id": cid, "case_binding": put(root, prefix + "/binding.json", late),
             "authored_spec": spec_pin}
    data["config"]["cases"][index] = entry
    data["config_pin"] = put(root, CONFIG, data["config"])
    return entry


def authored_evidence(item, manifest, case):
    evidence = {e["evidence_id"]: e for e in item["review"]["evidence"]}
    literals, structured = [], []
    for proof in item["sidecar"]["proofs"]:
        ev = evidence[proof["evidence_id"]]
        if proof["kind"] in {"packet", "authority", "jats", "europepmc_abstract"}:
            row = next(r for r in manifest["files"] if r["path"] == proof["input"]["path"])
            choices = set(row["evidence_ids"]) & set(case["evidence_ids"])
            mid = proof["evidence_id"] if proof["evidence_id"] in choices else next(iter(choices))
            value = {k: deepcopy(v) for k, v in proof.items()
                     if k not in {"input", "text_sha256", "start", "end", "extractor"}}
            value.update(manifest_evidence_id=mid, summary=ev["summary"], locator="synthetic source")
            if "quote" in ev:
                value["quote"] = ev["quote"]
            literals.append(value)
        else:
            structured.append({"proof": deepcopy(proof), "canonical_evidence": deepcopy(ev)})
    return literals, structured


@pytest.fixture
def final_cases(ten_cases, comparison_module, adjudication_module, author_module,
                monkeypatch, request):
    left, module = ten_cases, adjudication_module
    root = left["root"]
    final_root = root.parent / "adjudication-input"
    freeze = json.loads((root / ".temp/package/seal-freeze-config.json").read_bytes())
    for path, source in ((module.HELPER, Path(module.__file__)),
                         (author_module.AUTHOR_HELPER, Path(author_module.__file__))):
        put(root, path, source.read_bytes())
        if not any(row["path"] == path for row in freeze["files"]):
            freeze["files"].append({"path": path, "role": "proof_adapter"})
    # Declare the final stage BEFORE the original A/B freeze and authored seals.
    stage = {"schema": module.SCHEMA, "review_profile": module.binding.local.adapter.PROFILE,
             "initial_selector": left["selector_pin"],
             "adjudicator": {"workdir": str(final_root), "namespace": NS},
             "runtime": module.runtime_manifest(),
             "runtime_sha256": module.binding.digest(module.runtime_manifest())}
    stage_pin = put(root, STAGE, stage)
    freeze["files"].append({"path": STAGE, "role": "proof_adapter"})
    for proof in left["case_data"][0]["sidecar"]["proofs"]:
        if proof["kind"] == "authority":
            next(row for row in freeze["files"] if row["path"] == proof["input"]["path"])["version"] = proof["version"]
    put(root, ".temp/package/seal-freeze-config.json", freeze)
    parents = comparison_cases.two_originals.__wrapped__(
        left, comparison_module, monkeypatch, request)
    shutil.copytree(root, final_root)
    comparison = comparison_module.compare_v4(final_root, manifest_pin=parents["manifest_pin"],
                                               reviewers=parents["reviewers"])
    comparison_pin = put(final_root, NS + "/original-comparison.json", comparison)
    context = {"schema": module.CONTEXT, "manifest": parents["manifest_pin"],
               "initial_selector": left["selector_pin"], "adjudication_selector": stage_pin,
               "initial_seals": deepcopy(parents["reviewers"]), "comparison": comparison_pin}
    context_pin = put(final_root, CONTEXT, context)
    data = {"root": final_root, "module": module, "author": author_module,
            "parents": parents, "stage": stage, "selector_pin": stage_pin,
            "initial_selector": left["selector"], "manifest_pin": parents["manifest_pin"],
            "context": context, "context_pin": context_pin, "cases": [], "config": {
                "schema": module.CONFIG, "review_profile": module.binding.local.adapter.PROFILE,
                "selector": stage_pin, "manifest": parents["manifest_pin"],
                "stage_context": context_pin, "audit": None, "cases": [None] * 10}}
    left_doc, _, _ = parents["sealer"]._v4_outputs(root, parents["reviewers"]["reviewer-a"]["seal"])
    mappings = {v["case_id"]: v["result"]["evidence_mapping"] for v in left_doc["validations"]}
    final_projection = []
    for index, old in enumerate(left["case_data"]):
        item = comparison_cases.relocated(old, seal_cases.NAMESPACE, NS)
        item["catalog"] = json.loads((root / old["sidecar"]["inspection_catalog"]["path"]).read_bytes())
        cid = item["late"]["case_id"]
        item["late"]["reviewer"].update(slot="adjudicator", id="Synthetic adjudicator",
                                           session_id="synthetic-final-session", namespace=NS)
        item["review"]["review_id"] = "20000101T000000Z-final-" + cid
        item["review"]["reviewer"]["identity"] = "Synthetic adjudicator"
        spec = item["spec"]
        spec.update(reviewer_slot="adjudicator", stage_context=context_pin,
                    reviewer_identity={k: item["late"]["reviewer"][k]
                                       for k in (*module.initial.IDENTITY_KEYS, "historical_exposure")},
                    review={k: deepcopy(v) for k, v in item["review"].items() if k not in module.DERIVED})
        case = next(c for c in left["manifest"]["cases"] if c["case_id"] == cid)
        spec["proofs"], spec["structured_proofs"] = authored_evidence(item, left["manifest"], case)
        spec["inspection_entries"] = deepcopy(item["catalog"]["entries"])
        data["cases"].append(item)
        final_projection.append(module.initial._v4_project(item["review"], mappings[cid], case))
    audit = {"final_cases": sorted(final_projection, key=lambda c: c["case_id"]),
             "limitation": "Synthetic correspondence only, no semantic audit approval"}
    data["config"]["audit"] = put(final_root, NS + "/audit.json", audit)
    for index in range(10):
        write_final(data, index)
    return data


def run(data, **changes):
    kwargs = {key: data[key] for key in ("selector_pin", "manifest_pin", "context_pin", "config_pin")}
    kwargs.update(changes)
    return data["module"].validate_final_v4(data["root"], **kwargs)


def test_complete_ten_replays_originals_once_and_retains_sixty_values(final_cases, monkeypatch):
    data, calls = final_cases, []
    original = data["module"].initial.check_v4

    def counted(root, *, seal_pin):
        calls.append((str(root), deepcopy(seal_pin)))
        return original(root, seal_pin=seal_pin)

    monkeypatch.setattr(data["module"].initial, "check_v4", counted)
    result = run(data)
    assert len(calls) == 2
    assert len(result["matrix"]["cases"]) == 10
    assert sum(len(c["assessments"]) for c in result["matrix"]["cases"]) == 60
    for item, saved in zip(data["cases"], result["validations"], strict=True):
        review = json.loads((data["root"] / saved["review"]["path"]).read_bytes())
        assert review["assessments"] == item["spec"]["assessments"]
        mapping = saved["result"]["evidence_mapping"]
        assert mapping["annotation"]["representation"] == "inspection_context"
        assert mapping["annotation"]["proof_verified"] is False
        assert mapping["annotation"]["eligibility"] == "none"
    assert result["native_admission"] is result["scientific_approval"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    assert result["canonical_persistence"] == "not_attempted"


def test_pending_author_then_separately_bound_real_case(final_cases):
    data, module = final_cases, final_cases["module"]
    before = deepcopy(data["cases"][0]["spec"])
    receipt = data["author"].assemble_adjudication_v4(
        data["root"], selector_pin=data["selector_pin"], manifest_pin=data["manifest_pin"],
        context_pin=data["context_pin"], spec_pin=data["config"]["cases"][0]["authored_spec"],
        output=NS + "/pending-output")
    assert receipt["status"] == "draft_pending_external_binding"
    assert receipt["reviewer_slot"] == "adjudicator" and receipt["stage_context"] == data["context_pin"]
    assert receipt["whole_native_validation_calls"] == 0
    assert receipt["native_admission"] is receipt["scientific_approval"] is False
    review = json.loads((data["root"] / receipt["review"]["path"]).read_bytes())
    assert review["assessments"] == before["assessments"]
    assert {p.name for p in (data["root"] / NS / "pending-output").iterdir()} == {
        "review.json", "proofs.json", "inspection-catalog.json", "draft-receipt.json"}
    # A separate synthetic caller, not the author, supplies actual expected
    # whole-review/anchors/registration pins for the newly constructed draft.
    item = deepcopy(data["cases"][0])
    late, anchors, registration = item["late"], item["anchors"], item["registration"]
    late.update(review=receipt["review"], proofs=receipt["proofs"],
                authored_inputs=receipt["authored_inputs"])
    anchors.update(proofs=receipt["proofs"], source_inputs=receipt["source_inputs"],
                   review_sha256=module.binding.digest(review))
    anchors["inspection"]["catalog"] = receipt["inspection_catalog"]
    registration.update(review_sha256=module.binding.digest(review),
                         anchors_sha256=module.binding.digest(anchors))
    for key, value in (("review", review), ("anchors", anchors), ("registration", registration)):
        late[key] = put(data["root"], NS + "/pending-caller/" + key + ".json", value)
        late[key + "_sha256"] = module.binding.digest(value)
    late_pin = put(data["root"], NS + "/pending-caller/binding.json", late)
    actual = module.validate_adjudication_v4(
        data["root"], selector_pin=data["selector_pin"], manifest_pin=data["manifest_pin"],
        context_pin=data["context_pin"], case_binding_pin=late_pin)
    assert actual["status"] == "ADJUDICATION_BINDING_REPLAYED_NOT_ADMITTED"
    assert actual["scientific_approval"] is False and actual["canonical_persistence"] == "not_attempted"
    assert json.loads((data["root"] / late["review"]["path"]).read_bytes())["assessments"] == before["assessments"]
    with pytest.raises(ValueError, match="late case binding|execution selector"):
        module.binding.validate(data["root"], selector_pin=data["selector_pin"],
                                 manifest_pin=data["manifest_pin"],
                                 case_binding_pin=data["config"]["cases"][0]["case_binding"])


@pytest.mark.parametrize("pin", ["selector_pin", "manifest_pin", "context_pin", "config_pin"])
def test_wrong_external_pins_refuse(final_cases, pin):
    value = {**final_cases[pin], "sha256": "0" * 64}
    with pytest.raises(ValueError, match="Raw input pin"):
        run(final_cases, **{pin: value})


@pytest.mark.parametrize("field", ["slot", "id", "session_id", "model", "save"])
def test_stage_identity_and_validation_only_are_closed(final_cases, field):
    data, item = final_cases, final_cases["cases"][0]
    if field == "save":
        item["registration"]["actions"] = ["save"]
    elif field == "slot":
        item["late"]["reviewer"][field] = item["spec"]["reviewer_slot"] = "reviewer-a"
    else:
        value = {"id": "Synthetic A", "session_id": "synthetic-session", "model": "unknown"}[field]
        item["late"]["reviewer"][field] = item["spec"]["reviewer_identity"][field] = value
        if field == "id":
            item["review"]["reviewer"]["identity"] = item["spec"]["review"]["reviewer"]["identity"] = value
        if field == "model":
            item["review"]["reviewer"]["model"] = item["spec"]["review"]["reviewer"]["model"] = value
    write_final(data, 0)
    with pytest.raises(ValueError, match="adjudicator|Adjudicator|validation only"):
        run(data)


@pytest.mark.parametrize("change", ["missing", "duplicate", "metadata", "assessment", "audit"])
def test_complete_ten_and_exact_author_correspondence(final_cases, change):
    data = final_cases
    if change == "missing":
        data["config"]["cases"].pop()
    elif change == "duplicate":
        data["config"]["cases"][1] = deepcopy(data["config"]["cases"][0])
    elif change in {"metadata", "assessment"}:
        spec = data["cases"][0]["spec"]
        if change == "metadata":
            spec["review"]["summary"] += " Stale authored metadata."
        else:
            spec["assessments"][0]["summary"] += " Stale authored rationale."
        write_final(data, 0)
    else:
        audit = json.loads((data["root"] / data["config"]["audit"]["path"]).read_bytes())
        audit["final_cases"][0]["assessments"][0]["rationale"] += " Not the actual draft."
        data["config"]["audit"] = put(data["root"], NS + "/different-audit.json", audit)
    data["config_pin"] = put(data["root"], CONFIG, data["config"])
    with pytest.raises(ValueError, match="ten|cohort|authored|audit"):
        run(data)


def test_coherently_rebound_original_session_is_not_an_adjudicator(final_cases):
    data = final_cases
    original_session = data["parents"]["left"]["case_data"][0]["late"]["reviewer"]["session_id"]
    for index, item in enumerate(data["cases"]):
        item["late"]["reviewer"]["session_id"] = original_session
        item["spec"]["reviewer_identity"]["session_id"] = original_session
        write_final(data, index)
    with pytest.raises(ValueError, match="reuses an original identity/session"):
        run(data)


@pytest.mark.parametrize("change", ["initial_selector", "comparison", "root"])
def test_original_context_cannot_be_rebound(final_cases, change):
    data, context = final_cases, deepcopy(final_cases["context"])
    if change == "initial_selector":
        context["initial_selector"] = data["selector_pin"]
    elif change == "comparison":
        value = json.loads((data["root"] / context["comparison"]["path"]).read_bytes())
        value["original_seals"][0]["original_saved_at"] = "2000-01-02T00:00:00+00:00"
        context["comparison"] = put(data["root"], NS + "/changed-comparison.json", value)
    else:
        context["initial_seals"]["reviewer-a"]["root"] = str(data["root"])
    pin = put(data["root"], NS + "/changed-context.json", context)
    with pytest.raises(ValueError, match="context|Original|comparison"):
        run(data, context_pin=pin)


@pytest.mark.parametrize("target", ["original", "final", "git"])
def test_post_replay_rechecks_both_unions_and_final_identity(final_cases, monkeypatch, target):
    data, module = final_cases, final_cases["module"]
    original, count = module.binding.local.adapter.validate_occurrence_review, 0

    def replay_then_change(root, *args, **kwargs):
        nonlocal count
        result = original(root, *args, **kwargs)
        if Path(root) == data["root"]:
            count += 1
            if count == 10:
                if target == "git":
                    import subprocess
                    subprocess.run(["git", "remote", "set-url", "origin", "https://example.invalid/drift"],
                                   cwd=root, check=True, capture_output=True)
                else:
                    changed = data["parents"]["root"] if target == "original" else data["root"]
                    path = changed / "source.json"
                    path.write_bytes(path.read_bytes() + b"\n")
        return result

    monkeypatch.setattr(module.binding.local.adapter, "validate_occurrence_review", replay_then_change)
    with pytest.raises((ValueError, seal_cases.foundation_case.ReviewError)):
        run(data)
    assert count == 10


def test_final_receipt_is_distinct_and_check_preserves_original_times(final_cases):
    data, module = final_cases, final_cases["module"]
    originals = {slot: (Path(ref["root"]) / ref["seal"]["path"]).read_bytes()
                 for slot, ref in data["parents"]["reviewers"].items()}
    pins = {key: data[key] for key in ("selector_pin", "manifest_pin", "context_pin", "config_pin")}
    sealed = module.seal_final_v4(data["root"], output=NS + "/final-seal", **pins)
    checked = module.check_final_v4(data["root"], seal_pin=sealed["seal"])
    assert checked["status"] == "FINAL_V4_DRAFT_SEAL_CHECKED_NOT_ADMITTED"
    assert checked["cases"] == 10 and checked["authored_axes"] == 60
    with pytest.raises(ValueError, match="closed|initial seal"):
        module.initial.check_v4(data["root"], seal_pin=sealed["seal"])
    for slot, ref in data["parents"]["reviewers"].items():
        assert (Path(ref["root"]) / ref["seal"]["path"]).read_bytes() == originals[slot]
