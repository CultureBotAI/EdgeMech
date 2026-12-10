"""Protect source-owner identity and original-occurrence selection in the #577 lookup."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("lookup_opposing_well_ec_sources_20261210")


def inputs(t):
    projected = {
        "Physiology and metabolism": {
            t.KIT: {"@ref": 11, t.NAP: "-"},
            "enzymes": [
                {"ec": "3.1.3.1", "@ref": 12, "activity": "-"},
                {"ec": "3.1.3.1", "@ref": 13, "activity": "+"},
            ],
        },
        "Reference": [{"@id": i, "title": str(i)} for i in [11, 12, 13]],
    }
    orig = {
        "bacdive_id": 1,
        "raw_record_index": 4,
        "occurrences": [
            {"role": "well_12", "sign": "-", "ordinal": 9, "scope": "eligible"},
            {"role": "ec", "sign": "+", "ordinal": 12, "scope": "eligible"},
            {"role": "ec", "sign": "-", "ordinal": 18, "scope": "eligible"},
        ],
        "panel_references": [{"raw": 11}],
        "record_doi_mentions": [
            {"role": "reference_doi", "reference_id": str(i), "normalized_doi": f"10.1000/{i}"}
            for i in [11, 12, 13]
        ],
    }
    return projected, orig


def test_exact_negative_ec_ordinal_and_its_own_citation(tool):
    p, orig = inputs(tool)
    signed = {1: {tool.SIGNS["-"]}}
    row = tool.original_row(p, orig, signed, signed)
    assert row["original_ec"]["ordinal"] == 18
    assert row["original_well_12"]["ordinal"] == 9
    assert row["panel_owner"]["typed_reference_dois"][0]["normalized_doi"] == "10.1000/11"
    assert [
        e["owner"]["typed_reference_dois"][0]["normalized_doi"]
        for e in row["competing_enzyme_entries"]
    ] == ["10.1000/12"]


def test_positive_only_raw_ec_does_not_rescue_negative_target(tool):
    p, orig = inputs(tool)
    p["Physiology and metabolism"]["enzymes"] = p["Physiology and metabolism"]["enzymes"][1:]
    positive = {1: {tool.SIGNS["+"]}}
    assert not tool.original_row(p, orig, positive, positive)["opposite_ec_retained"]
    with pytest.raises(ValueError, match="disagree"):
        tool.original_row(p, orig, positive, {1: set(tool.SIGNS.values())})


def test_unresolved_or_duplicated_enzyme_ownership_is_rejected(tool):
    p, orig = inputs(tool)
    p["Reference"].append({"@id": 12})
    with pytest.raises(ValueError, match="ambiguous"):
        tool.original_row(p, orig, {1: {tool.SIGNS["-"]}}, {1: {tool.SIGNS["-"]}})
