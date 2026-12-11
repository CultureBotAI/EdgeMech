"""Keep exact item bindings separate from alternate positions and record context."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_numbered_citation_field_owners_20261211 import compact_match, four_match

ITEM = "/11/Reference/1"
SIBLING = "/11/Reference/2"
ROW = {"ordinal": 7, "row_sha256": "f" * 64}


def test_four_family_compares_only_numbered_items_linked_to_a_position():
    row = dict(
        ROW,
        record_identity="unique_record",
        field_pointers=["a", "b", "c"],
        field_to_reference_item_and_doi=[
            ["a", ITEM, None],
            ["a", ITEM, "other-key"],
            ["c", SIBLING, None],
        ],
        historical_deposit_encoding={
            "candidate_field_to_reference_item_and_doi": [["b", ITEM, None]]
        },
    )
    match = four_match(row, ITEM)
    assert (match["positions"], match["exact_item_positions"]) == (3, 1)
    assert four_match(row, "/11/Reference/7") is None


def test_compact_requires_the_number_and_the_correct_item_at_the_same_position():
    def position(*pointers):
        return {"reference_bindings": [{"reference_id": "55", "candidate_items": list(pointers)}]}

    row = dict(
        ROW,
        source_class="multiple_entry",
        candidates=[position(ITEM), position(ITEM, SIBLING), position(SIBLING)],
    )
    match = compact_match(row, ITEM, 55)
    assert (
        match["positions"],
        match["exact_item_positions"],
        match["ambiguous_item_positions"],
    ) == (3, 1, 1)
    with pytest.raises(ValueError, match="Reference number disagrees"):
        compact_match(row, ITEM, 54)
    assert compact_match(row, "/11/Reference/9", 55) is None
