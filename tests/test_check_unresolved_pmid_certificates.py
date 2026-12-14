"""Independently reject incomplete or non-disjoint physical witness certificates."""

import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize("fault", [None, "overlap", "missing", "non-neighbor", "unused", "represented"])
def test_physical_certificate(monkeypatch, fault):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    verifier = importlib.import_module("check_unresolved_pmid_certificates")
    neighbors = {1: {10, 11}, 2: {10, 20}, 3: {20, 21}, 4: {30}, 5: set()}
    cert = {
        "represented_pmids": [4], "without_eligible_original": [5], "reachable_missing_pmids": 3,
        "lower_bound": 2, "upper_bound": 2, "minimum_for_reachable_proved": True,
        "disjoint_neighborhood_pmids": [1, 3], "selected_ordinals": [10, 20],
        "pmid_to_selected_ordinal": {"1": 10, "2": 10, "3": 20},
    }
    if fault == "overlap":
        cert["disjoint_neighborhood_pmids"] = [1, 2]
    if fault == "missing":
        del cert["pmid_to_selected_ordinal"]["2"]
    if fault == "non-neighbor":
        cert["pmid_to_selected_ordinal"]["3"] = 10
    if fault == "unused":
        cert["selected_ordinals"].append(21)
    if fault == "represented":
        cert["represented_pmids"] = [3]
    if fault:
        with pytest.raises(ValueError):
            verifier.check_cohort(cert, neighbors, {4})
    else:
        result = verifier.check_cohort(cert, neighbors, {4})
        assert result["lower_neighborhood_ordinals"] == 4
        assert result["minimum_proved"]
