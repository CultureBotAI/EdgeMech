"""Census costs and duplicate candidate units for physical-ordinal covers."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def planner(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("cover_field_linked_doi_works_20261212")


def test_reuse_census_before_collapsing_equal_outside_sets(planner):
    result, proof = planner.cover({"a": {1, 10}, "b": {9, 10, 11}, "c": {10, 11}, "d": set()}, {1})
    assert result == {"a": 1, "b": 10, "c": 10}
    assert proof["additional_originals"] == proof["lower_bound"] == 1
    assert proof["candidate_originals"] == 3
    assert proof["existing_keys"] == 1


def test_all_weak_or_already_in_census_costs_zero(planner):
    result, proof = planner.cover({"a": {2}, "b": set()}, {2})
    assert result == {"a": 2}
    assert proof["exact"] and proof["additional_originals"] == 0


@pytest.mark.parametrize("label, ordinal", [("other", "7"), ("gained", "8"), ("retained", "")])
def test_fixed_classification_must_agree_with_source(planner, label, ordinal):
    roster = {"a": {"field_coverage": label, "chosen_ordinal": ordinal}}
    with pytest.raises(ValueError, match="field evidence for a"):
        planner.fixed_field_keys(roster, {"a": {7}})
