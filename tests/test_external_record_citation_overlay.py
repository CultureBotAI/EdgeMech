"""Check record/DOI deduplication and refusal of mismatched native record pointers."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from overlay_external_record_citation_coverage_20261211 import Item, measured  # noqa: E402


def test_same_record_and_same_work_count_once_across_distinct_items():
    maps = ({100: 9}, {9: 100}, {100: 7}, {"old"}, {(100, "old")})
    items = [
        Item(100, 9, "/9/Reference/0", "old", "reference", "numbered_title"),
        Item(100, 9, "/9/External links/literature/0", "old", "bibliography", "earlier_pmid"),
        Item(100, 9, "/9/External links/literature/1", "new", "bibliography", "v4_registry_primary"),
        Item(101, 10, "/10/Reference/0", "other", "reference", "numbered_title"),
    ]
    union = measured(items, maps)["union"]
    assert union == {"items": 3, "records": 1, "originals": 7, "distinct_dois": 2,
                     "in_38702": 1, "outside_38702": 1, "record_doi_pairs": 2,
                     "already_literal_on_same_record": 1, "new_record_doi_pairs": 1}


@pytest.mark.parametrize("record,index", [(100, 10), (101, 9)])
def test_either_half_of_record_identity_requires_the_other(record, index):
    maps = ({100: 9}, {9: 100}, {100: 7}, set(), set())
    with pytest.raises(ValueError, match="Source ID and raw record"):
        measured([Item(record, index, f"/{index}/Reference/0", "old", "reference", "numbered_title")], maps)
