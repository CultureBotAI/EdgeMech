"""A shuffled inventory shard must use release ordinals and count a self-loop once."""

import importlib
from pathlib import Path

import pyarrow as pa
import pytest


def test_reordered_rows_and_two_incomplete_roles(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    audit = importlib.import_module("eligible_endpoint_gaps_20261210")
    table = pa.table(
        {
            "row_number": [42, 41],
            "primary_knowledge_source": ["s", "s"],
            "endpoint_status": ["missing_label_or_category"] * 2,
            "subject": ["z", "a"],
            "object": ["z", "b"],
            "subject_label": ["", "name"],
            "object_label": [None, "name"],
            "subject_category": ["cat", "cat"],
            "object_category": ["cat", " "],
        }
    )
    selected, skipped = audit.Totals(), audit.Totals()
    part = {"first": 41, "last": 42, "eligible": 1}
    audit.add_partition(table, part, bytes([2]), selected, skipped)
    assert selected.summary()["affected_occurrences"] == 1
    assert selected.summary()["missing_label_roles"] == 2
    assert selected.nodes == {"z"}
    assert skipped.nodes == {"b"}
    assert skipped.summary()["missing_category_roles"] == 1
    with pytest.raises(ValueError, match="ordinals"):
        audit.add_partition(table.take([0, 0]), part, bytes([2]), audit.Totals(), audit.Totals())
