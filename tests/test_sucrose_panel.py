"""Check that a neighboring fructose mark cannot count as a sucrose phenotype."""

import importlib
from pathlib import Path

import pytest


def test_rightmost_column(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    reader = importlib.import_module("read_sucrose_panel_20261210")
    assert reader.read_cell("1        1", 9)
    assert not reader.read_cell("1", 9)
    with pytest.raises(ValueError, match="Unexpected"):
        reader.read_cell("1        1  1", 9)


def test_identical_report_requires_private_output(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    reader = importlib.import_module("read_sucrose_panel_20261210")
    out = tmp_path / "output.json"
    result = {"rows": []}
    sha = reader.publish_report(out, result)
    assert reader.publish_report(out, result) == sha
    out.chmod(0o644)
    with pytest.raises(ValueError, match="0600"):
        reader.publish_report(out, result)
