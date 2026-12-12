"""Regress full-run gating, physical triples and the distinction between census and inventory."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from measure_near_complete_group_originals_20261212 import (  # noqa: E402
    group_record,
    report,
    verify_saved,
    witness,
)


def test_saved_control_binds_each_occurrence_and_its_role(tmp_path):
    control = {"originals": [witness(1, "a", "d", {}), witness(2, "b", "e", {})]}
    path = tmp_path / "pilot.json"
    path.write_text(json.dumps(report("pilot", [control]), sort_keys=True, indent=2) + "\n")
    verify_saved(path, control)
    for field, value in (("ordinal", 3), ("row_sha256", "other"), ("census_role", "authored")):
        modified = {
            "originals": [control["originals"][0], dict(control["originals"][1], **{field: value})]
        }
        with pytest.raises(ValueError, match="Saved pilot"):
            verify_saved(path, modified)


def test_equal_group_size_cannot_hide_census_disagreement():
    group = dict(
        source="S",
        predicate="P",
        eligible=2,
        documented_or_reported=1,
        outside_documented_or_reported=1,
    )
    enrolled = {1: dict(occurrence_id="a", row_sha256="d", role="historical_only")}
    prior = witness(1, "a", "d", enrolled)
    with pytest.raises(ValueError, match="triple"):
        witness(1, "a", "changed", enrolled)
    outside = witness(2, "b", "e", enrolled)
    assert group_record(group, [prior, outside])["outside"] == 1
    with pytest.raises(ValueError, match="counts"):
        group_record(group, [outside, outside])
