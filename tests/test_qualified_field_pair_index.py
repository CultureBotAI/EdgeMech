"""The physical citation pilot rejects an empty DOI before reading the full inputs."""

import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize("selector", ["", "   "])
def test_empty_selector_cannot_start_full_index(monkeypatch, tmp_path, selector):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    builder = importlib.import_module("build_qualified_field_pair_index")
    with pytest.raises(ValueError, match="selector must contain a DOI"):
        builder.build(tmp_path, tmp_path / "missing.tsv", tmp_path / "index.sqlite", selector)
    assert not (tmp_path / "index.sqlite").exists()
