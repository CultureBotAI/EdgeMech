"""Positive-source and persisted pilot checks on neutral synthetic metadata, 2026-12-11."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_positive_activity_citations_20261211 as positive  # noqa: E402
from bacdive_activity_field_citations_20261211 import (  # noqa: E402
    SECTION,
    candidate,
    field_sources,
)


def test_positive_source_competition_and_excluded_weak_value():
    metadata = {"x": {"type": ["enzyme"], "ec_number": ["1"]},
                "y": {"type": ["enzyme"], "ec_number": ["1"]}}
    explicit = [{"ec": "1", "activity": "+", "@ref": 4},
                {"ec": "1", "activity": "weak", "@ref": 5}]
    panel = {"x": "+", "y": "-", "@ref": 6}
    found = field_sources({SECTION: {"enzymes": explicit, "API fixture": panel}},
                          {"API fixture": metadata}, {"+"})
    candidates = [candidate(field, {"4": ["a"], "6": ["b"]},
                            {"a": {"dois": [["pointer", "value", "key"]]}})
                  for field in found["EC:1"]]
    assert [(c["source"], c["doi"]) for c in candidates] == [("entry", ["key"]), ("panel", [])]


def test_alternate_chemical_predicate_requires_a_supported_target():
    kit = {"kit_name": "k", "metpo_predicates": {"positive": {"id": positive.FAMILY}}}
    panels = {"k": {"x": {"type": ["chemical"], "chebi_id": []}}}
    positive.check_additional_routes([kit], panels)
    panels["k"]["x"]["chebi_id"] = ["a"]
    with pytest.raises(ValueError, match="additional chemical source route"):
        positive.check_additional_routes([kit], panels)


def test_substituted_pilot_stops_before_any_input_read(tmp_path, monkeypatch):
    p = tmp_path / "pilot.json.gz"
    p.write_bytes(b"substitute")
    p.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["reader", "--root", "none", "--kg", "none",
                                     "--out", str(tmp_path), "--pilot-ordinal", "1", "--full"])
    with pytest.raises(ValueError, match="private control differs"):
        positive.main()
