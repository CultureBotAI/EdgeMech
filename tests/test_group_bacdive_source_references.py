"""A mixed-route control must reopen the matching predicate in its archived panel."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import group_bacdive_source_references_20261211 as group  # noqa: E402


def test_panel_witness_rejects_the_other_predicate_on_the_same_position():
    candidate = {"position": [0, None, 0], "source": "panel", "reference_bindings": []}
    row = {"ordinal": 1, "occurrence_id": "u", "row_sha256": "r", "producer": [[4, "p"]],
           "producer_relation": group.PANEL_RELATION, "candidates": [candidate]}
    raw_block = {"example": {"cell": "+"}}
    kits = {"example": {"wells": [{"name": "cell", "type": ["chemical"], "chebi_id": ["target"]}],
                        "metpo_predicates": {"positive": {"id": "predicate-a"}, "negative": {"id": "predicate-b"}}}}
    args = ({"record_index": 2}, raw_block, row, "target")
    seen = {}
    with pytest.raises(ValueError, match="archived mapping"):
        group.mixed_witnesses(*args, "predicate-b", set(), kits, seen)
    assert seen == {}
    group.mixed_witnesses(*args, "predicate-a", set(), kits, seen)
    assert seen[group.PANEL_RELATION]["position"] == [0, None, 0]
