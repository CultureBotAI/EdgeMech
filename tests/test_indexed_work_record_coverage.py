"""Check work alias coverage and the complete record construction, 2026-12-13."""
import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from plan_indexed_work_record_coverage_20261213 import (
    checked_record_choices,
    field_counts,
    solve,
    strict_cases,
)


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


def test_reconcile_complete_roster_and_each_field_count(tmp_path):
    witnesses = [
        dict(scope="all_keys", doi="a", indexed_pairs="2", sole_or_all_pairs="1",
             already_enrolled_pairs="0"),
        dict(scope="all_keys", doi="b", indexed_pairs="0", sole_or_all_pairs="0",
             already_enrolled_pairs="0"),
    ]
    totals = dict(doi_keys=2, indexed_pairs=2, qualifying_pairs=1, in_census=0, outside_census=1)
    path = tmp_path / "keys.tsv.gz"
    correct = "a\t2\t1\t0\nb\t0\t0\t0\n"
    with gzip.open(path, "wt") as stream:
        stream.write(correct)
    assert field_counts(path, witnesses, totals) == {"a": (1, 0), "b": (0, 0)}
    with pytest.raises(ValueError, match="summary differs"):
        field_counts(path, witnesses, {**totals, "doi_keys": 1})
    for change in (correct.replace("2\t1\t0", "3\t2\t1"), correct.splitlines(True)[0],
                   correct.replace("2\t1\t0", "3\t1\t0")):
        with gzip.open(path, "wt") as stream:
            stream.write(change)
        with pytest.raises(ValueError, match="differ"):
            field_counts(path, witnesses, totals)


def test_classification_flags_and_all_duplicate_pairs(tmp_path):
    path = tmp_path / "cases.tsv"
    partial = "7\ta\tc\tocc-7\tsha-7\tfamily\tsome_matching_fields\t0\n"
    strict = partial.replace("some_matching_fields\t0", "single_matching_field\t1")
    args = path, {7: ("occ-7", "sha-7")}, {"a": "c"}, {"a"}
    for contents, expected in ((partial, set()), (strict, {(7, "a")})):
        path.write_text(contents)
        assert strict_cases(*args) == expected
    for contents in (partial.replace("\t0\n", "\t1\n"), partial.replace("some_matching_fields", "unknown"),
                     partial + strict, partial + partial, strict + partial):
        path.write_text(contents)
        with pytest.raises(ValueError, match="qualification|Repeated"):
            strict_cases(*args)


def test_validate_physical_fallback_roles_and_reverse_occurrences():
    needed = {10: (7, "occ-7", "row-7"), 15: (8, "occ-8", "row-8"),
              16: (9, "occ-9", "row-9")}
    fields = [row(3, "a", 16), row(1, "b", 16)]
    planned = [dict(row(7, "", 10), role="additional"), dict(row(8, "", 15), role="additional"),
               dict(row(1, "", 16), role="compulsory")]
    native = set(needed) | {4}
    assert checked_record_choices(planned, fields, needed, native, {})[16] == (1, "occ-1", "row-1")
    for broken in ([dict(planned[0], bacdive_id="15"), dict(planned[1], bacdive_id="10"), planned[2]],
                   [dict(planned[0], role="unknown"), *planned[1:]],
                   [*planned[:2], dict(row(2, "", 16), role="compulsory")],
                   [*planned[:2], dict(row(9, "", 16), role="additional")],
                   planned[:2]):
        with pytest.raises(ValueError, match="representative differs|Incomplete"):
            checked_record_choices(broken, fields, needed, native, {})
    with pytest.raises(ValueError, match="different ordinal"):
        checked_record_choices(planned, [dict(fields[0], occurrence_id="occ-7")], needed, native, {})
    with pytest.raises(ValueError, match="native fallback identity"):
        checked_record_choices(planned, [row(7, "a", 15)], needed, native, {})
    with pytest.raises(ValueError, match="different ordinal"):
        checked_record_choices(planned, fields, needed, native, {99: ("occ-3", "row-3")})

