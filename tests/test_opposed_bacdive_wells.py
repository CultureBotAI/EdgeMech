"""Check original source/sign and field-owner boundaries for EdgeMech #569."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("replay_opposed_bacdive_wells_20261210")


def record(t):
    entries = [{} for _ in range(15)]
    for idx, (name, sign, ec) in t.ENZYMES.items():
        entries[idx] = {"@ref": 68382, "value": name, "activity": sign}
        if ec:
            entries[idx]["ec"] = ec
    return {
        "General": {"BacDive-ID": 6810},
        "Physiology and metabolism": {"API zym": {"@ref": 121401, **t.VALUES}, "enzymes": entries},
        "Reference": [
            {"@id": 68382, "title": "Automatically annotated from API zym"},
            {"@id": 121401, "catalogue": "Collection (CIP 106144)"},
        ],
    }


def test_both_source_blocks_and_the_independent_direct_only_control(tool):
    raw = record(tool)
    view = tool.projection(raw, direct_only=False)
    direct = tool.projection(raw, direct_only=True)
    assert (
        view["Physiology and metabolism"]["enzymes"]
        == direct["Physiology and metabolism"]["enzymes"]
    )
    assert len(direct["Physiology and metabolism"]["enzymes"]) == 3
    assert "API zym" not in direct["Physiology and metabolism"]
    for arm in tool.ARMS:
        assert (tool.EC, tool.NEG) in tool.expected_edges(arm)
    assert (tool.EC, tool.POS) in tool.expected_edges("parent-old")
    assert (tool.EC, tool.POS) not in tool.expected_edges("fixed-new")
    assert (tool.ASSAYS[2], tool.POS) in tool.expected_edges("fixed-new")
    assert (tool.ASSAYS[2], tool.POS) not in tool.expected_edges("parent-new")


def test_direct_enzyme_record_cannot_supply_missing_exact_well_12_ec(tool):
    raw = record(tool)
    raw["Physiology and metabolism"]["enzymes"][6]["ec"] = "3.1.3.1"
    with pytest.raises(ValueError, match="derived enzyme"):
        tool.projection(raw, direct_only=False)


def test_field_and_derived_owners_cannot_be_interchanged(tool):
    raw = record(tool)
    raw["Physiology and metabolism"]["API zym"]["@ref"] = 68382
    with pytest.raises(ValueError, match="owner"):
        tool.projection(raw, direct_only=False)
