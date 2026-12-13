"""Regression checks for physical occurrence versus original/DOI-pair coverage."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("count_remaining_field_pairs_20261213")


def test_partial_complete_and_duplicate_physical_originals(audit):
    inputs = [
        (1, "one", "a", "F", 1),
        (2, "two", "b", "P", 1),
        (3, "three", "c", "P", 1),
        (3, "three", "c", "U", 1),
        (4, "four", "d", "A", 0),
        (5, "five", "e", "F", 0),
    ]
    counts = {"N": (0, 0, 0), "A": (1, 0, 0), "F": (2, 1, 1), "P": (2, 2, 1), "U": (1, 1, 0)}
    result = audit.summarize(inputs, set(counts), counts, {1: ("one", "a"), 2: ("two", "b")})
    assert all(c["doi_keys"] == 1 for c in result["by_work"].values())
    assert result["totals"]["outside_census"] == 2
    assert result["qualifying_distinct_outside"] == 1
    assert result["by_work"]["partial"]["outside_census"] == 1
    assert result["by_work"]["complete"]["indexed_pairs"] == 2


def test_wrong_per_work_total_is_rejected(audit):
    with pytest.raises(ValueError, match="per-work report"):
        audit.summarize([(1, "one", "a", "F", 1)], {"F"}, {"F": (1, 1, 0)}, {1: ("one", "a")})
