"""Exercise census and DOI matches absent from the observed 36-row intersection."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from join_external_field_items_task122_20261211 import compare

ROW = dict(
    ordinal=2,
    row_sha256="a" * 64,
    citation_pointer="/1/Reference/0",
    positions=2,
    exact_item_positions=2,
    ambiguous_item_positions=0,
    unresolved_position=False,
)


def test_preserve_literal_and_reconciled_work_identity():
    census = {2: ("urn:2", ROW["row_sha256"], "authored")}
    bindings = {2: [("raw-key", "work-key")]}
    row = compare(ROW, "work-key", census, bindings)
    assert row["census_role"] == "authored" and row["existing_literal_keys"] == ["raw-key"]
    assert row["same_reconciled_field_work"] and not row["same_literal_field_doi"]
    exact = compare(ROW, "raw-key", census, bindings)
    assert exact["same_literal_field_doi"] and exact["same_reconciled_field_work"]


def test_existing_ordinal_requires_the_complete_physical_hash():
    with pytest.raises(ValueError, match="different physical digest"):
        compare(ROW, "work-key", {2: ("urn:2", "b" * 64, "authored")}, {})
