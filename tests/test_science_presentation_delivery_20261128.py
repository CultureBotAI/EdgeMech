"""Offline native delivery-to-builder integration and durable refusal boundaries."""
from __future__ import annotations

import copy
import importlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from test_calibration_round import round_inputs as round_inputs
from test_science_package_builder_20261128 import package as package
from test_science_presentation_integration_20261128 import (
    presentation_package as presentation_package,
)

d = importlib.import_module("deliver_science_presentations_20261128")
base, p = d.base, d.p


@pytest.fixture
def delivery(presentation_package, monkeypatch):
    root, build, build_pin, projections = presentation_package
    target = root / d.HELPER
    target.write_bytes(Path(d.__file__).read_bytes())
    monkeypatch.setattr(d, "__file__", str(target))
    monkeypatch.setattr(d, "ROOT", root)
    monkeypatch.setattr(d, "SOURCE_BINDING",
                        base.source_binding.SourceBinding(vars(d), d.SOURCE_HELPERS))
    spec = {"schema": d.SCHEMA, "delivery_id": "synthetic-delivery-20261128",
            "output": ".temp/synthetic-delivery-20261128/presentation-inputs",
            "expected_runtime_head": "a" * 40,
            "source_manifest": build["source_manifest"], "projections": projections}
    def pin():
        (root / "delivery.json").write_text(json.dumps(spec))
        return base.binding(root, "delivery.json")["sha256"]
    return root, spec, pin, build, build_pin


def run(delivery, write=True):
    root, _, pin, _, _ = delivery
    return d.deliver(root, "delivery.json", pin(), write=write)


def test_exact_private_delivery_and_actual_native_initial_builder(delivery):
    root, spec, _, build, build_pin = delivery
    original = {pin["path"]: p.pinned(root, pin) for pin in (
        spec["source_manifest"], *(entry["view"] for entry in spec["projections"]))}
    plan = run(delivery, False)
    assert not (root / spec["output"]).exists()
    assert plan["scientific_authorization"] is False
    result = run(delivery)
    assert result["status"] == "PRESENTATIONS_DELIVERED_NOT_PACKAGE_OR_SCIENCE_READY"
    assert result["production_coverage"] == result["live_saves"] == result["scoring_runs"] == 0
    assert result["scientific_authorization"] is False
    assert base.document(root, spec["output"] + "/completion.json") == result
    assert all((root / path).read_bytes() == raw for path, raw in original.items())
    for entry, view in zip(spec["projections"], result["views"], strict=True):
        assert p.pinned(root, entry["view"]) == p.pinned(root, view)
        assert (root / view["path"]).stat().st_mode & 0o777 == 0o400
    preview = p.parsed(p.pinned(root, result["contract_preview"]))
    validation = p.validate(root, p.pinned(root, result["contract_preview"]))
    assert len(validation["coverage"]) == 10
    assert all(set(values) == {"authority", "paper"} for values in validation["coverage"].values())
    assert "round_id" not in preview and "cohort_id" not in preview
    assert preview["scope"] == "presentation_contract_only_not_a_calibration_package"
    assert not (root / "reviews").exists()
    build["presentations"] = {key: result[key] for key in ("receipt", "directory")}
    build["reviewer_evidence_paths"] = []
    actual = base.assemble(root, "build-spec.json", build_pin(), write=True)
    _, manifest, _ = base.invocation.checked_plan(root, actual["manifest"]["path"],
                                                 actual["instructions"]["path"])
    assert len(manifest["cases"]) == 10
    assert actual["live_saves"] == actual["scoring_runs"] == actual["production_coverage"] == 0
    assert actual["scientific_authorization"] is False
    source = base.document(root, spec["source_manifest"]["path"])
    assert {k: v for k, v in manifest["cases"][0].items() if k != "reviewer_view_path"} == {
        k: v for k, v in source["cases"][0].items() if k != "reviewer_view_path"}
    assert all((root / path).read_bytes() == raw for path, raw in original.items())


def test_decimal_token_is_preserved_in_case_metadata_and_copied_view(delivery):
    root, spec, _, _, _ = delivery
    source_path = root / spec["source_manifest"]["path"]
    source = source_path.read_text()
    source_path.write_text(source.replace('"case_id": "first-01"',
        '"source_fraction": 1.0000000000000000001, "case_id": "first-01"', 1))
    spec["source_manifest"] = base.binding(root, spec["source_manifest"]["path"])
    result = run(delivery)
    preview_raw = p.pinned(root, result["contract_preview"])
    assert b'"source_fraction":1.0000000000000000001' in preview_raw
    assert p.validate(root, preview_raw)["coverage"]
    for entry, pin in zip(spec["projections"], result["views"], strict=True):
        assert p.pinned(root, entry["view"]) == p.pinned(root, pin)


@pytest.mark.parametrize("change", [
    "mode", "view-value", "original", "manifest", "runtime-head", "extra-key",
    "output-public", "output-traversal", "source-id", "repeated-source", "overlap",
])
def test_invalid_input_refuses_before_reservation(delivery, change):
    root, spec, _, _, _ = delivery
    if change == "mode":
        spec["projections"][0]["mode"] = "arbitrary-redaction"
    elif change == "view-value":
        pin = spec["projections"][1]["view"]
        data = base.document(root, pin["path"])
        data["limits"] = ["Synthetic replacement of original evidence"]
        (root / pin["path"]).write_text(json.dumps(data))
        spec["projections"][1]["view"] = base.binding(root, pin["path"])
    elif change == "original":
        (root / spec["projections"][0]["source_path"]).write_bytes(b"changed")
    elif change == "manifest":
        (root / spec["source_manifest"]["path"]).write_bytes(b"changed")
    elif change == "runtime-head":
        spec["expected_runtime_head"] = "b" * 40
    elif change == "extra-key":
        spec["approved"] = True
    elif change == "output-public":
        spec["output"] = "published"
    elif change == "output-traversal":
        spec["output"] = ".temp/../outside"
    elif change == "source-id":
        spec["delivery_id"] = base.document(root, spec["source_manifest"]["path"])["round_id"]
        spec["output"] = f".temp/{spec['delivery_id']}/presentation-inputs"
    elif change == "repeated-source":
        spec["projections"].append(copy.deepcopy(spec["projections"][0]))
    else:
        source = base.document(root, spec["source_manifest"]["path"])
        source["files"].append({"path": spec["output"] + "/must-remain-original.txt",
                                "role": "provenance", "sha256": "f" * 64})
        (root / spec["source_manifest"]["path"]).write_text(json.dumps(source))
        spec["source_manifest"] = base.binding(root, spec["source_manifest"]["path"])
    with pytest.raises((ValueError, OSError)):
        run(delivery)
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("kind", ["fifo", "directory", "symlink", "missing"])
@pytest.mark.parametrize("which", ["specification", "source", "view"])
def test_nonregular_inputs_fail_without_delivery(delivery, kind, which):
    root, spec, pin, _, _ = delivery
    expected = pin()
    name = {"specification": "delivery.json", "source": spec["projections"][0]["source_path"],
            "view": spec["projections"][0]["view"]["path"]}[which]
    path = root / name
    path.unlink()
    if kind == "fifo":
        os.mkfifo(path)
    elif kind == "directory":
        path.mkdir()
    elif kind == "symlink":
        path.symlink_to(root / spec["source_manifest"]["path"])
    with pytest.raises((ValueError, OSError)):
        d.deliver(root, "delivery.json", expected, write=True)
    assert not (root / spec["output"]).exists()


def test_duplicate_key_and_output_dangling_symlink_are_refused(delivery):
    root, spec, pin, _, _ = delivery
    pin()
    (root / "delivery.json").write_text('{"schema":"one","schema":"two"}')
    with pytest.raises(ValueError, match="duplicate"):
        d.deliver(root, "delivery.json", base.binding(root, "delivery.json")["sha256"], write=True)
    output = root / spec["output"]
    output.parent.mkdir(parents=True)
    output.symlink_to(root / "missing")
    with pytest.raises(ValueError):
        run(delivery)
    assert output.is_symlink()


@pytest.mark.parametrize("which", ["driver", "adapter", "inventory", "owner"])
def test_runtime_or_owner_change_refuses_before_reservation(delivery, monkeypatch, which):
    root, spec, _, _, _ = delivery
    if which in {"driver", "adapter"}:
        (root / (d.HELPER if which == "driver" else p.HELPER)).write_text("# changed\n")
    elif which == "inventory":
        inventory = base.worker.execution_inventory
        monkeypatch.setattr(base.worker, "execution_inventory",
                            lambda root: [v for v in inventory(root) if v["path"] != d.HELPER])
    else:
        monkeypatch.setattr(d.os, "getuid", lambda: root.stat().st_uid + 1)
    with pytest.raises(ValueError):
        run(delivery)
    assert not (root / spec["output"]).exists()


@pytest.mark.parametrize("stage", ["copy", "receipt", "validation", "completion", "after-completion"])
def test_copy_or_late_input_failure_retains_attempt_and_never_retries(delivery, monkeypatch, stage):
    root, spec, _, _, _ = delivery
    original = base.persist
    trigger = {"copy": "views/001.json", "receipt": "presentation-receipt.json",
               "validation": "native-validation.json", "completion": "completion.json",
               "after-completion": "completion.json"}[stage]
    def persist(root, output, name, *args, **kwargs):
        if name == trigger and stage != "after-completion":
            raise OSError("synthetic injected write failure")
        result = original(root, output, name, *args, **kwargs)
        if name == trigger:
            (root / spec["projections"][0]["view"]["path"]).write_bytes(b"late drift")
        return result
    monkeypatch.setattr(base, "persist", persist)
    with pytest.raises((OSError, ValueError)):
        run(delivery)
    output = root / spec["output"]
    assert (output / "delivery-plan.json").is_file()
    assert (output / "failure.json").is_file()
    assert (output / "completion.json").exists() == (stage == "after-completion")
    before = {str(x): x.read_bytes() for x in output.rglob("*") if x.is_file()}
    with pytest.raises((ValueError, OSError)):
        run(delivery)
    assert before == {str(x): x.read_bytes() for x in output.rglob("*") if x.is_file()}


def test_source_drift_after_reservation_stops_before_view_copy(delivery, monkeypatch):
    root, spec, _, _, _ = delivery
    original = base.persist
    def persist(root, output, name, *args, **kwargs):
        result = original(root, output, name, *args, **kwargs)
        if name == "delivery-plan.json":
            (root / spec["projections"][0]["source_path"]).write_bytes(b"late source")
        return result
    monkeypatch.setattr(base, "persist", persist)
    with pytest.raises(ValueError):
        run(delivery)
    assert not (root / spec["output"] / "views").exists()
    assert (root / spec["output"] / "failure.json").is_file()


def test_two_concurrent_writers_have_one_success_and_preserve_result(delivery, monkeypatch):
    root, spec, pin, _, _ = delivery
    expected = pin()
    original, barrier = base.reserve, Barrier(2)
    def reserve(root, output):
        barrier.wait(timeout=5)
        return original(root, output)
    monkeypatch.setattr(base, "reserve", reserve)
    def invoke():
        try:
            return d.deliver(root, "delivery.json", expected, write=True)["status"]
        except (OSError, ValueError) as error:
            return type(error).__name__
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: invoke(), range(2)))
    assert results.count("PRESENTATIONS_DELIVERED_NOT_PACKAGE_OR_SCIENCE_READY") == 1
    assert (root / spec["output"] / "completion.json").is_file()
    assert not (root / spec["output"] / "failure.json").exists()


def test_encoder_preserves_numeric_kind_and_rejects_token_injection():
    values = p.parsed(b'{"i":100,"d":1.00,"negative":-0.0,"exp":1e-2,"b":true}')
    assert p.same(p.parsed(d.encoded(values)), values)
    value = p.projection.Number("1", "integer")
    value.token = '1,"injected":true'
    with pytest.raises(ValueError):
        d.encoded({"x": value})

