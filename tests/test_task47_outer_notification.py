"""Verify case, caller, native terminal and clock scope for the Task 47 observer addendum."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verified_native_notification_20261210 import INDEX_HEADER, OUTER_HEADER, verify  # noqa: E402


@pytest.mark.parametrize("bad", [
    "index_handle", "handle", "process", "native", "final", "index", "window", "duplicate",
    "contradictory_outer", "extra_failed_outer", "contradictory_index", "wrong_roster", "failed_other",
])
def test_closed_caller_is_separate_from_native_and_initial_pending_index(bad):
    numbers = [1111111, 2222222, 3333333, 4444444]
    final_hash = "f" * 64
    refs = {"index": {"sha256": "a" * 64, "path": "index.md"}, "addendum": {"sha256": "b" * 64}}
    first_handle = 90
    earlier = {"independent_final": {"path": "a.md", "sha256": final_hash},
               "observer_scope": {"outer_handle": first_handle, "outer_status": "pending_at_independent_cutoff",
                                  "process_status": "HOLD"}, "native_task_complete_utc": "2026-12-10T04:00:00.123Z"}
    index = "\n".join(f"|{n}|03:59:00.222|04:00:00.123|PASS|"
                      f"{'HOLD: prohibited inline verifier' if i == 0 else 'PASS at observed scope'}|{90+i}|"
                      for i, n in enumerate(numbers))
    addendum = ("Reviewer receipt measured2026-12-10T04:02:00Z. Root places its observation after2026-12-10T04:01:01Z; "
                "exact process end times and exact poll seconds were not measured.\n"
                "already independently verified:11104:00:00.123Z,22204:00:00.123Z,33304:00:00.123Z and44404:00:00.123Z. "
                "They do not replace\nThe prior index index.md remains SHA" + "a" * 64 + ".\n")
    addendum += "\n".join(f"|{n}|{90+i}|abcde{i}|exit0|empty|" for i, n in enumerate(numbers))
    addendum += "\n" + "\n".join(f"- {name}.md {final_hash}." for name in "abcd")
    index = INDEX_HEADER + "\n|---|---|---|---|---|---|\n" + index
    addendum = addendum.replace("|1111111", OUTER_HEADER + "\n|---|---|---|---|---|\n|1111111", 1)
    actual = verify(refs, index, addendum, numbers[0], earlier, numbers)
    assert actual["handle"] == first_handle and actual["exact_outer_finish_timestamp"] is None
    if bad == "index_handle":
        index = index.replace("|90|", "|92|")
    elif bad == "handle":
        earlier["observer_scope"]["outer_handle"] = 92
    elif bad == "process":
        index = index.replace("HOLD: prohibited inline verifier", "PASS at observed scope")
    elif bad == "native":
        addendum = addendum.replace("11104:00:00", "11104:00:01")
    elif bad == "final":
        addendum = addendum.replace("a.md " + final_hash, "a.md " + "e" * 64)
    elif bad == "index":
        addendum = addendum.replace("index.md remains", "other.md remains")
    elif bad == "window":
        addendum = addendum.replace("04:02:00Z", "03:48:00Z")
    elif bad == "contradictory_outer":
        addendum += "\n|1111111|90|abcde0|exit1|failure|"
    elif bad == "extra_failed_outer":
        addendum += "\n|5555555|94|abcde4|exit1|failure|"
    elif bad == "contradictory_index":
        index += "\n|1111111|03:59:00.222|04:00:00.123|FAIL|PASS at observed scope|90|"
    elif bad == "wrong_roster":
        index = index.replace("4444444", "5555555")
    elif bad == "failed_other":
        addendum = addendum.replace("abcde3|exit0", "abcde3|exit1")
    else:
        addendum = addendum.replace("2222222", "1111111")
    with pytest.raises(ValueError):
        verify(refs, index, addendum, numbers[0], earlier, numbers)
