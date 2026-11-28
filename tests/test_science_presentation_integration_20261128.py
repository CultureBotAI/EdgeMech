"""Offline native builder/round/invocation boundaries for ID-free presentations."""

import copy
import json
import os

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_science_evidence_views_20261128 import catalogue, owner
from test_science_package_builder_20261128 import builder
from test_science_package_builder_20261128 import package as package


def put(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.chmod(0o600)
    data = value if isinstance(value, bytes) else json.dumps(value).encode()
    target.write_bytes(data)
    return builder.binding(root, path)


@pytest.fixture
def presentation_package(package):
    root, spec, spec_pin = package
    source = builder.document(root, spec["source_manifest"]["path"])
    projections = []
    for path, fixture, mode in (
        ("authority.txt", owner, builder.rounds.presentations.projection.OWNER_METHOD),
        ("evidence.txt", catalogue, builder.rounds.presentations.projection.CATALOGUE),
    ):
        original, payload = fixture()
        source_pin = put(root, path, original)
        for pin in source["files"]:
            if pin["path"] == path:
                pin["sha256"] = source_pin["sha256"]
        projections.append({"source_path": path, "view": put(root, "presentation/" + path + ".json", payload),
                            "mode": mode})
    spec["source_manifest"] = put(root, spec["source_manifest"]["path"], source)
    receipt, directory = builder.rounds.presentations.compose(root, spec["source_manifest"], projections)
    spec["schema"] = builder.PRESENTATION_SCHEMA
    spec["reviewer_evidence_paths"] = []
    spec["presentations"] = {
        "receipt": put(root, "presentation/receipt.json", receipt),
        "directory": put(root, "presentation/directory.json", directory)}
    return root, spec, spec_pin, projections


def test_native_initial_assembly_has_original_ids_and_replayed_presentations(presentation_package):
    root, spec, spec_pin, _ = presentation_package
    source = builder.document(root, spec["source_manifest"]["path"])
    result = builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    plan, manifest, _ = builder.invocation.checked_plan(root, result["manifest"]["path"],
                                                       result["instructions"]["path"])
    assert manifest["schema"] == builder.rounds.presentations.MANIFEST_SCHEMA
    original_ids = {eid: (pin["path"], pin["sha256"], pin["role"], pin.get("version"))
                    for pin in source["files"] for eid in pin.get("evidence_ids", [])}
    current_ids = {eid: (pin["path"], pin["sha256"], pin["role"], pin.get("version"))
                   for pin in manifest["files"] for eid in pin.get("evidence_ids", [])}
    assert original_ids == current_ids
    assert "authority.txt" not in plan["read_paths"] and "evidence.txt" not in plan["read_paths"]
    assert "presentation/directory.json" in plan["read_paths"]
    assert "presentation/authority.txt.json" in plan["read_paths"]
    assert "presentation/receipt.json" not in plan["read_paths"]
    replay = builder.rounds.verify(root, result["manifest"]["path"])
    assert len(replay["packet_replay"]) == 10
    assert all(set(values) == {"authority", "paper"} for values in
               replay["evidence_presentations"]["coverage"].values())
    assert result["scientific_authorization"] is False and result["live_saves"] == 0
    assert result["scoring_runs"] == result["production_coverage"] == 0
    assert not (root / "reviews").exists()


@pytest.mark.parametrize("change", ["value", "receipt", "directory", "visible-original", "legacy"])
@pytest.mark.parametrize("write", [False, True])
def test_presentation_refusal_before_any_package_reservation(presentation_package, change, write):
    root, spec, spec_pin, projections = presentation_package
    if change == "value":
        path = projections[0]["view"]["path"]
        payload = builder.document(root, path)
        payload["limits"] = ["All original execution established."]
        put(root, path, payload)
    elif change == "receipt":
        receipt = builder.document(root, spec["presentations"]["receipt"]["path"])
        receipt["entries"][0]["cases"] = []
        spec["presentations"]["receipt"] = put(root, "presentation/receipt.json", receipt)
    elif change == "directory":
        directory = builder.document(root, spec["presentations"]["directory"]["path"])
        directory["expected_answer"] = "Synthetic prohibited guidance"
        spec["presentations"]["directory"] = put(root, "presentation/directory.json", directory)
    elif change == "visible-original":
        spec["reviewer_evidence_paths"] = ["authority.txt"]
    else:
        spec["schema"] = builder.SCHEMA
    with pytest.raises(ValueError):
        builder.assemble(root, "build-spec.json", spec_pin(), write=write)
    assert not (root / spec["output"]).parent.exists()
    assert all(not builder.invocation.absolute(s["workdir"]).exists() for s in spec["reviewers"])


@pytest.mark.parametrize("boundary", ["verify", "checked_plan"])
def test_rehashed_view_refuses_at_native_entry_and_readback(presentation_package, boundary):
    root, spec, spec_pin, projections = presentation_package
    result = builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    path = projections[1]["view"]["path"]
    changed = put(root, path, (root / path).read_bytes() + b"\n")
    manifest = builder.document(root, result["manifest"]["path"])
    for pin in manifest["files"]:
        if pin["path"] == path:
            pin["sha256"] = changed["sha256"]
    put(root, result["manifest"]["path"], manifest)
    with pytest.raises(ValueError):
        if boundary == "verify":
            builder.rounds.verify(root, result["manifest"]["path"])
        else:
            builder.invocation.checked_plan(root, result["manifest"]["path"],
                                            result["instructions"]["path"])


def test_view_drift_between_plan_and_reservation_creates_no_output(presentation_package, monkeypatch):
    root, spec, spec_pin, projections = presentation_package
    original = builder.verify_before_finish
    def changed(root, planned):
        path = projections[0]["view"]["path"]
        put(root, path, (root / path).read_bytes() + b"\n")
        return original(root, planned)
    monkeypatch.setattr(builder, "verify_before_finish", changed)
    with pytest.raises(ValueError):
        builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    assert not (root / spec["output"]).parent.exists()


def test_post_reservation_failure_keeps_partial_attempt_without_success_receipt(presentation_package, monkeypatch):
    root, spec, spec_pin, projections = presentation_package
    original = builder.rounds.freeze
    def changed(root, config, output):
        result = original(root, config, output)
        path = projections[0]["view"]["path"]
        put(root, path, (root / path).read_bytes() + b"\n")
        return result
    monkeypatch.setattr(builder.rounds, "freeze", changed)
    with pytest.raises(ValueError):
        builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    assert (root / spec["output"] / "initial-manifest.json").is_file()
    assert not (root / spec["output"] / "assembly-receipt.json").exists()
    with pytest.raises(ValueError, match="Output exists"):
        builder.assemble(root, "build-spec.json", spec_pin(), write=True)


@pytest.mark.parametrize("remove_pins", [False, True])
def test_legacy_freeze_cannot_ignore_new_semantics(presentation_package, remove_pins):
    root, spec, spec_pin, _ = presentation_package
    builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    config = builder.document(root, spec["output"] + "/freeze-config.json")
    config.pop("manifest_schema")
    if remove_pins:
        config.pop("presentations")
    put(root, "invalid-legacy-config.json", config)
    with pytest.raises(ValueError):
        builder.rounds.freeze(root, "invalid-legacy-config.json", "invalid-legacy-manifest.json")
    assert not (root / "invalid-legacy-manifest.json").exists()


def test_generated_prompt_names_only_visible_directory(presentation_package):
    root, spec, spec_pin, _ = presentation_package
    result = builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    plan, manifest, bindings = builder.invocation.checked_plan(root, result["manifest"]["path"],
                                                              result["instructions"]["path"])
    templates = builder.invocation.instruction_templates(root, plan)
    prompt = builder.invocation.generated_prompt(plan, manifest, plan["sessions"][0], bindings, templates)
    assert b"presentation/directory.json" in prompt
    assert b"presentation/receipt.json" not in prompt
    assert b"/private/synthetic" not in prompt and b"synthetic-request-id" not in prompt


def test_typed_phase_requires_unchanged_presentation_bindings_before_results(presentation_package):
    root, spec, spec_pin, _ = presentation_package
    result = builder.assemble(root, "build-spec.json", spec_pin(), write=True)
    original = builder.document(root, result["manifest"]["path"])
    files = {pin["path"]: copy.deepcopy(pin) for pin in original["files"]}
    files[result["manifest"]["path"]] = {**result["manifest"], "role": "initial_manifest",
                                         "visibility": "coordinator_only"}
    plan = {"manifest_path": "future-phase.json", "adjudication": {
        "schema": builder.invocation.ADJUDICATION_SCHEMA,
        "initial_manifest": result["manifest"], "runtime_git_head": "a" * 40,
        "reviewers": [], "comparison": {}}}
    changed = copy.deepcopy(original)
    changed["presentations"]["directory"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="presentation bindings"):
        builder.invocation.adjudication_inputs(root, plan, changed, files)
    # Positive binding reaches the subsequent, unchanged two-reviewer boundary.
    with pytest.raises(ValueError, match="exactly two original reviewers"):
        builder.invocation.adjudication_inputs(root, plan, original, files)


def test_generic_round_reader_retains_empty_stderr_but_refuses_fifo(package):
    root, _, _ = package
    put(root, "empty-stderr", b"")
    assert builder.rounds.input_bytes(root, "empty-stderr") == b""
    os.mkfifo(root / "nonregular-input")
    with pytest.raises(ValueError):
        builder.rounds.input_bytes(root, "nonregular-input")
