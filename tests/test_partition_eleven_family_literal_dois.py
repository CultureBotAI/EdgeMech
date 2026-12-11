"""Test bibliography/resource and source-family role classification with synthetic keys."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import partition_eleven_family_literal_dois_20261211 as partition  # noqa: E402

DATASET = re.compile(r"example/dataset[0-9]+")


def test_dataset_and_raw_field_link_are_independent_of_original_coverage():
    row = partition.classify("example/dataset17", {"unique_field_link": 2, "bibliography": 1}, {}, DATASET, False)
    assert row["partition"] == "unmapped_straininfo_dataset"
    assert row["strongest_raw_role"] == "unique_field_link"
    assert row["raw_mentions"]["bibliography"] == 1
    assert row["field_status"] == "unmapped"


def test_common_and_direct_priorities_include_alternative_only():
    roles = {"unique_field_link": 1}
    for role in (partition.ANY, partition.COMMON, partition.DIRECT):
        row = partition.classify("example/article", roles, {"first": {partition.ANY: 2}, "second": {role: 1}},
                                 DATASET, True)
        assert row["field_status"] == role
        assert row["in_dated_42_text_gap"] is True
        assert row["partition"] == "mapped"


def test_unmapped_strongest_raw_role_and_text_gap_are_independent():
    for raw_role in ("bibliography", "unlinked_reference", "unique_field_link"):
        row = partition.classify("example/other", {"bibliography": 1, raw_role: 2}, {}, DATASET, False)
        assert row["partition"] == "unmapped_" + raw_role
        assert row["in_dated_42_text_gap"] is False
