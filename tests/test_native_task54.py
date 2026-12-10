"""Check Task54's finite native observer and outer-index join, December 2026."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import verified_native_task54_20261210 as reader  # noqa: E402


def records(number):
    profile = reader.PROFILES[number]
    name = f"INDEPENDENT-TASK54-{number}-ACTUAL-FINAL-01.md"
    final = f"Native task_complete at {profile.clock}".encode()
    index = (f"| {number} | {name} | {profile.final} | PASS | {profile.process} |\n"
             f"| {number} | native | {profile.clock} |\n"
             f"Original {number}, outer {profile.caller} exit0").encode()
    return final, index


@pytest.mark.parametrize("number", list(reader.PROFILES))
def test_each_original_retains_finite_scope(number):
    final, index = records(number)
    scope, extra = reader.read_scope(number, {}, {}, final, index)
    assert scope["native_task_complete_utc"].endswith(reader.PROFILES[number].clock)
    assert scope["process_status"] == ("HOLD" if number == 5845507 else "PASS")
    assert scope["scope_level"] == "UNRESOLVED" and scope["source_status"] == "LIMITED"
    assert scope["outer_status"] == "EXIT_0" and extra == 0


@pytest.mark.parametrize(("before", "after"), [
    (b" | PASS | HOLD |", b" | PASS | PASS |"),
    (b"77995 exit0", b"77995; 5847545 37744 exit0"),
    (b"77995 exit0", b"77995 exit1"),
    (b"Original 5845507", b"Original 5847545"),
])
def test_other_exit_or_scientific_scope_cannot_clear_process_hold(before, after):
    final, index = records(5845507)
    assert before in index
    with pytest.raises(ValueError):
        reader.read_scope(5845507, {}, {}, final, index.replace(before, after))


def test_native_clock_must_be_in_its_own_final():
    _, index = records(5857535)
    final, _ = records(5851390)
    with pytest.raises(ValueError):
        reader.read_scope(5857535, {}, {}, final, index)
