"""Data authoring controls; no real co-location, compiler write or freeze."""
from __future__ import annotations

import copy
import importlib
import json
import shutil
from pathlib import Path

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_science_package_builder_20261128 import package as package
from test_science_source_inputs_20261128 import bundle as bundle

author = importlib.import_module("author_science_input_spec_20261128")
base = author.base


@pytest.fixture
def inputs(bundle, monkeypatch):
    root, spec, _ = bundle
    target = root / author.HELPER
    target.write_bytes(Path(author.__file__).read_bytes())
    monkeypatch.setattr(author, "__file__", str(target))
    monkeypatch.setattr(author, "ROOT", root)
    monkeypatch.setattr(author, "SOURCE_BINDING", base.source_binding.SourceBinding(
        vars(author), author.SOURCE_HELPERS))
    manifest = base.document(root, spec["historical_manifest"]["path"])
    roles = {p["role"] for p in manifest["files"]}
    policy = {"schema": author.POLICY, "runtime_rationale": "Keep old pin; bind actual current runtime separately",
              "roles": {role: {"action": "retain_input" if role in {
                  "authority", "evidence", "packet", "occurrence", "source"} else "historical_only",
                  "rationale": "Explicit synthetic role disposition, not a verdict"} for role in roles}}
    (root / "policy.json").write_text(json.dumps(policy))
    pins = {key: spec[key] for key in ("historical_manifest", "routing", "staging_index")}
    pins["policy"] = base.binding(root, "policy.json")
    return root, spec, pins, policy, manifest


def test_authored_spec_passes_unchanged_native_compiler_plan(inputs):
    root, spec, pins, _, manifest = inputs
    before = {pin["path"]: base.raw(root, pin["path"]) for pin in pins.values()}
    result = author.author(root, spec["source_id"], "a" * 40, pins)
    assert len(result["decisions"]) == len(manifest["files"])
    assert {p["path"]: p["sha256"] for p in result["decisions"]} == {
        p["path"]: p["sha256"] for p in manifest["files"]}
    (root / "authored-spec.json").write_text(json.dumps(result))
    pin = base.binding(root, "authored-spec.json")
    planned = author.compiler.compile_inputs(root, pin["path"], pin["sha256"])
    assert len(planned["cases"]) == 10
    assert "authority-alias" in planned["original_evidence_ids"]
    assert all(base.raw(root, path) == data for path, data in before.items())
    assert not (root / spec["output"]).exists()
    assert not (root / "reviews").exists()


@pytest.mark.parametrize("damage", [False, True])
def test_separate_target_needs_identical_consumers_but_not_the_author_helper(inputs, damage):
    root, spec, pins, _, _ = inputs
    target = root.parent / (root.name + "-separate-target")
    shutil.copytree(root, target)
    (target / author.HELPER).unlink()
    if damage:
        (target / "scripts/adhoc/run_m5_review_worker_20261116.py").write_text("# different consumer\n")
        with pytest.raises(ValueError, match="Target consumer version differs"):
            author.author(target, spec["source_id"], "a" * 40, pins)
    else:
        result = author.author(target, spec["source_id"], "a" * 40, pins)
        assert result["historical_manifest"] == pins["historical_manifest"]
        assert result["expected_runtime_head"] == "a" * 40
    assert not (target / author.HELPER).exists()
    assert not (target / spec["output"]).exists()


@pytest.mark.parametrize("damage,match", [("missing_role", "exactly"), ("unknown_role", "exactly"),
    ("action", "Invalid policy"), ("blank_reason", "rationale"),
    ("drop_evidence", "Required evidence"), ("unindexed", "exact indexed"),
    ("runtime_evidence", "replace evidence"), ("old_view", "Historical execution")])
def test_invalid_or_lossy_policy_refuses(inputs, damage, match):
    root, _, _, policy, manifest = inputs
    indexed = author.compiler.staging_index(base.raw(root, "staging.sha256"))
    runtime = author.target_inventory(root, "a" * 40)
    if damage == "missing_role":
        policy["roles"].pop("authority")
    elif damage == "unknown_role":
        policy["roles"]["unknown"] = policy["roles"]["authority"]
    elif damage == "action":
        policy["roles"]["authority"]["action"] = "bind_current_runtime"
    elif damage == "blank_reason":
        policy["roles"]["authority"]["rationale"] = " "
    elif damage == "drop_evidence":
        policy["roles"]["authority"]["action"] = "historical_only"
    elif damage == "unindexed":
        indexed.pop("authority-alias.txt")
    elif damage == "runtime_evidence":
        runtime["authority.txt"] = indexed["authority.txt"]
    else:
        manifest["files"].append({"path": "synthetic-old-view.json", "sha256": "0" * 64,
                                  "role": "reviewer_view"})
        policy["roles"]["reviewer_view"] = {"action": "retain_input", "rationale": "Invalid view retention"}
    with pytest.raises(ValueError, match=match):
        author.decisions(manifest, policy, indexed, runtime)


@pytest.mark.parametrize("damage", ["stale_pin", "duplicate_key", "wrong_head", "consumer", "owner"])
def test_metadata_and_runtime_refuse_without_output(inputs, monkeypatch, damage):
    root, spec, pins, _, _ = inputs
    pins = copy.deepcopy(pins)
    head = "a" * 40
    if damage == "stale_pin":
        pins["routing"]["sha256"] = "0" * 64
    elif damage == "duplicate_key":
        (root / "policy.json").write_text('{"schema":1,"schema":2}')
        pins["policy"] = base.binding(root, "policy.json")
    elif damage == "wrong_head":
        head = "b" * 40
    else:
        path = author.HELPER if damage == "owner" else author.compiler.HELPER
        (root / path).write_text("# changed source\n")
    with pytest.raises(ValueError):
        author.author(root, spec["source_id"], head, pins)
    assert not (root / spec["output"]).exists()


def test_metadata_drift_after_decisions_refuses(inputs, monkeypatch):
    root, spec, pins, _, _ = inputs
    original = author.decisions
    def changed(*args):
        result = original(*args)
        (root / "routing.json").write_text("changed late")
        return result
    monkeypatch.setattr(author, "decisions", changed)
    with pytest.raises(ValueError, match="Bound input changed"):
        author.author(root, spec["source_id"], "a" * 40, pins)
    assert not (root / spec["output"]).exists()
