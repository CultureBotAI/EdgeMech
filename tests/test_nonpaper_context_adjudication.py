"""Adjudication profile boundary over the existing synthetic typed-selector fixture.

The fixture stubs package verification, binding runtime observation and denied-role
policy replay. Real selector readers, membership, identity, context and namespace
checks run. No campaign inputs, native assessment calls or persistence are used.
"""
from __future__ import annotations

import importlib.util
import os
from copy import deepcopy
from pathlib import Path

import pytest
import test_paper_context_association as packagecase

sample = packagecase.sample
ADHOC = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
HELPER = ADHOC / "scientific_context_adjudication_20261202.py"


def load_adjudication():
    # The override runs the same regression against the exact retained beforeimage.
    path = Path(os.environ.get("EDGEMECH_ADJUDICATION_TEST_SOURCE", str(HELPER)))
    spec = importlib.util.spec_from_file_location("profile_guard_adjudication", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepared(sample, *, nonpaper=True):
    s = sample
    module = load_adjudication()
    profile = (module.binding.local.adapter.NONPAPER_PROFILE if nonpaper
               else module.binding.local.adapter.UNION_PROFILE)
    s["profile"] = profile
    s["selector"]["review_profile"] = profile
    for slot in ("reviewer-a", "reviewer-b"):
        s["selector"]["reviewers"][slot]["workdir"] = str(s["tmp_path"].parent / slot)
    source = Path(module.__file__).read_bytes()
    target = s["tmp_path"] / module.HELPER
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source)
    s["files"][module.HELPER] = {
        "path": module.HELPER, "sha256": module.rounds.digest(source),
        "role": "proof_adapter", "visibility": "coordinator_only", "evidence_ids": [],
    }
    runtime = module.runtime_manifest(review_profile=profile)
    stage = {
        "schema": module.SCHEMA, "review_profile": profile,
        "initial_selector": None,
        "adjudicator": {"workdir": str(s["tmp_path"].resolve()),
                        "namespace": ".temp/adjudicator"},
        "runtime": runtime, "runtime_sha256": module.binding.digest(runtime),
    }
    return module, s, stage


def select(module, s, stage):
    stage["initial_selector"] = s["put"](s["selector_pin"]["path"], s["selector"])
    stage_pin = s["put"]("controls/adjudication-selector.json", stage)
    s["manifest"]["files"] = list(s["files"].values())
    manifest_pin = s["put"](s["manifest_pin"]["path"], s["manifest"])
    return module._selector(module.binding.Reader(s["tmp_path"]), stage_pin, manifest_pin)


def test_nonpaper_profile_reaches_current_typed_selector(sample):
    module, s, stage = prepared(sample)
    original_cases = deepcopy(s["manifest"]["cases"])
    actual, execution, manifest, _ = select(module, s, stage)
    assert actual["review_profile"] == module.binding.local.adapter.NONPAPER_PROFILE
    assert execution["review_profile"] == actual["review_profile"]
    assert len(execution["cases"]) == 10
    assert manifest["cases"] == original_cases
    assert execution["cases"][0]["external_paper_contexts"][0]["qualification_granted"] is False


def test_legacy_union_profile_still_passes(sample):
    module, s, stage = prepared(sample, nonpaper=False)
    actual, execution, _, _ = select(module, s, stage)
    assert actual["review_profile"] == module.binding.local.adapter.UNION_PROFILE
    assert execution["review_profile"] == actual["review_profile"]


def test_unknown_profile_refused(sample):
    module, s, stage = prepared(sample)
    stage["review_profile"] = "unsupported-profile"
    with pytest.raises(ValueError, match="Unknown fixed adjudication profile"):
        select(module, s, stage)


def test_initial_profile_mismatch_refused(sample):
    module, s, stage = prepared(sample)
    s["selector"]["review_profile"] = module.binding.local.adapter.UNION_PROFILE
    with pytest.raises(ValueError, match="Unknown fixed scientific profile"):
        select(module, s, stage)


def test_rebound_but_changed_runtime_refused(sample):
    module, s, stage = prepared(sample)
    stage["runtime"]["adjudication_sha256"] = "f" * 64
    stage["runtime_sha256"] = module.binding.digest(stage["runtime"])
    with pytest.raises(ValueError, match="Adjudication runtime differs"):
        select(module, s, stage)


def test_unfrozen_adjudication_source_refused(sample):
    module, s, stage = prepared(sample)
    s["files"][module.HELPER]["sha256"] = "f" * 64
    with pytest.raises(ValueError, match="Adjudication selector/consumer is not frozen"):
        select(module, s, stage)


@pytest.mark.parametrize("field", ["workdir", "namespace"])
def test_initial_reviewer_overlap_refused(sample, field):
    module, s, stage = prepared(sample)
    if field == "workdir":
        s["selector"]["reviewers"]["reviewer-a"][field] = str(s["tmp_path"].resolve())
    else:
        stage["adjudicator"][field] = ".temp/reviewer-a/child"
    with pytest.raises(ValueError, match="Adjudication overlaps an initial reviewer"):
        select(module, s, stage)


def test_original_occurrence_identity_change_refused(sample):
    module, s, stage = prepared(sample)
    s["case"]["occurrence_id"] = "another-original-occurrence"
    with pytest.raises(ValueError, match="Execution packet/case identity differs"):
        select(module, s, stage)


def test_context_cannot_be_promoted_to_qualified_evidence(sample):
    module, s, stage = prepared(sample)
    s["row"]["qualification_granted"] = True
    with pytest.raises(ValueError):
        select(module, s, stage)
