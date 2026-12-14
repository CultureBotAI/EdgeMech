"""The shape of a deposited cell supplies a lead, including when its label disagrees."""

import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("DQ987877", "accession_syntax"),
        ("AB576125.1", "accession_syntax"),
        ("60.2", "numeric_0_to_100"),
        ("200233", "other_numeric"),
        ("accession DQ987877", "other_text"),
        ("DQ987877 and AB576125", "other_text"),
        ("NA", "empty_or_na"),
    ],
)
def test_whole_cell_syntax(monkeypatch, value, expected):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("audit_figshare_accession_gc_columns_20261214")
    assert reader.cell_format(value) == expected
