"""Offline native-freeze integration for neutral authoring navigation (#267)."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
from pathlib import Path

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_m5_scientific_invocation import contract as contract
from test_m5_scientific_invocation import invocation

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/adhoc/prepare_authoring_navigation_20261130.py"
loader = importlib.util.spec_from_file_location("authoring_navigation_under_test", MODULE)
compiler = importlib.util.module_from_spec(loader)
loader.loader.exec_module(compiler)


@pytest.fixture
def successor(contract, monkeypatch):
    root, old_plan, old_manifest, _, _, put = contract
    monkeypatch.setattr(compiler, "ROOT", root)
    assets = {}
    for name, (_, source, _, _) in compiler.ASSETS.items():
        target = root / source
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / source, target)
        assets[name] = compiler.sha(target.read_bytes())
    peers = [root.parent / (root.name + "-" + rid) for rid in ("reviewer-a", "reviewer-b")]
    for path in peers:
        path.mkdir()
    request = {
        "schema": compiler.SCHEMA, "package_id": "neutral-successor-fixture",
        "legacy_root": str(root), "asset_root": str(root),
        "output_root": str(root / ".temp/neutral-bundle"),
        "original_manifest": {"path": "future-manifest.json",
                              "sha256": compiler.sha((root / "future-manifest.json").read_bytes())},
        "original_instruction_plan": {"path": "instruction-plan.json",
                                     "sha256": compiler.sha((root / "instruction-plan.json").read_bytes())},
        "assets": assets,
        "reviewers": [{"reviewer_id": rid, "workdir": str(path)}
                      for rid, path in zip(("reviewer-a", "reviewer-b"), peers, strict=True)],
    }
    path = root / "authoring-request.json"
    def save_request():
        path.write_bytes(compiler.encode(request))
        return compiler.sha(path.read_bytes())
    return root, request, path, save_request, old_plan, old_manifest, put


def assemble_fixture(successor):
    root, request, path, pin, *_ = successor
    digest = pin()
    planned = compiler.prepare(path, digest)
    result = compiler.prepare(path, digest, write=True,
                              expected_plan_sha256=planned["plan_sha256"])
    for member in result["files"]:
        destination = root / member["path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((Path(request["output_root"]) / "files" / member["path"]).read_bytes())
    config = str(Path(result["future_manifest"]).parent / "freeze-config.json")
    invocation.rounds.freeze(root, config, result["future_manifest"])
    return digest, planned, result


def test_native_freeze_and_navigation_preserve_original_tuples(successor):
    root, _, path, _, old_plan, old_manifest, _ = successor
    old_raw = (root / "future-manifest.json").read_bytes()
    digest, planned, result = assemble_fixture(successor)
    readback = compiler.verify_frozen(path, digest, root, result["future_manifest"],
                                      planned["plan_sha256"])
    assert readback["original_members_verified"] == len(old_manifest["files"])
    assert readback["live_saves"] == 0
    assert readback["native_replay_still_required"] is True
    plan, frozen, _ = invocation.checked_plan(root, result["future_manifest"], result["future_plan"])
    assert frozen["cases"] == old_manifest["cases"]
    indexed = {m["path"]: m for m in frozen["files"]}
    for old in old_manifest["files"]:
        # Visibility is the sole intentional change to old instruction members.
        assert {k: v for k, v in indexed[old["path"]].items() if k != "visibility"} == {
            k: v for k, v in old.items() if k != "visibility"}
    assert set(old_plan["instruction_paths"]).isdisjoint(plan["read_paths"])
    neutral = [m for m in frozen["files"] if "/authoring/" in m["path"]]
    assert len(neutral) == 7
    assert all(m["visibility"] == "reviewer" and not m.get("evidence_ids") for m in neutral)
    assert set(plan["read_paths"]) == {compiler.PROTOCOL} | {
        m["path"] for m in frozen["files"] if m.get("visibility") == "reviewer"}
    assert (root / "future-manifest.json").read_bytes() == old_raw
    assert not (root / "reviews").exists()


@pytest.mark.parametrize("member", ["authority.txt", "evidence.txt"])
def test_original_scientific_member_drift_rejected_before_output(successor, member):
    root, request, path, pin, *_ = successor
    digest = pin()
    original_manifest = (root / "future-manifest.json").read_bytes()
    compiler.prepare(path, digest)
    (root / member).write_text("changed source meaning, same frozen evidence identifier")
    assert (root / "future-manifest.json").read_bytes() == original_manifest
    with pytest.raises(ValueError, match="Pinned input changed"):
        compiler.prepare(path, digest)
    assert not Path(request["output_root"]).exists()


@pytest.mark.parametrize("field", ["sha256", "role", "version", "evidence_ids"])
def test_frozen_original_member_tuple_rebinding_is_rejected(successor, field):
    root, _, path, _, _, _, _ = successor
    digest, planned, result = assemble_fixture(successor)
    target = root / result["future_manifest"]
    frozen = json.loads(target.read_text())
    member = next(m for m in frozen["files"] if m["path"] == "authority.txt")
    member[field] = {"sha256": "0" * 64, "role": "evidence", "version": "different",
                     "evidence_ids": ["different-id"]}[field]
    target.chmod(0o600)
    target.write_bytes(compiler.encode(frozen))
    with pytest.raises(ValueError, match="member tuple changed"):
        compiler.verify_frozen(path, digest, root, result["future_manifest"],
                               planned["plan_sha256"])


def test_changed_intake_asset_rejected_before_launch(successor):
    root, _, path, _, *_ = successor
    digest, planned, result = assemble_fixture(successor)
    member = next(m for m in result["files"] if m["path"].endswith("blank-spec.json"))
    (root / member["path"]).write_text("{}")
    with pytest.raises(ValueError, match="Intake bundle bytes changed"):
        compiler.verify_frozen(path, digest, root, result["future_manifest"],
                               planned["plan_sha256"])


def test_plan_is_read_only_and_wrong_reviewed_plan_cannot_write(successor):
    _, request, path, pin, *_ = successor
    digest = pin()
    result = compiler.prepare(path, digest)
    assert result["mutation"] is False
    assert not Path(request["output_root"]).exists()
    with pytest.raises(ValueError, match="Reviewed plan differs"):
        compiler.prepare(path, digest, write=True, expected_plan_sha256="0" * 64)
    assert not Path(request["output_root"]).exists()


def test_original_authority_fifo_cannot_block_or_create_output(successor):
    root, request, path, pin, *_ = successor
    digest = pin()
    target = root / "authority.txt"
    target.unlink()
    os.mkfifo(target)
    with pytest.raises((ValueError, OSError)):
        compiler.prepare(path, digest)
    assert not Path(request["output_root"]).exists()


def test_existing_bundle_is_never_overwritten(successor):
    _, request, path, pin, *_ = successor
    digest = pin()
    planned = compiler.prepare(path, digest)
    compiler.prepare(path, digest, write=True, expected_plan_sha256=planned["plan_sha256"])
    before = (Path(request["output_root"]) / "completion.json").read_bytes()
    with pytest.raises(ValueError, match="Preserve existing attempt"):
        compiler.prepare(path, digest, write=True, expected_plan_sha256=planned["plan_sha256"])
    assert (Path(request["output_root"]) / "completion.json").read_bytes() == before


def test_missing_original_member_and_duplicate_request_keys_refuse(successor):
    root, request, path, pin, *_ = successor
    digest = pin()
    (root / "authority.txt").unlink()
    with pytest.raises((ValueError, OSError)):
        compiler.prepare(path, digest)
    path.write_text('{"schema": "x", "schema": "x"}')
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        compiler.prepare(path, compiler.sha(path.read_bytes()))
    assert not Path(request["output_root"]).exists()


def test_blank_assets_have_no_judgments_or_proofs_and_sequence_is_explicit():
    spec = json.loads((ROOT / compiler.ASSETS["blank_spec"][1]).read_text())
    proofs = json.loads((ROOT / compiler.ASSETS["blank_proofs"][1]).read_text())
    template = json.loads((ROOT / compiler.ASSETS["instructions"][1]).read_text())
    assert len(spec["assessments"]) == 6
    assert all(a["category"] is None and not a["evidence_ids"] for a in spec["assessments"])
    assert spec["proofs"] == [] and spec["reviewer_identity"]["session_id"] == ""
    assert all(p["evidence_id"] == "" and p["support"] is None for p in proofs["templates"].values())
    text = template["text"]
    assert "author_m5_review_data_20261116.py" in text
    assert "Do not feed one case to the ten-case seal" in text
    assert "Stop this first-case stage" in text
    assert "Do not author the other nine" in text
    assert not invocation.LITERAL_PATH.search(
        __import__("re").sub(r"\{\{[a-z_]+\}\}", "", text))
