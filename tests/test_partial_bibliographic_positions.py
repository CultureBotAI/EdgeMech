"""Synthetic controls for alternate source-position projection and cohort exclusion."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from list_partial_bibliographic_positions_20261211 import (
    OUTSIDE,
    PARTIAL,
    check_population,
    encode,
    project,
)


def test_projection_keeps_all_alternatives_and_their_actual_matches():
    physical = {"doi": "example"}
    row = dict(ordinal=17, row_sha256="f" * 64, candidates=[
        {"position": [2, None, 1], "doi": ["example"]},
        {"position": [2, 0, 3], "doi": []},
        {"position": [2, 1, 8], "doi": ["another", "example"]},
    ])
    assert project(physical, row) == dict(
        ordinal=17, row_sha256="f" * 64, doi="example",
        candidate_positions=[[2, None, 1], [2, 0, 3], [2, 1, 8]],
        doi_matched_positions=[[2, None, 1], [2, 1, 8]],
    )
    row["candidates"][1]["doi"] = ["example"]
    with pytest.raises(ValueError, match="proper subset"):
        project(physical, row)


@pytest.mark.parametrize("bad", [True, 1.0, -1, "text"])
def test_source_labels_and_untyped_coordinates_are_rejected(bad):
    row = dict(ordinal=2, row_sha256="1" * 64,
               candidates=[{"position": [bad], "doi": ["work"]}, {"position": [9], "doi": []}])
    with pytest.raises(ValueError, match="coordinates"):
        project({"doi": "work"}, row)


def test_check_separates_outside_from_partial_and_detects_marginal_drift():
    roster = {1: dict(row_sha256="a", doi="w"), 2: dict(row_sha256="b", doi="w")}
    fp = hashlib.sha256(encode([1, "a", "w", PARTIAL]) + encode([2, "b", "w", OUTSIDE])).hexdigest()
    report = dict(dispositions={OUTSIDE: 1, PARTIAL: 1}, row_disposition_sha256=fp,
                  dispositions_by_released_doi={"w": {PARTIAL: 1, OUTSIDE: 1}})
    outside = [dict(ordinal=2, **roster[2])]
    check_population(roster, {1: {}}, {1: PARTIAL}, outside, report)
    with pytest.raises(ValueError, match="overlaps"):
        check_population(roster, {1: {}}, {1: PARTIAL}, [dict(ordinal=1, **roster[1])], report)
    report["dispositions_by_released_doi"]["w"][PARTIAL] = 2
    with pytest.raises(ValueError, match="Per-DOI"):
        check_population(roster, {1: {}}, {1: PARTIAL}, outside, report)


@pytest.mark.parametrize(("field", "value", "error"), [
    (PARTIAL, True, "Incomplete partial projection"),
    (OUTSIDE, 1.0, "Outside cohort size"),
    ("nested", True, "Per-DOI"),
    ("nested", 1.0, "Per-DOI"),
])
def test_rejects_equal_frozen_counts_with_noninteger_json_types(field, value, error):
    roster = {1: dict(row_sha256="a", doi="w"), 2: dict(row_sha256="b", doi="w")}
    fp = hashlib.sha256(encode([1, "a", "w", PARTIAL]) + encode([2, "b", "w", OUTSIDE])).hexdigest()
    report = dict(dispositions={OUTSIDE: 1, PARTIAL: 1}, row_disposition_sha256=fp,
                  dispositions_by_released_doi={"w": {PARTIAL: 1, OUTSIDE: 1}})
    if field == "nested":
        report["dispositions_by_released_doi"]["w"][PARTIAL] = value
    else:
        report["dispositions"][field] = value
    with pytest.raises(ValueError, match=error):
        check_population(roster, {1: {}}, {1: PARTIAL}, [dict(ordinal=2, **roster[2])], report)
