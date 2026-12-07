"""Synthetic context-comparator routing and downstream refusal controls.

2026-12-06, issues #220/#228/#267. Real pinned file readers and the complete
comparator execute; scientific seal replay and arithmetic are test boundaries.
These fixtures are not native sealed reviews or scientific acceptance evidence.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/adhoc"))
import scientific_review_context_binding_20261202 as binding  # noqa: E402


@pytest.fixture
def comparator():
    path = Path(os.environ.get(
        "EDGEMECH_CONTEXT_COMPARE_TEST_HELPER",
        str(ROOT / "scripts/adhoc/compare_scientific_context_20261202.py"),
    ))
    spec = importlib.util.spec_from_file_location("synthetic_context_comparator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def pair(tmp_path, comparator, monkeypatch):
    module = comparator
    roots = [tmp_path / name for name in ("a", "b")]
    for root in roots:
        root.mkdir()

    def put(root, relative, value):
        raw = value if isinstance(value, bytes) else (
            json.dumps(value, sort_keys=True) + "\n").encode()
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return {"path": relative, "sha256": module.digest(raw)}

    source = Path(module.__file__).read_bytes()
    source_pin = put(roots[0], module.HELPER, source)
    put(roots[1], module.HELPER, source)
    manifest = {"files": [source_pin], "cases": [{"case_id": f"case-{i}"} for i in range(10)]}
    manifest_pin = put(roots[0], "manifest.json", manifest)
    assert put(roots[1], "manifest.json", manifest) == manifest_pin
    selector = {"path": "selector.json", "sha256": "1" * 64}
    docs, matrices, receipts, reviewers = {}, {}, {}, {}
    checked, typed, rechecked, compared = [], [], [], []
    check_overrides = {}

    for index, root in enumerate(roots):
        slot = ("reviewer-a", "reviewer-b")[index]
        matrix = {"cases": [{"case_id": f"case-{i}", "assessments": [{}] * 6}
                             for i in range(10)]}
        matrix_pin = put(root, "matrix.json", matrix)
        receipt_pin = put(root, "receipt.json", {"synthetic": slot})
        document = {
            "manifest": manifest_pin, "reviewer_slot": slot,
            "review_profile": binding.local.adapter.NONPAPER_PROFILE,
            "selector": deepcopy(selector), "matrix": matrix_pin,
            "saved_at": f"synthetic-observation-{index}", "inputs": [],
            "validations": [{"synthetic": slot}],
        }
        docs[root], matrices[root], receipts[root] = document, matrix, receipt_pin
        reviewers[slot] = {"root": str(root), "seal": put(root, "seal.json", document)}

    def reseal(slot):
        root = Path(reviewers[slot]["root"])
        reviewers[slot]["seal"] = put(root, "seal.json", docs[root])

    def check(root, *, seal_pin):
        checked.append((root, deepcopy(seal_pin)))
        document = binding.Reader(root).json(seal_pin)
        result = {
            "status": "V4_INITIAL_SEAL_CHECKED_NOT_ADMITTED", "cases": 10, "authored_axes": 60,
            "native_admission": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0,
            "canonical_persistence": "not_attempted", "seal": seal_pin,
            "matrix": document["matrix"], "receipt": receipts[root],
        }
        result.update(check_overrides.get(root, {}))
        return result

    def outputs(root, seal_pin):
        reader = binding.Reader(root)
        return reader.json(seal_pin), reader.json(docs[root]["matrix"]), receipts[root]

    def typed_matrix(root, manifest_path, matrix, validations):
        typed.append((root, manifest_path, matrix, validations))
        return {"synthetic_labels": str(root)}

    initial = SimpleNamespace(
        binding=binding, check_v4=check, _v4_outputs=outputs,
        validate_typed_matrix=typed_matrix,
        _v4_recheck=lambda root, document: rechecked.append((root, document)),
    )
    monkeypatch.setitem(sys.modules, "seal_scientific_context_initial_20261202", initial)
    monkeypatch.setattr(module, "verify", lambda root, path: {"synthetic_replay": path})
    monkeypatch.setattr(module, "baseline", lambda root: ({"thresholds": "unchanged"}, None))

    def compare(*args):
        compared.append(args)
        return {"synthetic_arithmetic_only": True}

    monkeypatch.setattr(module, "_compare_checked", compare)

    def run():
        return module.compare_v4(roots[0], manifest_pin=manifest_pin, reviewers=reviewers)

    return SimpleNamespace(
        run=run, roots=roots, docs=docs, reviewers=reviewers, reseal=reseal,
        checked=checked, typed=typed, rechecked=rechecked, compared=compared,
        initial=initial, check_overrides=check_overrides, put=put,
        manifest=manifest, manifest_pin=manifest_pin, module=module,
    )


@pytest.mark.parametrize("profile", [
    binding.local.adapter.PROFILE,
    binding.local.adapter.UNION_PROFILE,
    binding.local.adapter.NONPAPER_PROFILE,
], ids=["base", "union", "nonpaper"])
def test_supported_profiles_reach_both_original_replays(pair, profile):
    for slot, root in zip(("reviewer-a", "reviewer-b"), pair.roots, strict=True):
        pair.docs[root]["review_profile"] = profile
        pair.reseal(slot)
    result = pair.run()
    assert [root for root, _ in pair.checked] == pair.roots
    assert [root for root, *_ in pair.typed] == pair.roots
    assert [root for root, _ in pair.rechecked] == pair.roots
    assert len(pair.compared) == 1
    assert result["review_profile"] == profile
    assert result["manifest"] == pair.manifest_pin
    assert result["scope"] == "complete_original_initial_comparison_not_final_calibration"
    assert result["native_admission"] is result["scientific_approval"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0


@pytest.mark.parametrize("change, message, replay_count", [
    ("unknown_profile", "profile/manifest/slot", 0),
    ("mixed_profiles", "different execution selectors", 1),
    ("manifest", "profile/manifest/slot", 0),
    ("slot", "profile/manifest/slot", 0),
    ("selector", "different execution selectors", 1),
])
def test_profile_and_common_identity_refusals(pair, change, message, replay_count):
    first, second = pair.roots
    slot = "reviewer-a"
    if change == "unknown_profile":
        pair.docs[first]["review_profile"] = "unknown"
    elif change == "mixed_profiles":
        pair.docs[second]["review_profile"] = binding.local.adapter.UNION_PROFILE
        slot = "reviewer-b"
    elif change == "manifest":
        pair.docs[first]["manifest"] = {"path": "manifest.json", "sha256": "0" * 64}
    elif change == "slot":
        pair.docs[first]["reviewer_slot"] = "reviewer-b"
    else:
        pair.docs[second]["selector"]["sha256"] = "2" * 64
        slot = "reviewer-b"
    pair.reseal(slot)
    with pytest.raises(ValueError, match=message):
        pair.run()
    assert len(pair.checked) == replay_count
    assert not pair.compared


@pytest.mark.parametrize("field, value", [
    ("status", "REFUSED"),
    ("cases", 9),
    ("authored_axes", 59),
    ("native_admission", True),
    ("scientific_approval", True),
    ("calibration_credit", 1),
    ("production_credit", 1),
    ("canonical_persistence", "saved"),
])
def test_nonpaper_profile_cannot_skip_failed_or_incomplete_seal(pair, field, value):
    pair.check_overrides[pair.roots[0]] = {field: value}
    with pytest.raises(ValueError, match="Unexpected complete v4 seal check"):
        pair.run()
    assert len(pair.checked) == 1
    assert not pair.typed
    assert not pair.compared


def test_native_refusal_propagates_without_arithmetic(pair, monkeypatch):
    def refused(root, *, seal_pin):
        raise ValueError("synthetic native proof refusal")

    monkeypatch.setattr(pair.initial, "check_v4", refused)
    with pytest.raises(ValueError, match="synthetic native proof refusal"):
        pair.run()
    assert not pair.compared


def test_source_bytes_must_match_frozen_implementation(pair):
    pair.manifest["files"][0]["sha256"] = "0" * 64
    pair.manifest_pin.update(pair.put(pair.roots[0], "manifest.json", pair.manifest))
    with pytest.raises(ValueError, match="Comparison implementation is not frozen"):
        pair.run()
    assert not pair.checked


def test_source_mutation_during_comparison_is_rejected(pair, monkeypatch):
    original = pair.module._compare_checked

    def changed(*args):
        result = original(*args)
        (pair.roots[0] / pair.module.HELPER).write_text("unfrozen\n")
        return result

    monkeypatch.setattr(pair.module, "_compare_checked", changed)
    with pytest.raises(ValueError, match="Raw input pin differs"):
        pair.run()
    assert len(pair.compared) == 1


def test_seal_changed_after_check_is_rejected(pair, monkeypatch):
    original = pair.initial._v4_outputs

    def changed(root, seal_pin):
        document, matrix, receipt = original(root, seal_pin)
        return {**document, "saved_at": "changed"}, matrix, receipt

    monkeypatch.setattr(pair.initial, "_v4_outputs", changed)
    with pytest.raises(ValueError, match="Original v4 seal changed"):
        pair.run()
    assert not pair.compared


def test_reviewer_roots_must_remain_disjoint(pair):
    pair.reviewers["reviewer-b"]["root"] = str(pair.roots[0])
    with pytest.raises(ValueError, match="Original reviewer roots overlap"):
        pair.run()
    assert not pair.checked
