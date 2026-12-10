"""Verify predecessor preservation, new-source joins and uniqueness in the Task65 census."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def join(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    h = importlib.import_module("extend_public_assessment_census_20261210")
    n = h.TASK65[0]
    prior = {
        "predecessor_sha256": h.PREDECESSOR[1],
        "rows": [{"ordinal": k, "occurrence_id": str(k)} for k in h.NINETEEN],
        "previous_authored": 167,
        "observed_authored_across_hosts": 186,
        "observed_authored_or_historical_across_hosts": 673,
        "previous_versioned_six_axis": 155,
        "new_versioned_six_axis": 0,
        "public_sources_sha256": {},
    }
    physical = {
        "comparison_sha256": h.PREDECESSOR[1],
        "verified_originals_before": 167,
        "additional_assessments_verified": 0,
        "rows": [
            {
                "ordinal": n,
                "occurrence_id": str(n),
                "eligible": True,
                "already_observed": False,
                "historical_overlap": False,
                "frozen_overlap": False,
            }
        ],
    }
    selected = {n: {"ordinal": n, "artifact_status": "PASS", "process_status": "UNKNOWN"}}
    return h, prior, physical, selected


def test_additive_result_preserves_source_qualifications_and_prior_objects(join):
    h, prior, physical, selected = join
    result = h.extend(prior, physical, selected)
    assert result["rows"][:-1] == prior["rows"]
    assert result["rows"][-1]["process_status"] == "UNKNOWN"
    assert result["observed_authored_across_hosts"] == 187
    assert result["verified_six_axis"] == 155
    assert result["observed_authored_or_historical_across_hosts"] == 674
    assert result["new_formal_credit"] == 0
    physical["rows"][0]["historical_overlap"] = True
    assert (
        h.extend(prior, physical, selected)["observed_authored_or_historical_across_hosts"] == 673
    )


@pytest.mark.parametrize(
    "field,value",
    [("already_observed", True), ("eligible", False), ("occurrence_id", "old"), ("ordinal", 5)],
)
def test_join_rejects_conflicting_source_and_membership(join, field, value):
    h, prior, physical, selected = join
    prior["rows"][0]["occurrence_id"] = "old"
    physical["rows"][0][field] = value
    with pytest.raises(ValueError):
        h.extend(prior, physical, selected)
