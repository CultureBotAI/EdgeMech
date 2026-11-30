"""Offline guards for the read-only import diagnostic (#220/#228)."""

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/inspect_invocation_import_runtime_20261130.py"
SPEC = importlib.util.spec_from_file_location("invocation_import_diagnostic", SCRIPT)
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)


def test_pinned_requires_exact_original_bytes(tmp_path):
    path = tmp_path / "input.json"
    raw = b'{"original":true}\n'
    path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    assert helper.pinned(path, digest) == raw
    path.write_bytes(b'{"original":false}\n')
    with pytest.raises(ValueError, match="hash changed"):
        helper.pinned(path, digest)


@pytest.mark.parametrize("kind", ["symlink", "fifo", "directory"])
def test_nonregular_input_is_refused_before_read(tmp_path, kind):
    path = tmp_path / "input"
    if kind == "symlink":
        target = tmp_path / "original"
        target.write_bytes(b"retained")
        path.symlink_to(target)
    elif kind == "fifo":
        os.mkfifo(path)
    else:
        path.mkdir()
    with pytest.raises(ValueError, match="regular nonsymlink"):
        helper.pinned(path, "0" * 64)


def test_real_metadata_discovery_counts_the_duplicate_path(tmp_path, monkeypatch):
    source = tmp_path / "src"
    metadata = source / "synthetic_example.egg-info"
    metadata.mkdir(parents=True)
    (metadata / "PKG-INFO").write_text("Metadata-Version: 2.1\nName: synthetic-example\nVersion: 1\n")
    original = importlib.metadata.distributions
    paths = [str(source)]
    monkeypatch.setattr(importlib.metadata, "distributions", lambda: original(path=paths))
    monkeypatch.setattr(helper.subprocess, "check_output", lambda *a, **k: "head\n")

    def runtime(*_):
        records = []
        for dist in importlib.metadata.distributions():
            records.append({
                "name": dist.metadata.get("Name", "").lower(), "version": dist.version,
                "metadata": {name: hashlib.sha256((dist.read_text(name) or "").encode()).hexdigest()
                             for name in ("RECORD", "direct_url.json")},
            })
        records.sort(key=lambda row: json.dumps(row, sort_keys=True))
        return {"distributions_sha256": hashlib.sha256(
            json.dumps(records, sort_keys=True).encode()).hexdigest()}

    worker = SimpleNamespace(
        hashlib=hashlib, HELPER=SCRIPT, digest=lambda _: "digest",
        child_environment=lambda _: {}, runtime_bindings=runtime,
        repository_bindings=lambda _: {}, RUNTIME_KEYS=("distributions_sha256",),
    )
    receipt = {"codex_path": "unused-native-path", **runtime()}
    before = helper.observation(worker, tmp_path, receipt)
    paths.insert(0, str(source))
    duplicated = helper.observation(worker, tmp_path, receipt)
    paths.pop(0)
    restored = helper.observation(worker, tmp_path, receipt)
    assert before["distribution_count"] == restored["distribution_count"] == 1
    assert duplicated["distribution_count"] == 2
    assert duplicated["distributions"][0] == duplicated["distributions"][1]
    assert set(duplicated["receipt_differences"]) == {"distributions_sha256"}
    assert before["receipt_differences"] == restored["receipt_differences"] == {}


def test_wrong_source_pin_stops_before_any_original_import(tmp_path, monkeypatch):
    root = tmp_path / "clone"
    sources = root / "scripts/adhoc"
    sources.mkdir(parents=True)
    receipt = root / "receipt.json"
    raw = b'{"git_head":"original"}'
    receipt.write_bytes(raw)
    (sources / "run_m5_review_worker_20261116.py").write_text("original")
    monkeypatch.setattr(sys, "prefix", str(root / ".venv"))
    monkeypatch.setattr(sys, "argv", [
        str(SCRIPT), "--root", str(root), "--head", "original",
        "--receipt", str(receipt), "--receipt-sha256", hashlib.sha256(raw).hexdigest(),
        "--launcher-sha256", "0" * 64, "--invocation-sha256", "0" * 64,
        "--round-sha256", "0" * 64,
    ])
    monkeypatch.setattr(helper.importlib, "import_module",
                        lambda *_: pytest.fail("Original module imported before source guards"))
    with pytest.raises(ValueError, match="hash changed"):
        helper.main()
