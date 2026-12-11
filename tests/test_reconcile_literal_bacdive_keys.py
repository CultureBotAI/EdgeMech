"""Exercise overlapping source roles, literal authored links and measured source status."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from reconcile_literal_bacdive_keys_20261211 import key_row  # noqa: E402

KEY = "10.1000/example"
RAW = {
    "doi": KEY,
    "strongest_raw_role": "unique_field_link",
    "raw_mentions": {"bibliography": 3, "unique_field_link": 2},
    "straininfo_dataset": False,
}
TYPED = {"bibliography_doi": 3, "reference_doi": 2}


def test_case_evidence_qualifies_the_field_without_duplicating_raw_mentions():
    alternative = ("alternative_only", "observed_earlier_inventory")
    row = key_row(RAW, TYPED, alternative, [], set(), set())
    assert row["strongest_field_status"] == "alternative_only"
    row = key_row(RAW, TYPED, alternative, [789, 456], set(), set())
    assert row["strongest_field_status"] == "qualified"
    assert row["field_map_status"] == "alternative_only"
    assert row["case_direct_ordinals"] == [456, 789]
    assert row["typed_mentions"] == TYPED
    assert row["raw_mentions"] == RAW["raw_mentions"]


def test_dataset_registration_and_secondary_index_are_distinct():
    row = key_row(dict(RAW, straininfo_dataset=True), TYPED, None, [], set(), set())
    assert row["source_availability"] == "dataset_registration"
    assert row["partition"] == "registered_straininfo_dataset"
    row = key_row(RAW, TYPED, None, [], set(), {KEY})
    assert row["source_availability"] == "secondary_index_abstract_only"
    assert row["partition"] == "remaining_unique_field_link"


def test_role_swap_with_same_mention_total_fails():
    with pytest.raises(ValueError, match="Typed counts differ"):
        key_row(RAW, {"bibliography_doi": 2, "reference_doi": 3}, None, [], set(), set())
