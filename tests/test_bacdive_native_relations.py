"""Scope and multiplicity controls for the September–October BacDive comparison."""

import hashlib
import io
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import compare_bacdive_native_relations_20261210 as audit

NEG = b"METPO:2000303"
POS = b"METPO:2000302"
RO = b"RO:0002215"
HEADER = b"\t".join(audit.HEADER + [b"extra"]) + b"\n"


def row(s, p=NEG, o=b"EC:1", r=RO, source=audit.SOURCE, extra=b""):
    return b"\t".join([s, p, o, r, source, extra]) + b"\n"


def compare(old, new, mask, *, full=True, pilot=1):
    db = sqlite3.connect(":memory:")
    try:
        comparison = audit.Comparison(db, mask, full, pilot)
        for rows, visit in [(old, comparison.september), (new, comparison.october)]:
            member = HEADER + b"".join(rows)
            assert audit.scan_native(io.BytesIO(member), visit) == {
                "rows": len(rows),
                "bytes": len(member),
                "sha256": hashlib.sha256(member).hexdigest(),
            }
        return comparison.report()
    finally:
        db.close()


def test_september_multiplicity_and_october_mixed_relations_are_counted_once_per_key():
    report = compare(
        [row(b"a"), row(b"a"), row(b"b", r=NEG), row(b"c"), row(b"d")],
        [row(b"a", r=NEG), row(b"a"), row(b"b"), row(b"c", r=NEG), row(b"c", r=NEG)],
        [True] * 5,
    )
    groups = {g["outcome"]: g for g in report["cohort_by_predicate_and_october_relation"]}
    assert set(groups) == {"mixed", "absent", "all_self", "none_self"}
    assert (groups["mixed"]["september_occurrences"], groups["mixed"]["october_occurrences"]) == (
        2,
        2,
    )
    assert groups["mixed"]["triples"] == groups["mixed"]["october_nonself_occurrences"] == 1
    assert groups["all_self"]["one_to_one_triples"] == 0
    assert groups["none_self"]["one_to_one_triples"] == 1
    assert groups["none_self"]["september_nonself_occurrences"] == 0
    assert groups["absent"]["october_occurrences"] == 0


def test_multiple_producers_reversal_and_positive_predicate_cannot_supply_negative_match():
    report = compare(
        [row(b"a"), row(b"x"), row(b"y", p=b"biolink:related_to")],
        [
            row(b"a", source=b"other", extra=audit.SOURCE + b"\t"),
            row(b"EC:1", o=b"a", r=NEG),
            row(b"a", p=POS, r=POS),
        ],
        [True, False, True],
    )
    assert len(report["cohort_by_predicate_and_october_relation"]) == 1
    assert report["cohort_by_predicate_and_october_relation"][0]["outcome"] == "absent"
    assert report["witness"]["october"] == []
    assert (
        sum(
            x["occurrences"]
            for x in report["relation_profiles"]
            if x["population"] == "september_excluded"
        )
        == 1
    )


def test_canary_selects_one_original_and_reopens_its_exact_physical_counterparts():
    old = [row(b"a"), row(b"a"), row(b"a", p=POS)]
    new = [row(b"a", r=NEG), row(b"a", p=POS, r=POS)]
    report = compare(old, new, [True] * 3, full=False, pilot=2)
    (group,) = report["cohort_by_predicate_and_october_relation"]
    assert group["september_occurrences"] == group["october_occurrences"] == 1
    assert report["witness"]["september"]["ordinal"] == 2
    assert report["witness"]["october"][0]["row_sha256"] == hashlib.sha256(new[0]).hexdigest()


def test_wrong_column_order_refused():
    with pytest.raises(ValueError, match="header"):
        audit.scan_native(io.BytesIO(b"predicate\tsubject\tobject\tother\n"), None)
