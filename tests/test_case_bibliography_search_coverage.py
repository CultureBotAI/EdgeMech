"""Require native item identity while counting case reuse and plan overlap."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"/ "adhoc"))
from reconcile_case_bibliography_search_coverage_20261212 import counts, join, key  # noqa: E402


def source():
    record, item, pmid = k = ("/1","/1/External links/literature/2","700")
    case = {"ordinal":1,"occurrence_id":"o1","row_sha256":"a","census_role":"authored","report_sha256":"b"}
    physical = {1:case, 2:{**case,"ordinal":2,"occurrence_id":"o2"}}
    witnesses = [{**c,"record_pointer":record,"item_pointer":item,"pmid":pmid,"recurrent_plan":True}
                 for c in physical.values()]
    return witnesses, physical, ({k:{"state":"negative"}}, {}, {k:{"plan_row":0}}, {})


def test_overlap_and_original_reuse_are_counted_once_per_item():
    witnesses, physical, maps = source()
    rows = join(witnesses, physical, maps)
    assert len(rows) == 1 and sorted(c["ordinal"] for c in rows[0]["cases"]) == [1,2]
    assert counts(rows) == {"crossref_page+recurrent_plan":{"distinct_items":1,"case_item_pairs":2}}


def test_conflicting_pmid_and_duplicate_pair_reject():
    witnesses, physical, maps = source()
    with pytest.raises(ValueError, match="Witness PMID"):
        join([{**witnesses[0],"pmid":"701"}], physical, maps)
    with pytest.raises(ValueError, match="Conflicting source"):
        join(witnesses, physical, (*maps[:3],{("/1",witnesses[0]["item_pointer"],"701"):{}}))
    with pytest.raises(ValueError, match="repeated case"):
        join(witnesses + witnesses, physical, maps)
    with pytest.raises(ValueError, match="Different native record"):
        key("/2",witnesses[0]["item_pointer"],"700")


@pytest.mark.parametrize("malformed", [1.0, True])
def test_case_ordinal_requires_literal_integer(malformed):
    witnesses, physical, maps = source()
    with pytest.raises(ValueError, match="Different census identity"):
        join([{**witnesses[0], "ordinal":malformed}], physical, maps)
