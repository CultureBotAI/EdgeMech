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
