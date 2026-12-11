"""Check ordinary acceptance, independent receipt roles and separate scheduling credit."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from extend_task111_physical_census_20261211 import ORDINAL, accepted_case  # noqa: E402


@pytest.fixture
def owner():
    receipts = [{"path": f"example-{i}", "bytes": i + 1, "sha256": f"{i:064x}"} for i in range(9)]
    public = {"visibility": "PUBLIC_STATUS_ONLY", "task": 111}
    case = {
        **public,
        "identity": {"ordinal": ORDINAL},
        "disposition": "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_BOUNDED_INDEPENDENT_READBACK",
        "independent_source_disposition": "PASS_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE",
        "independent_runtime_disposition": "PASS_ACTUAL_NATIVE_TERMINAL_RUNTIME_AND_SAVED_ARTIFACT_LINKAGE_WITH_RETAINED_LIMITS",
        "completed_ordinary_originals_this_intake": 1,
        "six_saved_categories_verified": 6,
        "required_nonempty_details_verified": 19,
        "input_count": 20,
        "control_count": 3,
        "outer_result": {"exit_code": 0},
        "credits_added": {"scientific": 0},
        "public_reviews": {str(i): r for i, r in enumerate(receipts[:6])},
    }
    return {
        **public,
        "case": case,
        "source_receipts": receipts,
        "root_acceptance_receipt": receipts[6],
        "scheduling224_registration": {
            "increments": {"new_assessments": 0},
            "registration_receipt": receipts[7],
            "same_owner_readback_receipt": receipts[8],
        },
    }


def test_one_case_and_separate_registration(owner):
    assert accepted_case(owner) is owner["case"]
    owner["scheduling224_registration"]["increments"]["new_assessments"] = 1
    with pytest.raises(ValueError, match="Scheduling"):
        accepted_case(owner)


def test_public_readback_is_required(owner):
    owner["source_receipts"] = owner["source_receipts"][:-1]
    with pytest.raises(ValueError, match="receipt"):
        accepted_case(owner)


def test_incomplete_ordinary_return_refuses(owner):
    owner["case"]["required_nonempty_details_verified"] = 18
    with pytest.raises(ValueError, match="Incomplete"):
        accepted_case(owner)
