"""Exercise H-12's opposite panel signs, source ownership and competing native EC routes."""

import importlib
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("replay_opposing_well_cohort_20261210")


def inputs(t):
    raw = {
        "General": {"BacDive-ID": 140730},
        "Reference": [{"@id": 5}, {"@id": 9}, {"@id": 10}],
        "Physiology and metabolism": {
            t.KIT: {"@ref": 5, t.ALK: "+", t.NAP: "-"},
            "enzymes": [
                {"@ref": 9, "ec": "3.1.3.1", "activity": "-"},
                {"@ref": 10, "ec": "3.1.3.2", "activity": "+"},
            ],
        },
    }
    original = {
        "bacdive_id": 140730,
        "occurrences": [
            {"role": "well_2", "sign": "+"},
            {"role": "well_12", "sign": "-"},
            *[{"role": r, "sign": s} for r in ("ec", "go") for s in "+-"],
        ],
        "panel_references": [
            {
                "status": "unique",
                "raw": 5,
                "candidates": [{"pointer": "/7/Reference/0", "raw_id": 5}],
            }
        ],
    }
    return raw, original


def test_preserves_alternative_alkaline_ec_source_independently(tool):
    raw, original = inputs(tool)
    selected = tool.source_projection(raw, original)
    assert (
        selected["Physiology and metabolism"][tool.KIT]
        == raw["Physiology and metabolism"][tool.KIT]
    )
    assert selected["Physiology and metabolism"]["enzymes"] == [
        {"@ref": 9, "ec": "3.1.3.1", "activity": "-"}
    ]
    assert selected["Reference"] == [{"@id": 5}, {"@id": 9}]


def test_mismatched_panel_owner_and_original_are_rejected(tool):
    raw, original = inputs(tool)
    wrong = deepcopy(original)
    wrong["panel_references"][0]["raw"] = 9
    with pytest.raises(ValueError, match="owner"):
        tool.source_projection(raw, wrong)
    raw["Physiology and metabolism"][tool.KIT][tool.NAP] = "+"
    with pytest.raises(ValueError, match="well pair"):
        tool.source_projection(raw, original)


def test_detects_additional_molecular_mapping_in_another_kit(tool):
    well = {"name": tool.ALK, "type": ["enzyme"], "go_terms": [tool.GO], "ec_number": ["3.1.3.1"]}
    model = {"api_kits": [{"kit_name": tool.KIT, "wells": [well]}]}
    tool.verify_kit(model, "fixed-new")
    model["api_kits"].append({"kit_name": "other", "wells": [well]})
    with pytest.raises(ValueError, match="another molecular source"):
        tool.verify_kit(model, "fixed-new")


def test_record_reference_index_does_not_override_the_well_owner(tool):
    raw, original = inputs(tool)
    original["panel_references"][0]["candidates"] = [{"pointer": "/7/Reference/1", "raw_id": 9}]
    with pytest.raises(ValueError, match="raw reference"):
        tool.source_projection(raw, original)


def test_release_comparison_detects_otherwise_identical_row_with_different_publication(
    tool, tmp_path
):
    root = tmp_path / "transformed/bacdive"
    root.mkdir(parents=True)
    (root / "nodes.tsv").write_text("id\tcategory\n")
    head = [
        "subject",
        "predicate",
        "object",
        "primary_knowledge_source",
        "knowledge_level",
        "publications",
    ]
    expected = [
        tool.PREFIX + "7",
        tool.SIGNS["+"],
        tool.EC,
        "infores:bacdive",
        "observation",
        "https://bacdive.dsmz.de/strain/7",
    ]
    raw = ("\t".join(expected) + "\n").encode()
    entries = {7: {"occurrences": [{"role": "ec", "sign": "+", "row_sha256": tool.digest(raw)}]}}
    for suffix, counter in [("", "match"), ("|doi:10.1111/example", "differ")]:
        line = [*expected[:-1], expected[-1] + suffix]
        (root / "edges.tsv").write_text("\t".join(head) + "\n" + "\t".join(line) + "\n")
        _, counts, _ = tool.read_arm(tmp_path, entries, head)
        assert counts["merged_september_row_digests"] == {counter: 1}
