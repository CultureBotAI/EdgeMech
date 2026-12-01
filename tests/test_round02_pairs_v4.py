"""Prospective synthetic original-pair checks, 2026-12-01, issues 220/228/267.

Real complete-ten v4 seals and the fixed check CLI are exercised. Canonical
fixtures use the maintained shared writer on synthetic roots only. No retained
scientific package, author answers, production action, or trust issuance.
"""

from __future__ import annotations

import ast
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
import test_calibration_round_v4 as comparison_cases  # noqa: E402

seal_cases = comparison_cases.seal_cases
foundation_cases = seal_cases.foundation_case
case, mixed = seal_cases.case, seal_cases.mixed
categorical, inspected = seal_cases.categorical, seal_cases.inspected
binding_module = seal_cases.binding_module
foundation_package = foundation_cases.package
seal_module, ten_cases = seal_cases.seal_module, seal_cases.ten_cases
comparison_module = comparison_cases.comparison_module
two_originals = comparison_cases.two_originals
put = seal_cases.put
HELPER = "scripts/adhoc/replay_m5_round02_pairs_20261116.py"
CONFIG = ".temp/pair-controls/config.json"


@pytest.fixture
def pair_module():
    adjacent = Path(__file__).with_name(Path(HELPER).name)
    default = adjacent if adjacent.is_file() else ROOT / HELPER
    source = Path(os.environ.get("EDGEMECH_PAIR_TEST_HELPER", str(default)))
    spec = importlib.util.spec_from_file_location("synthetic_v4_pairs", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def base_package(foundation_package, pair_module, monkeypatch):
    """Extend synthetic inputs before the maintained ten-case freeze.

    Rename only the first synthetic cohort key to exercise the fixed fresh-47
    canary selection. Copy the actually imported consumer plus actual runtime
    files so subprocess checks use the identical frozen implementation.
    """
    data, root = foundation_package, foundation_package["root"]
    cohort = json.loads((root / data["module"].rounds.COHORT).read_bytes())
    cohort["cases"][0]["case_id"] = "fresh-47"
    cohort_pin = put(root, data["module"].rounds.COHORT, cohort)
    monkeypatch.setitem(data["module"].rounds.PINS, cohort_pin["path"], cohort_pin["sha256"])
    data["selector"]["cases"][0]["case_id"] = "fresh-47"
    data["binding"]["case_id"] = "fresh-47"
    data["selector_pin"] = put(root, foundation_cases.SELECTOR, data["selector"])
    config = json.loads((root / "freeze-config.json").read_bytes())
    config["cases"][0]["case_id"] = "fresh-47"
    files = {item["path"]: item for item in config["files"]}
    (root / HELPER).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pair_module.__file__, root / HELPER)
    files[HELPER] = {"path": HELPER, "role": "proof_adapter"}
    for source in sorted((ROOT / "src/edgemech").rglob("*")):
        if source.is_file() and source.suffix in {".py", ".json"}:
            relative = str(source.relative_to(ROOT))
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, root / relative)
            files.setdefault(relative, {"path": relative, "role": "proof_adapter"})
    config["files"] = list(files.values())
    put(root, "freeze-config.json", config)
    return data


def raw_pin(root, relative):
    return foundation_cases.v2case.pin(root, relative)


def repin(data):
    data["config_pin"] = put(data["root"], CONFIG, data["config"])


@pytest.fixture
def pairs(two_originals, pair_module):
    """Two original roots and twenty real synthetic canonical YAML/MD pairs."""
    data = two_originals
    module, sealer = pair_module, data["sealer"]
    config = {
        "schema": module.V4_CONFIG,
        "review_profile": sealer.binding.local.adapter.PROFILE,
        "manifest": data["manifest_pin"], "selector": data["left"]["selector_pin"],
        "consumer_sha256": module.sha(Path(module.__file__).read_bytes()),
        "reviewers": {slot: {**value, "python": sys.executable}
                      for slot, value in data["reviewers"].items()},
        "entries": [],
    }
    for slot, original in (("reviewer-a", data["left"]), ("reviewer-b", data["right"])):
        root = original["root"]
        for item, selected in zip(original["case_data"], original["selector"]["cases"], strict=True):
            # Test setup only; the consumer below invokes check, never save.
            path = sealer.binding.local.save_review(root, item["review"])
            relative = str(path.relative_to(root))
            registration = deepcopy(item["registration"])
            registration.update(registration_id="synthetic-check-" + slot + "-" + selected["case_id"],
                                actions=["check"], storage_authorization=None)
            control = ".temp/pair-controls/" + selected["case_id"] + ".json"
            registration_pin = put(root, control, registration)
            config["entries"].append({
                "reviewer": slot, "case_id": selected["case_id"],
                "review": raw_pin(root, relative),
                "markdown": raw_pin(root, str(Path(relative).with_name("review.md"))),
                "check_binding": {"registration": registration_pin,
                                  "expected_registration_sha256": sealer.binding.digest(registration),
                                  "expected_anchors_sha256": item["late"]["anchors_sha256"],
                                  "expected_runtime_sha256": registration["runtime_sha256"]},
            })
    data.update(pair_module=module, config=config)
    repin(data)
    return data


def run(data, name="canary", mode="canary", **overrides):
    args = {"config_pin": data["config_pin"], "mode": mode,
            "output": data["root"].parent / ".temp" / ("pairs-" + name)}
    args.update(overrides)
    return data["pair_module"].run_v4(data["root"], **args)


def canary_pin(data, name="canary"):
    path = data["root"].parent / ".temp" / ("pairs-" + name) / "receipt.json"
    return {"path": str(path), "sha256": data["pair_module"].sha(path.read_bytes())}


def row_error(data, result):
    pin = result["rows"][0]["private_failure_receipt"]
    return json.loads(Path(pin["path"]).read_bytes())["message"]


def test_actual_canary_then_twenty_pairs_preserve_original_values_and_context_zero_credit(pairs):
    originals = {}
    for slot, original in (("reviewer-a", pairs["left"]), ("reviewer-b", pairs["right"])):
        originals[slot] = [deepcopy(item["review"]) for item in original["case_data"]]
    canary = run(pairs)
    assert canary["summary"]["technical_integrity_complete"] is True
    assert canary["summary"]["entries_retained"] == 1
    assert canary["rows"][0]["case_id"] == "fresh-47"
    pin = canary_pin(pairs)
    assert pairs["pair_module"].check_v4_canary(
        pairs["root"], config_pin=pairs["config_pin"], canary_pin=pin) == canary
    result = run(pairs, "batch", "batch", canary_pin=pin)
    totals = result["summary"]
    assert totals["expected_pairs"] == totals["entries_retained"] == 20
    assert totals["canonical_pairs_replayed"] == totals["all_parity_and_integrity_passed_pairs"] == 20
    assert totals["canonical_persistence_gate_passed"] is totals["technical_integrity_complete"] is True
    assert totals["inspected_context_entries"] == 20
    assert all(totals[key] == 0 for key in
               ("context_proof_credit", "context_quote_credit", "context_capability_credit"))
    assert result["native_admission"] is result["scientific_approval"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    for row in result["rows"]:
        assert row["action_summary"]["action"] == "check"
        assert row["action_summary"]["shared_save_calls_attempted"] == 0
        assert row["actual_validation"]["sha256"] == row["action_summary"]["validation_result"]["sha256"]
        assert row["canonical_command"]["exit_code"] == 0
        assert row["adaptation_parity"]["status"] == "passed"
        assert all(item["mapping"]["proof_verified"] for item in row["proofs"])
        assert all(item["mapping"]["eligibility"] == "none" for item in row["inspection_context"])
    for slot, original in (("reviewer-a", pairs["left"]), ("reviewer-b", pairs["right"])):
        assert [item["review"] for item in original["case_data"]] == originals[slot]
        document = json.loads((original["root"] / pairs["reviewers"][slot]["seal"]["path"]).read_bytes())
        assert result["contexts"][slot]["original_saved_at"] == document["saved_at"]


def test_wrong_external_raw_config_pin_refuses_before_output(pairs):
    with pytest.raises(ValueError, match="Raw input pin differs"):
        run(pairs, config_pin={**pairs["config_pin"], "sha256": "0" * 64})
    assert not (pairs["root"].parent / ".temp/pairs-canary").exists()


@pytest.mark.parametrize("damage", ["extra", "missing_slot", "duplicate_slot", "profile", "consumer",
                                   "overlapping_roots", "interpreter", "extra_action_field"])
def test_closed_twenty_slot_config_refuses_before_output(pairs, damage):
    config = pairs["config"]
    if damage == "extra":
        config["scientific_approval"] = True
    elif damage == "missing_slot":
        config["entries"].pop()
    elif damage == "duplicate_slot":
        config["entries"][-1] = deepcopy(config["entries"][0])
    elif damage == "profile":
        config["review_profile"] = "legacy-v1"
    elif damage == "consumer":
        config["consumer_sha256"] = "0" * 64
    elif damage == "overlapping_roots":
        config["reviewers"]["reviewer-b"]["root"] = config["reviewers"]["reviewer-a"]["root"]
    elif damage == "interpreter":
        config["reviewers"]["reviewer-a"]["python"] = "/not-the-declared-python"
    else:
        config["entries"][0]["check_binding"]["save"] = True
    repin(pairs)
    with pytest.raises(ValueError):
        run(pairs)
    assert not (pairs["root"].parent / ".temp/pairs-canary").exists()


def test_duplicate_json_config_is_not_last_key_wins(pairs):
    path = pairs["root"] / CONFIG
    raw = path.read_bytes()
    path.write_bytes(b'{"schema":"untrusted",' + raw.lstrip()[1:])
    pairs["config_pin"] = raw_pin(pairs["root"], CONFIG)
    with pytest.raises(ValueError, match="Duplicate"):
        run(pairs)


@pytest.mark.parametrize("damage", ["markdown_alias", "markdown_body", "review_body",
                                   "registration_digest", "save_action", "whole_anchors"])
def test_original_pair_and_external_check_controls_are_exact(pairs, damage):
    entry = pairs["config"]["entries"][0]
    root = pairs["root"]
    if damage == "markdown_alias":
        original = root / entry["markdown"]["path"]
        alias = root / ".temp/pair-controls/alias.md"
        alias.write_bytes(original.read_bytes())
        entry["markdown"] = raw_pin(root, str(alias.relative_to(root)))
    elif damage == "markdown_body":
        path = root / entry["markdown"]["path"]
        path.write_bytes(path.read_bytes() + b"Changed rendering\n")
        entry["markdown"] = raw_pin(root, entry["markdown"]["path"])
    elif damage == "review_body":
        # Coherent YAML parsing still cannot replace the whole sealed document.
        path = root / entry["review"]["path"]
        review = pairs["sealer"].binding.local.shared.load_document(path.read_bytes())
        review["summary"] = "Changed retained review summary"
        path.write_text(json.dumps(review))
        entry["review"] = raw_pin(root, entry["review"]["path"])
    elif damage == "registration_digest":
        entry["check_binding"]["expected_registration_sha256"] = "0" * 64
    elif damage == "whole_anchors":
        entry["check_binding"]["expected_anchors_sha256"] = "0" * 64
    else:
        pin = entry["check_binding"]["registration"]
        value = json.loads((root / pin["path"]).read_bytes())
        value["actions"] = ["save", "check"]
        entry["check_binding"]["registration"] = put(root, pin["path"], value)
        entry["check_binding"]["expected_registration_sha256"] = pairs["sealer"].binding.digest(value)
    repin(pairs)
    result = run(pairs)
    assert result["summary"]["technical_integrity_complete"] is False
    assert result["summary"]["entries_retained"] == 1
    assert result["rows"][0]["status"] == "failed"
    assert row_error(pairs, result)


def test_missing_pair_stays_in_twenty_denominator_after_valid_canary(pairs):
    entry = next(e for e in pairs["config"]["entries"] if e["case_id"] == "synthetic-09"
                 and e["reviewer"] == "reviewer-b")
    entry["review"] = entry["markdown"] = entry["check_binding"] = None
    repin(pairs)
    assert run(pairs)["summary"]["technical_integrity_complete"]
    result = run(pairs, "batch", "batch", canary_pin=canary_pin(pairs))
    assert result["summary"]["entries_retained"] == result["summary"]["expected_pairs"] == 20
    assert result["summary"]["all_parity_and_integrity_passed_pairs"] == 19
    assert result["summary"]["entries_with_unknown_proof_denominator"] == 1
    assert result["summary"]["technical_integrity_complete"] is False


def test_duplicate_canonical_path_retains_both_failed_slots(pairs):
    entries = pairs["config"]["entries"]
    entries[2]["review"] = deepcopy(entries[1]["review"])
    entries[2]["markdown"] = deepcopy(entries[1]["markdown"])
    repin(pairs)
    assert run(pairs)["summary"]["technical_integrity_complete"]
    result = run(pairs, "batch", "batch", canary_pin=canary_pin(pairs))
    assert result["summary"]["entries_retained"] == 20
    assert result["summary"]["all_parity_and_integrity_passed_pairs"] == 18
    assert result["summary"]["technical_integrity_complete"] is False


def test_changed_actual_nested_result_refuses_after_real_check(pairs, monkeypatch):
    module = pairs["pair_module"]
    original = module._v4_command

    def command_then_change_result(root, argv, out):
        receipt, stdout = original(root, argv, out)
        assert receipt["exit_code"] == 0
        final = json.loads(stdout)
        attempt = Path(argv[argv.index("--attempt-dir") + 1])
        path = attempt / final["validation_result"]["path"]
        result = json.loads(path.read_bytes())
        result["occurrence_id"] = "urn:kg-microbe:occurrence:v1:" + "f" * 64
        raw = pairs["sealer"].binding.local._canonical(result) + b"\n"
        path.write_bytes(raw)
        final["validation_result"].update(sha256=module.sha(raw), bytes=len(raw))
        return receipt, json.dumps(final).encode()

    monkeypatch.setattr(module, "_v4_command", command_then_change_result)
    result = run(pairs)
    assert not result["summary"]["technical_integrity_complete"]
    assert "differs from original sealed result" in row_error(pairs, result)


def test_first_root_drift_during_second_real_seal_check_is_retained(pairs, monkeypatch):
    original = pairs["sealer"].check_v4

    def check_then_drift(root, *, seal_pin):
        result = original(root, seal_pin=seal_pin)
        if Path(root) == pairs["right"]["root"]:
            path = pairs["left"]["root"] / "source.json"
            path.write_bytes(path.read_bytes() + b"\n")
        return result

    monkeypatch.setattr(pairs["sealer"], "check_v4", check_then_drift)
    result = run(pairs)
    assert not result["summary"]["technical_integrity_complete"]
    assert "post_reviewer-a" in result["context_errors"]


@pytest.mark.parametrize("two_originals", [{"second_selector": True}], indirect=True)
def test_two_valid_original_seals_must_use_the_same_exact_selector(pairs):
    result = run(pairs)
    assert result["summary"]["technical_integrity_complete"] is False
    assert "reviewer-b" in result["context_errors"]
    failure = result["context_errors"]["reviewer-b"]
    assert "selector/profile/slot differs" in json.loads(Path(failure["path"]).read_bytes())["message"]


def test_canary_recheck_refuses_changed_retained_artifact(pairs):
    assert run(pairs)["summary"]["technical_integrity_complete"]
    pin = canary_pin(pairs)
    path = Path(pin["path"]).parent / "reviewer-a/fresh-47/command/stdout.log"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Canary artifacts changed"):
        pairs["pair_module"].check_v4_canary(
            pairs["root"], config_pin=pairs["config_pin"], canary_pin=pin)


def test_legacy_completion_label_cannot_replace_v4_canary(pairs):
    result = run(pairs)
    assert result["summary"]["technical_integrity_complete"]
    path = Path(canary_pin(pairs)["path"])
    result["schema"] = pairs["pair_module"].SCHEMA
    path.write_text(json.dumps(result))
    with pytest.raises(ValueError, match="Actual v4 original-pair canary required"):
        pairs["pair_module"].check_v4_canary(
            pairs["root"], config_pin=pairs["config_pin"], canary_pin=canary_pin(pairs))


def test_missing_canary_and_output_reuse_refuse(pairs):
    with pytest.raises(ValueError, match="actual pinned v4 canary"):
        run(pairs, "batch", "batch")
    assert run(pairs)["summary"]["technical_integrity_complete"]
    with pytest.raises(ValueError, match="absent exact private output"):
        run(pairs)


def test_legacy_functions_preserved_against_retained_beforeimage(pair_module):
    before = Path(__file__).with_name("before-replay-pairs.py")
    if not before.is_file():
        pytest.skip("Historical beforeimage is private provenance, not a package requirement")
    old = ast.parse(before.read_bytes())
    current = ast.parse(Path(pair_module.__file__).read_bytes())
    functions = {n.name: ast.dump(n) for n in current.body if isinstance(n, ast.FunctionDef)}
    expected = {n.name: ast.dump(n) for n in old.body
                if isinstance(n, ast.FunctionDef) and n.name != "main"}
    assert len(expected) == 19
    assert all(functions[name] == value for name, value in expected.items())
