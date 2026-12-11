"""Check literal case links, native competing positions and raw count preservation."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from update_literal_bacdive_ledger_236_20261211 import update  # noqa: E402


def previous():
    return dict(
        doi="10.1234/example",
        field_map_status="unmapped",
        case_direct_ordinals=[],
        strongest_field_status="unmapped",
        partition="remaining_unique_field_link",
        typed_mentions={"reference_doi": 1, "bibliography_doi": 2},
        source_availability="secondary_index_abstract_only",
    )


@pytest.mark.parametrize(
    ("level", "expected"),
    [("direct", "qualified"), ("common", "qualified"), ("possible", "alternative_only")],
)
def test_native_levels_preserve_availability_and_counts(level, expected):
    old = previous()
    native = {k: set() for k in ("direct", "common", "possible")}
    native[level].add(old["doi"])
    native["possible"].add(old["doi"])
    new = update(old, old["typed_mentions"], native, [], [])
    assert new["field_map_status"] == expected
    assert new["case_direct_ordinals"] == []
    assert new["source_availability"] == old["source_availability"]
    assert new["typed_mentions"] == old["typed_mentions"]


def test_case_link_does_not_change_native_qualification():
    old = previous()
    native = {"direct": set(), "common": set(), "possible": {old["doi"]}}
    new = update(old, old["typed_mentions"], native, [], [234])
    assert (new["strongest_field_status"], new["field_map_status"]) == (
        "qualified",
        "alternative_only",
    )
    with pytest.raises(ValueError, match="Predecessor"):
        update(old, {"reference_doi": 3}, native, [], [])
