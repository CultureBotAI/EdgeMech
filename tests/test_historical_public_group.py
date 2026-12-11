"""Check role, status and identity boundaries for the retrospective census reader."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_historical_public_group_20261211 import checked_projection, verify_credit  # noqa: E402


def case():
    time = "2026-01-01T01:00:00Z"
    status = "ORDINARY_COMPLETED_WITH_BOUNDED_INDEPENDENT_READBACKS"
    return {"entry": {"native_completion_utc": time, "case_state": status},
            "row": {"ordinal": 7, "occurrence_id": "u", "row_sha256": "a"*64},
            "identity": (7, "u", "a"*64), "axes": 6, "details": 19,
            "clock": (time, time, 0), "pins": [x*64 for x in "bcde"],
            "reviews": ["PASS_BOUNDED", "PASS_BOUNDED"], "reading": "Public metadata", "status": status}


def test_projection_requires_distinct_independent_pins_and_typed_ordinal():
    values = case()
    assert checked_projection(**values)["axes"] == 6
    for change in [{"identity":(7.0,"u","a"*64)}, {"pins":["a"*64]*4}, {"axes":6.0},
                   {"clock":(*values["clock"][:2],False)}, {"reviews":["PASS_BOUNDED", "PASS_FAILED"]}]:
        with pytest.raises(ValueError):
            checked_projection(**(values | change))


def test_false_credit_and_missing_credit_refused():
    example = {"formal_qualified_pairs_added":0,"calibration":0,"production":0}
    verify_credit({"credits":example})
    with pytest.raises(ValueError):
        verify_credit({"credits": example | {"production":False}})


def test_mapped_locator_status_must_match_original_results():
    values = case()
    status = {"outer_status": "EXIT_0", "source_disposition":"PASS_BOUNDED", "runtime_disposition":"PASS_BOUNDED"}
    values["entry"] = {"native_completion_utc":values["clock"][0],"public_state":status}
    values.update(clock=(*values["clock"][:2], "EXIT_0"), status=status)
    assert checked_projection(**values)["case_disposition"] == status
    for key in status:
        contradictory = status | {key:"FAILED"}
        altered = values | {"entry":values["entry"] | {"public_state":contradictory},"status":contradictory}
        with pytest.raises(ValueError, match="Different mapped"):
            checked_projection(**altered)
