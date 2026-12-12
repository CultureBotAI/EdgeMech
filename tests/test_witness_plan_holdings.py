"""Check cutoff-specific scope and abstract versus body identity for the Task208 join."""

import importlib.util
from pathlib import Path

import pytest

FILE = Path(__file__).resolve().parents[1] / "scripts/adhoc/join_witness_plan_holdings_20261212.py"
spec = importlib.util.spec_from_file_location("plan_holdings", FILE)
join = importlib.util.module_from_spec(spec)
spec.loader.exec_module(join)


def plan(doi):
    return dict(
        doi=doi,
        supplied_strong="0",
        best_strong="1",
        best_ordinal="42",
        route="required_record",
        record="9",
    )


def test_unmeasured_key_stays_unknown_and_literal_overlap_preserves_holdings():
    obj = {"kind": "abstract", "object_sha256": "b" * 64, "size_bytes": 50}
    results = join.joined_rows(
        map(plan, ["a", "b", "c"]), {"a"}, {"a": {"m1": [obj], "m5": []}}, {"a", "b"}, None
    )
    assert results[0][5:] == ["native_and_external", 1, 0, "abstract", 0, 0, ""]
    assert results[1][5:] == ["external", 0, 0, "", 0, 0, ""]
    assert results[2][5:] == ["unmeasured", "", "", "", "", "", ""]


def test_external_reports_bind_both_identifiers_and_reject_positive_comparison():
    row = dict(doi="b", pmid="2", records=[], alternate_spelling_lookups={})
    report = {"results": [row]}
    assert join.external_keys(report, report) == {"b"}
    with pytest.raises(ValueError, match="different ordered"):
        join.external_keys(report, {"results": [dict(row, pmid="3")]})
    with pytest.raises(ValueError, match="zero-match"):
        join.external_keys(report, {"results": [dict(row, records=["verified"])]})
