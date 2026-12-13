"""Check work alias coverage and the complete record construction, 2026-12-13."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from plan_indexed_work_record_coverage_20261213 import solve


def row(number, key, record):
    return dict(ordinal=str(number), occurrence_id=f"occ-{number}", row_sha256=f"row-{number}",
                strict_dois=key, bacdive_id=str(record), accepted_routes="qualified_numbered_source",
                alternative_record_ids="")


def test_alias_with_existing_coverage_and_distinct_missing_record():
    counts = {"a": (1, 1), "b": (1, 0), "c": (2, 0)}
    outside = [row(1, "b", 15), row(2, "c", 15), row(3, "c", 16)]
    records = {15: (1, "occ-1", "row-1"), 16: (3, "occ-3", "row-3")}
    values = solve(counts, {"b": "a"}, set(), outside, records, {}, None)
    chosen, covered_records, matched, *_ = values
    assert set(chosen) == {"c"}
    assert len(matched) == 1
    assert len(set(chosen.values()) | set(covered_records.values())) == 2
    # An individually established association can cover c despite all its mapped edges being outside.
    chosen, covered_records, *_ = solve(counts, {"b": "a"}, {"c"}, outside, records, {}, None)
    assert chosen == {}
    assert covered_records == records


def test_one_original_cannot_cover_two_outstanding_works_in_the_matching_model():
    data = [row(1, "a|b", 12)]
    with pytest.raises(ValueError, match="several outstanding"):
        solve({"a": (1, 0), "b": (1, 0)}, {}, set(), data, {}, {}, None)
    chosen, *_ = solve({"a": (1, 0), "b": (1, 0)}, {"b": "a"}, set(), data, {}, {}, None)
    assert set(chosen) == {"a"}


def test_pilot_and_missing_original_validation():
    data = [row(8, "a", 17)]
    records = {17: (8, "occ-8", "row-8"), 19: (11, "occ-11", "row-11")}
    chosen, recs, pairs, *_ = solve({"a": (1, 0)}, {}, set(), data, records, {}, "a")
    assert chosen["a"] == recs[17]
    assert pairs == {"a": 17}
    assert 19 not in recs
    with pytest.raises(ValueError, match="differ"):
        solve({"a": (2, 0)}, {}, set(), data, records, {}, "a")

