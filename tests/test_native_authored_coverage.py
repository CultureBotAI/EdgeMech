"""Regressions for native authoring depth and original identity reconciliation, 2026-12-10."""

import hashlib
import os
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
sys.path.insert(0, str(SCRIPTS))
import project_native_authored_coverage_20261210 as native  # noqa: E402
import reconcile_native_authored_coverage_20261210 as coverage  # noqa: E402


def test_native_depth_is_recorded_without_coding_narratives():
    narrative = {axis: {"finding": "Authored finding", "limit": "Scoped"} for axis in native.AXES}
    assert native.classify({"axes": narrative}) == ("authored_narrative", "/axes", {})
    labels = {axis: {"category": "Unmapped native label", "basis": "Authored basis"} for axis in native.AXES}
    assert native.classify({"assessments": labels}) == (
        "authored_categories", "/assessments", dict.fromkeys(native.AXES, "Unmapped native label")
    )
    narrative["claim"]["category"] = "partial"
    with pytest.raises(ValueError, match="Mixed"):
        native.classify({"axes": narrative})


def test_missing_evidence_and_all_six_unperformed_stay_separate():
    assert native.classify({"source": "receipt"}) == ("source_or_model_preparation", None, {})
    assert native.classify({"axes": dict.fromkeys(native.AXES)}) == ("refused_unperformed", "/axes", {})
    with pytest.raises(ValueError, match="Missing"):
        native.classify({"axes": {"claim": None}})
    with pytest.raises(ValueError, match="More than one"):
        native.classify({"axes": {}, "six_axes": {}})


def test_changed_source_and_unpinned_projection_are_refused(tmp_path):
    data = b'{"receipt":"old"}'
    path = tmp_path / "source"
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    assert native.checked(tmp_path, "source", digest) == data
    path.write_bytes(b'{"receipt":"new"}')
    with pytest.raises(ValueError, match="changed"):
        native.checked(tmp_path, "source", digest)
    with pytest.raises(ValueError):
        coverage.reconcile(tmp_path, tmp_path, path, "canary")


def test_output_is_exclusive(tmp_path):
    path = tmp_path / "report.json"
    coverage.publish(path, {"zero": 0})
    before = path.read_bytes()
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        coverage.publish(path, {"zero": 1})
    assert path.read_bytes() == before


@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_same_bytes_on_replacement_inode_do_not_confirm_publication(tmp_path, monkeypatch, mode):
    original_link = os.link

    def replace_after_link(source, destination):
        original_link(source, destination)
        replacement = tmp_path / "replacement"
        replacement.write_bytes(Path(source).read_bytes())
        replacement.chmod(mode)
        replacement.replace(destination)

    monkeypatch.setattr(os, "link", replace_after_link)
    with pytest.raises(ValueError, match="private|inode"):
        coverage.publish(tmp_path / "report.json", {"zero": 0})
