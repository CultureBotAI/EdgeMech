"""Regress the #708 public authorship and physical-release join (December 2026)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import compare_public_census_projection_20261210 as audit  # noqa: E402


def inputs(already=False, historical=False):
    previous = {"observed_authored_across_hosts": 167, "observed_authored_or_historical_across_hosts": 654,
                "m1_versioned": 142, "distinct_new_native_local_only": 13}
    physical = {"comparison_sha256": audit.PREDECESSOR[1], "additional_assessments_verified": 0,
                "verified_originals_before": 167, "rows": [{"ordinal": 1, "occurrence_id": "id",
                "row_sha256": "a" * 64, "eligible": True, "historical_overlap": historical,
                "frozen_overlap": False, "already_observed": already}]}
    cases = {1: {"ordinal": 1, "occurrence_id": "id", "artifact_status": "PASS", "source_extent": "UNKNOWN"}}
    return previous, physical, cases


@pytest.mark.parametrize("already,historical,authored,union", [
    (False, False, 168, 655), (False, True, 168, 654), (True, False, 167, 654), (True, True, 167, 654),
])
def test_scoped_and_deduplicated_addition(already, historical, authored, union):
    receipt = audit.summarize(*inputs(already, historical), {})
    assert receipt["observed_authored_across_hosts"] == authored
    assert receipt["observed_authored_or_historical_across_hosts"] == union
    assert receipt["previous_versioned_six_axis"] == 155
    assert receipt["new_versioned_six_axis"] == receipt["new_formal_credit"] == 0
    assert receipt["private_assessor_files_reopened"] == 0
    assert receipt["rows"][0]["source_extent"] == "UNKNOWN"


@pytest.mark.parametrize("field,bad", [("eligible", False), ("occurrence_id", "another"), ("ordinal", 2)])
def test_release_row_must_agree(field, bad):
    previous, physical, cases = inputs()
    physical["rows"][0][field] = bad
    with pytest.raises(ValueError):
        audit.summarize(previous, physical, cases, {})


def test_refuse_duplicate_unknown_or_empty_request(tmp_path):
    for requested in ([], [1], [5924024, 5924024]):
        with pytest.raises(ValueError):
            audit.public_rows(tmp_path, requested)


def test_unpublished_occurrence_id_has_explicit_physical_origin():
    previous, physical, cases = inputs()
    del cases[1]["occurrence_id"]
    with pytest.raises(ValueError, match="derived occurrence"):
        audit.summarize(previous, physical, cases, {})
    cases[1]["occurrence_id_source"] = audit.PHYSICAL_ID_SOURCE
    row = audit.summarize(previous, physical, cases, {})["rows"][0]
    assert row["occurrence_id"] == "id"
    assert row["occurrence_id_source"] == audit.PHYSICAL_ID_SOURCE
