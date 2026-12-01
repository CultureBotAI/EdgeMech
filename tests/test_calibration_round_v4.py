"""Real synthetic complete-ten v4 comparisons; no scientific reviewer inputs."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "src/edgemech").is_dir() and (parent / "tests").is_dir())
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts/adhoc"))
import test_round03_initial_seal_v4 as seal_cases  # noqa: E402

HELPER = "scripts/adhoc/calibration_round_20261116.py"
MANIFEST = ".temp/package/compare-manifest.json"
case, mixed = seal_cases.case, seal_cases.mixed
categorical, inspected = seal_cases.categorical, seal_cases.inspected
binding_module, base_package = seal_cases.binding_module, seal_cases.base_package
seal_module, ten_cases = seal_cases.seal_module, seal_cases.ten_cases
put = seal_cases.put


@pytest.fixture
def comparison_module():
    adjacent = Path(__file__).with_name(Path(HELPER).name)
    default = adjacent if adjacent.is_file() else ROOT / HELPER
    source = Path(os.environ.get("EDGEMECH_COMPARE_TEST_HELPER", str(default)))
    spec = importlib.util.spec_from_file_location("synthetic_v4_comparison", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def relocated(value, before, after):
    """Move only synthetic authored paths to the other declared namespace."""
    if isinstance(value, str):
        return after + value[len(before):] if value.startswith(before + "/") else value
    if isinstance(value, list):
        return [relocated(item, before, after) for item in value]
    if isinstance(value, dict):
        return {relocated(key, before, after): relocated(item, before, after)
                for key, item in value.items()}
    return deepcopy(value)


def write_b_case(data, index):
    item, root = data["case_data"][index], data["root"]
    module = data["module"].binding
    selected = data["selector"]["cases"][index]
    control = data["selector"]["reviewers"]["reviewer-b"]["namespace"] + "/" + selected["case_id"]
    late, review, anchors = item["late"], item["review"], item["anchors"]
    catalog_pin = put(root, item["sidecar"]["inspection_catalog"]["path"], item["catalog"])
    item["sidecar"]["inspection_catalog"] = anchors["inspection"]["catalog"] = catalog_pin
    proof_pin = put(root, late["proofs"]["path"], item["sidecar"])
    late["proofs"] = anchors["proofs"] = proof_pin
    spec_pin = put(root, control + "/spec.json", item["spec"])
    late["authored_inputs"] = {pin["path"]: pin["sha256"]
                               for pin in (catalog_pin, proof_pin, spec_pin)}
    closure = selected["primary_inputs"] | late["authored_inputs"]
    review["source"]["inputs"] = [{"path": path, "sha256": sha, "role": "Synthetic exact source"}
                                  for path, sha in sorted(closure.items())]
    anchors.update(source_inputs=closure, review_sha256=module.digest(review))
    item["registration"].update(root=str(root), review_sha256=module.digest(review),
                                 anchors_sha256=module.digest(anchors))
    late.update(selector=data["selector_pin"], manifest=data["manifest_pin"])
    for name in ("review", "anchors", "registration"):
        late[name] = put(root, control + "/" + name + ".json", item[name])
        late[name + "_sha256"] = module.digest(item[name])
    data["config"]["cases"][index] = {
        "case_id": selected["case_id"], "case_binding": put(root, control + "/binding.json", late),
        "authored_spec": spec_pin,
    }
    data["config_pin"] = put(root, ".temp/reviewer-b/seal-config.json", data["config"])


@pytest.fixture
def two_originals(ten_cases, comparison_module, monkeypatch, request):
    """Two synthetic roots, same exact frozen manifest, real seals and replay.

    Only synthetic preregistration pins and applicable-case IDs are substituted;
    numerical thresholds and the real v4/foundation/seal implementations remain.
    No author-supplied identity is treated as process or blind independence proof.
    """
    left, module = ten_cases, comparison_module
    root, sealer = left["root"], left["module"]
    # The consumer selects the one fixed maintained sealer module. Use its real
    # imported implementation, not a validator stub or a return-value mock.
    monkeypatch.setitem(sys.modules, "seal_m5_round03_initial_20261116", sealer)
    protocol = json.loads((ROOT / module.PROTOCOL).read_bytes())
    original_thresholds = deepcopy(protocol["thresholds"])
    protocol["cohort_id"] = "synthetic-ten-case-comparison"
    protocol["experimental_literature"]["applicable_case_ids"] = [
        item["case_id"] for item in left["selector"]["cases"][:7]]
    put(root, module.PROTOCOL, protocol)
    pins = {path: seal_cases.foundation_case.v2case.pin(root, path)["sha256"]
            for path in (module.PROTOCOL, module.COHORT)}
    monkeypatch.setattr(module, "PINS", pins)
    monkeypatch.setattr(sealer.rounds, "PINS", pins)
    shutil.copyfile(Path(module.__file__), root / HELPER)
    config = json.loads((root / ".temp/package/seal-freeze-config.json").read_bytes())
    alternate_selector = None
    if getattr(request, "param", {}).get("second_selector"):
        alternate_selector = put(root, ".temp/package/alternate-execution.json", left["selector"])
        config["files"].append({"path": alternate_selector["path"], "role": "proof_adapter"})
    config_path = ".temp/package/compare-freeze-config.json"
    put(root, config_path, config)
    module.freeze(root, config_path, MANIFEST)
    left["manifest_pin"] = seal_cases.foundation_case.v2case.pin(root, MANIFEST)
    left["manifest"] = json.loads((root / MANIFEST).read_bytes())
    left["config"].update(manifest=left["manifest_pin"])
    for index in range(10):
        seal_cases.write_case(left, index)
    right_root = Path(left["selector"]["reviewers"]["reviewer-b"]["workdir"])
    assert not right_root.exists()
    shutil.copytree(root, right_root)
    right = {key: deepcopy(value) for key, value in left.items() if key not in {"module", "root"}}
    right.update(root=right_root, module=sealer)
    right["config"]["reviewer_slot"] = "reviewer-b"
    if alternate_selector is not None:
        right["selector_pin"] = alternate_selector
        right["config"]["selector"] = alternate_selector
    before = left["selector"]["reviewers"]["reviewer-a"]["namespace"]
    after = left["selector"]["reviewers"]["reviewer-b"]["namespace"]
    for index, old in enumerate(left["case_data"]):
        catalog = json.loads((root / old["sidecar"]["inspection_catalog"]["path"]).read_bytes())
        item = relocated(old, before, after)
        item["catalog"] = relocated(catalog, before, after)
        cid = right["selector"]["cases"][index]["case_id"]
        item["late"]["reviewer"].update(slot="reviewer-b", id="Synthetic B",
                                           session_id="synthetic-session-b", namespace=after)
        item["review"]["review_id"] = "20000101T000000Z-b-" + cid
        item["review"]["reviewer"]["identity"] = "Synthetic B"
        item["spec"]["reviewer_slot"] = "reviewer-b"
        item["spec"]["reviewer_identity"] = {
            key: item["late"]["reviewer"][key]
            for key in (*sealer.IDENTITY_KEYS, "historical_exposure")}
        item["spec"]["review"] = {
            key: deepcopy(value) for key, value in item["review"].items()
            if key not in {"source", "targets", "assessments", "evidence", "kind", "repository", "skill"}}
        right["case_data"][index] = item
        write_b_case(right, index)
    sealed = []
    for data, slot in ((left, "reviewer-a"), (right, "reviewer-b")):
        sealed.append(sealer.seal_v4(
            data["root"], selector_pin=data["selector_pin"], manifest_pin=data["manifest_pin"],
            config_pin=data["config_pin"], output=".temp/" + slot + "/comparison-seal"))
    assert (root / MANIFEST).read_bytes() == (right_root / MANIFEST).read_bytes()
    assert module.baseline(root)[0]["thresholds"] == original_thresholds
    return {"module": module, "sealer": sealer, "root": root, "left": left, "right": right,
            "protocol": protocol, "manifest_pin": left["manifest_pin"],
            "reviewers": {slot: {"root": str(data["root"]), "seal": result["seal"]}
                          for slot, data, result in zip(
                              ("reviewer-a", "reviewer-b"), (left, right), sealed, strict=True)}}


def run(data, **overrides):
    kwargs = {"manifest_pin": data["manifest_pin"], "reviewers": data["reviewers"]}
    kwargs.update(overrides)
    return data["module"].compare_v4(data["root"], **kwargs)


def test_two_real_v4_seals_retain_original_receipts_and_legacy_arithmetic(two_originals):
    data, expected_times, matrices = two_originals, [], []
    for slot in ("reviewer-a", "reviewer-b"):
        ref = data["reviewers"][slot]
        doc, matrix, _ = data["sealer"]._v4_outputs(Path(ref["root"]), ref["seal"])
        expected_times.append(doc["saved_at"])
        matrices.append(matrix)
    result = run(data)
    assert result["schema"] == "edgemech-v4-initial-comparison/v1"
    assert [item["original_saved_at"] for item in result["original_seals"]] == expected_times
    assert all(item["check"]["cases"] == 10 and item["check"]["authored_axes"] == 60
               for item in result["original_seals"])
    assert result["initial_gates"]["initial_exact_category_agreement"]["numerator"] == 60
    assert all(gate["numerator"] == 10 for gate in result["initial_gates"]["initial_per_axis_agreement"].values())
    assert result["scientific_calibration_passed"] is result["native_admission"] is False
    assert result["scientific_approval"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    assert not result["disagreements"]
    # Synthetic legacy matrices are an arithmetic oracle only, not converted
    # v4 completion markers or a production route for consuming v4 seals.
    for name, matrix in zip(("a", "b"), matrices, strict=True):
        put(data["root"], ".temp/legacy-" + name + "-draft.json", matrix)
        data["module"].save_matrix(data["root"], MANIFEST, ".temp/legacy-" + name + "-draft.json",
                                   ".temp/legacy-" + name + ".json")
    old = data["module"].compare(data["root"], MANIFEST, ".temp/legacy-a.json", ".temp/legacy-b.json")
    for key in old.keys() - {"schema", "matrices", "interpretation"}:
        assert result[key] == old[key]
    with pytest.raises(ValueError, match="Missing input"):
        data["module"].sealed_matrix(data["root"], MANIFEST, result["original_seals"][0]["matrix"]["path"])


@pytest.mark.parametrize("field", ["manifest", "seal", "missing_reviewer", "extra_field", "same_root"])
def test_wrong_external_pins_and_root_set_refuse(two_originals, field):
    data = two_originals
    kwargs = {"manifest_pin": deepcopy(data["manifest_pin"]), "reviewers": deepcopy(data["reviewers"])}
    if field == "manifest":
        kwargs["manifest_pin"]["sha256"] = "0" * 64
    elif field == "seal":
        kwargs["reviewers"]["reviewer-a"]["seal"]["sha256"] = "0" * 64
    elif field == "missing_reviewer":
        del kwargs["reviewers"]["reviewer-b"]
    elif field == "extra_field":
        kwargs["reviewers"]["reviewer-a"]["approved"] = True
    else:
        kwargs["reviewers"]["reviewer-b"]["root"] = kwargs["reviewers"]["reviewer-a"]["root"]
    with pytest.raises(ValueError):
        run(data, **kwargs)


@pytest.mark.parametrize("two_originals", [{"second_selector": True}], indirect=True)
def test_two_valid_selectors_in_same_manifest_are_not_one_execution_contract(two_originals):
    assert two_originals["left"]["selector_pin"] != two_originals["right"]["selector_pin"]
    assert two_originals["left"]["manifest_pin"] == two_originals["right"]["manifest_pin"]
    with pytest.raises(ValueError, match="different execution selectors"):
        run(two_originals)


@pytest.mark.parametrize("target", ["receipt", "matrix", "manifest", "spec", "source"])
def test_original_seal_and_complete_input_changes_refuse(two_originals, target):
    data = two_originals
    ref = data["reviewers"]["reviewer-b"]
    root = Path(ref["root"])
    doc, _, receipt = data["sealer"]._v4_outputs(root, ref["seal"])
    paths = {"receipt": receipt["path"], "matrix": doc["matrix"]["path"],
             "manifest": MANIFEST, "spec": doc["validations"][0]["authored_spec"]["path"],
             "source": "source.json"}
    path = root / paths[target]
    path.chmod(0o600)
    path.write_bytes(path.read_bytes() + b"\n")
    # Receipt whitespace alone is not a semantic change, so change its scope.
    if target == "receipt":
        value = json.loads(path.read_bytes())
        value["scope"] = "changed"
        put(root, paths[target], value)
    with pytest.raises(ValueError):
        run(data)


@pytest.mark.parametrize("field", ["id", "session_id"])
def test_duplicate_externally_bound_identity_refuses_after_real_seal_replay(two_originals, field):
    data, right = two_originals, two_originals["right"]
    for index, item in enumerate(right["case_data"]):
        value = data["left"]["case_data"][index]["late"]["reviewer"][field]
        item["late"]["reviewer"][field] = item["spec"]["reviewer_identity"][field] = value
        if field == "id":
            item["review"]["reviewer"]["identity"] = value
            item["spec"]["review"]["reviewer"]["identity"] = value
        write_b_case(right, index)
    changed = data["sealer"].seal_v4(
        right["root"], selector_pin=right["selector_pin"], manifest_pin=right["manifest_pin"],
        config_pin=right["config_pin"], output=".temp/reviewer-b/duplicate-identity-seal")
    data["reviewers"]["reviewer-b"]["seal"] = changed["seal"]
    with pytest.raises(ValueError, match="Repeated reviewer|Repeated session"):
        run(data)


def test_earlier_root_drift_during_second_real_check_is_refused(two_originals, monkeypatch):
    data = two_originals
    original = data["sealer"].check_v4
    calls = []

    def checked_then_drift(root, *, seal_pin):
        result = original(root, seal_pin=seal_pin)
        calls.append(root)
        if len(calls) == 2:
            path = data["root"] / "source.json"
            path.write_bytes(path.read_bytes() + b"\n")
        return result

    monkeypatch.setattr(data["sealer"], "check_v4", checked_then_drift)
    with pytest.raises(ValueError):
        run(data)
    assert len(calls) == 2
