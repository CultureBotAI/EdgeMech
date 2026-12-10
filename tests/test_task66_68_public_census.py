"""Preserve eligibility, deduplication and uncertain review metadata in the census."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from reconcile_task66_68_public_census_20261210 import join  # noqa: E402


def physical(**changes):
    row = dict(ordinal=7, occurrence_id="occ7", eligible=True, already_observed=False,
               historical_overlap=False, frozen_overlap=False)
    return {**row, **changes}


def test_count_authorship_without_promoting_unknowns():
    case = dict(release_ordinal=7, outer_status="EXIT_0", artifact_status="UNKNOWN",
                source_status="UNKNOWN", strain_scope="UNRESOLVED")
    added, = join([physical()], {7: case}, [])
    assert {key: added[key] for key in case} == case
    assert added["occurrence_id"] == "occ7"


@pytest.mark.parametrize("changes,baseline", [
    ({"eligible": False}, []), ({"frozen_overlap": True}, []),
    ({"historical_overlap": True}, []), ({"already_observed": True}, []),
    ({}, [{"ordinal": 7, "occurrence_id": "other"}]),
    ({}, [{"ordinal": 8, "occurrence_id": "occ7"}]),
])
def test_reject_overlap_and_ineligible(changes, baseline):
    with pytest.raises(ValueError, match="Ineligible or overlapping"):
        join([physical(**changes)], {}, baseline)
