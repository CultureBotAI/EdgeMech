"""Check Task54's finite operator tables and opaque individual reports, December 2026."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import verified_native_task54_20261210 as reader  # noqa: E402


def records(number):
    profile = reader.PROFILES[number]
    name = f"INDEPENDENT-TASK54-{number}-ACTUAL-FINAL-01.md"
    final = b"\xffopaque observer bytes"
    index = (f"| Ordinal | File | SHA-256 | Artifact | Process |\n|---|---|---|---|---|\n"
             f"| {number} | {name} | {profile.final} | PASS | {profile.process} |\n\n"
             f"| Ordinal | Native started | Native task_complete |\n|---|---|---|\n"
             f"| {number} | 00:00:00.000Z | {profile.clock} |\n"
             f"An operator opened all article pages. Original {number}, outer exit0.").encode()
    return final, index


@pytest.mark.parametrize("number", list(reader.PROFILES))
def test_each_original_retains_finite_scope(number):
    final, index = records(number)
    scope, extra = reader.read_scope(number, {}, {}, final, index)
    assert scope["native_task_complete_utc"].endswith(reader.PROFILES[number].clock)
    assert scope["process_status"] == ("HOLD" if number == 5845507 else "PASS")
    assert scope["scope_level"] == "UNRESOLVED" and scope["source_status"] == "UNKNOWN"
    assert scope["outer_status"] == "UNKNOWN" and scope["source_extent"] == "UNKNOWN" and extra == 0


@pytest.mark.parametrize(("before", "after"), [
    (b" | PASS | HOLD |", b" | PASS | PASS |"),
    (b"| 5845507 |", b"| 5847545 |"),
    (b"Native task_complete", b"Operator article read"),
    (b"| Native started | Native task_complete |", b"| Native task_complete | Native started |"),
])
def test_wrong_ordinal_process_or_named_clock_cannot_certify_original(before, after):
    final, index = records(5845507)
    assert before in index
    with pytest.raises(ValueError):
        reader.read_scope(5845507, {}, {}, final, index.replace(before, after))


def test_operator_page_access_without_finite_assessor_depth_never_promotes_reading():
    original = 5851390
    final, index = records(original)
    misleading = {"operator_pages_read": 17, "source_extent": "FULL_ARTICLE"}
    result, _ = reader.read_scope(original, misleading, {}, final, index)
    assert result["source_extent"] == "UNKNOWN"
    clean_index = index.split(b"An operator opened")[0]
    assert reader.read_scope(original, {}, {}, b"author says TARGETED_PAGES", clean_index)[0] == result


def test_losing_an_affirmative_finite_assessor_field_returns_unknown():
    original = 5851390
    final, regular = records(original)
    profiled = regular.replace(b"| Process |", b"| Process | Assessor reading depth |")
    profiled = profiled.replace(b"|---|---|---|---|---|", b"|---|---|---|---|---|---|")
    profiled = profiled.replace(b" | PASS | PASS |", b" | PASS | PASS | TARGETED_PAGES |")
    assert reader.read_scope(original, {}, {}, final, profiled)[0]["source_extent"] == "TARGETED_PAGES"
    renamed = profiled.replace(b"Assessor reading depth", b"Operator reading depth")
    assert reader.read_scope(original, {}, {}, final, renamed)[0]["source_extent"] == "UNKNOWN"
    assert reader.read_scope(original, {}, {}, final, regular)[0]["source_extent"] == "UNKNOWN"
