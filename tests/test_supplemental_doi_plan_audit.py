"""Check independently verifiable lower bounds for record cover plans."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def verify(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("audit_supplemental_doi_plan_20261212").verify_certificate


def test_one_representative_can_cover_multiple_forced_keys(verify):
    raw = {"a": {1, 2}, "b": {2, 3}}
    stage = {"replacement": {"1": 2, "3": 2}, "single_choice": {"a": 2, "b": 2}}
    plan = {
        "record_for_key": {"a": 2, "b": 2},
        "records": [2],
        "reductions": [stage],
        "components": [],
        "lower_bound": 1,
        "upper_bound": 1,
        "optimal": True,
    }
    assert verify(raw, plan)["forced_by_round"] == [1]
    stage["replacement"]["1"] = 3
    with pytest.raises(ValueError, match="dominance"):
        verify(raw, plan)


def test_exact_component_rejects_a_smaller_feasible_cover(verify):
    raw = {"a": {1, 2}, "b": {2, 3}}
    part = {
        "keys": ["a", "b"],
        "disjoint_keys": ["a"],
        "records": [1, 3],
        "exact": True,
        "lower_bound": 2,
    }
    plan = {
        "record_for_key": {"a": 1, "b": 3},
        "records": [1, 3],
        "reductions": [],
        "components": [part],
        "lower_bound": 2,
        "upper_bound": 2,
        "optimal": True,
    }
    with pytest.raises(ValueError, match="smaller component"):
        verify(raw, plan)


def test_replacements_must_end_at_an_available_record(verify):
    raw = {"a": {1, 2}}
    plan = {
        "record_for_key": {"a": 1},
        "records": [1],
        "reductions": [{"replacement": {"1": 2, "2": 1}, "single_choice": {}}],
    }
    with pytest.raises(ValueError, match="cycle"):
        verify(raw, plan)
