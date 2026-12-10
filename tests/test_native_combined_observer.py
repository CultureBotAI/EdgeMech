"""Check Task 43's supplement never supplies a new assessment or retrospectively timed outer exit."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verified_native_combined_observer_20261210 import check_later_outer  # noqa: E402


@pytest.mark.parametrize("mutation", ["prior_digest", "prior_name", "original", "clock", "observer", "scope", "native"])
def test_observed_outer_exit_retains_its_actual_predecessor_and_clock_scope(mutation):
    ref = {"sha256": "a" * 64}
    cfg = {"final": "native.json", "reviewer": "observer", "outer_tool": "ab12cd"}
    final = {"native": {"completed": "2026-12-10T01:00:05Z"}, "observed_utc": "2026-12-10T01:00:06Z",
             "actual_launch": {"Root_outer_handle": 37, "outer_terminal": "Not yet supplied at this report; separate."}}
    later = {"ordinal": 4, "reviewer": "observer", "schema": "independent-outer-terminal-addendum-v1",
             "native_terminal_independently_read": final["native"]["completed"], "recorded_utc": "2026-12-10T01:00:15Z",
             "outer_terminal": {"handle": 37, "tool": "ab12cd", "exit_code": 0, "Root_observed_at_utc": None,
                                "reviewer_did_not_poll": True, "raw_outer_envelope_independently_opened": False},
             "prior_review": {"sha256": ref["sha256"], "path": "/case/native.json", "unchanged": True},
             "scope": {"one_actual_native_launch": True, "zero_new_quotes": True, "credits": 0, "formal_admission": False}}
    def verify():
        check_later_outer(later, final, cfg, {"native.json": ref}, 4)
    verify()
    if mutation == "prior_digest":
        later["prior_review"]["sha256"] = "b" * 64
    elif mutation == "prior_name":
        later["prior_review"]["path"] = "/case/other.json"
    elif mutation == "original":
        later["ordinal"] = 3
    elif mutation == "clock":
        later["outer_terminal"]["Root_observed_at_utc"] = later["recorded_utc"]
    elif mutation == "observer":
        later["reviewer"] = "other"
    elif mutation == "scope":
        later["scope"]["formal_admission"] = True
    else:
        later["native_terminal_independently_read"] = later["recorded_utc"]
    with pytest.raises(ValueError):
        verify()
