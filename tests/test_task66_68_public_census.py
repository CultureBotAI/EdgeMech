"""Preserve eligibility, deduplication and uncertain review metadata in the census."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import reconcile_task66_68_public_census_20261210 as census  # noqa: E402


def physical(**changes):
    row = dict(ordinal=7, occurrence_id="occ7", eligible=True, already_observed=False,
               historical_overlap=False, frozen_overlap=False)
    return {**row, **changes}


def test_count_authorship_without_promoting_unknowns():
    case = dict(release_ordinal=7, outer_status="EXIT_0", artifact_status="UNKNOWN",
                source_status="UNKNOWN", strain_scope="UNRESOLVED")
    added, = census.join([physical()], {7: case}, [])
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
        census.join([physical(**changes)], {}, baseline)


def test_canary_uses_one_row_from_its_own_source_pair(tmp_path, monkeypatch):
    original = census.PILOTS[0]
    row = dict(release_ordinal=original, assessment_sha256="a", native_final_sha256="n",
               independent_report_sha256="i", native_completion_utc="t", outer_status="EXIT_0")
    witness = dict(release_ordinal=original, historical_assessment_pin="a", historical_native_final_pin="n",
                   historical_independent_report_pin="i", native_completion_utc_as_publicly_recorded="t",
                   outer_status_as_attributed_to_root="EXIT_0")
    projection = json.dumps({"cases": [row, {}]}).encode()
    path = tmp_path / "pilot-PUBLIC-PROJECTION-01.json"
    path.write_bytes(projection)
    pin = census.core.sha(projection)
    binding = dict(path=path.name, sha256=pin, measured_bytes=len(projection))
    receipt = json.dumps(dict(checked_records={"public_projection": binding},
                              status="PASS_PUBLIC_METADATA_CORRESPONDENCE_ONLY", rows=[witness, {}])).encode()
    (tmp_path / "pilot-PUBLIC-READBACK-01.json").write_bytes(receipt)
    monkeypatch.setattr(census, "COHORTS", (("pilot", census.PILOTS, pin, census.core.sha(receipt)),
                                            census.COHORTS[1]))
    assert list(census.public_rows(tmp_path, full=False)) == [original]


def test_private_pilot_rejects_symlinks_and_permissive_or_changed_files(tmp_path):
    regular = tmp_path / "pilot"
    regular.write_bytes(b"changed")
    regular.chmod(0o644)
    with pytest.raises(ValueError, match="private regular"):
        census.read_pilot(regular)
    regular.chmod(0o600)
    link = tmp_path / "linked"
    link.symlink_to(regular)
    with pytest.raises(OSError):
        census.read_pilot(link)
    with pytest.raises(ValueError, match="Saved pilot differs"):
        census.read_pilot(regular)


def test_private_pilot_rechecks_its_access_after_reading(tmp_path, monkeypatch):
    path = tmp_path / "pilot"
    path.write_bytes(b"{}")
    path.chmod(0o600)

    def change_permissions_during_verification(data):
        path.chmod(0o644)
        return "b61c6b51d262e0d8c3c7e2c137204e7d8855bf62891414d8c52ecc21f0413697"

    monkeypatch.setattr(census.core, "sha", change_permissions_during_verification)
    with pytest.raises(ValueError, match="access changed"):
        census.read_pilot(path)
