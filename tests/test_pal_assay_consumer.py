"""Regression checks for the occurrence and multiset boundaries in EdgeMech #416."""

import importlib.util
from copy import deepcopy
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/replay_pal_assay_metadata_20261209.py"
spec = importlib.util.spec_from_file_location("pal_consumer", SCRIPT)
pal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pal)


def sample():
    wells = [{"name": str(n)} for n in range(5)] + [{"name": "PAL", "label": ["old"]}]
    return {
        "api_kits": [{"kit_name": str(n), "wells": [{"name": "PAL"}]} for n in range(3)]
        + [{"kit_name": pal.KIT, "wells": wells}]
    }


def test_isolate_only_one_well_and_prove_other_kit_unchanged():
    old = sample()
    new = deepcopy(old)
    new["api_kits"][3]["wells"][5]["label"] = ["new"]
    assert pal.compare_documents(old, new) == ["label"]
    assert [w["name"] for w in pal.project(new, "canary")["api_kits"][0]["wells"]] == ["PAL"]
    new["api_kits"][2]["wells"][0]["label"] = ["new"]
    with pytest.raises(ValueError, match="outside"):
        pal.compare_documents(old, new)


def test_duplicate_or_moved_target_cannot_pass():
    doc = sample()
    doc["api_kits"][3]["wells"].append({"name": "PAL"})
    with pytest.raises(ValueError, match="one PAL"):
        pal.kit_and_well(doc)
    doc["api_kits"][3]["wells"].pop(5)
    doc["api_kits"][3]["wells"].reverse()
    with pytest.raises(ValueError, match="source pointer"):
        pal.kit_and_well(doc)


def test_multiset_counts_changed_metadata_and_repeated_unrelated_edges():
    other = {"subject": "other", "object": "term", "relation": "old"}
    newer = {**other, "relation": "new"}
    before = {"edges": [other, other]}
    after = {"edges": [other, newer, newer]}
    result = pal.changes(before, after)["edges"]
    assert result["unchanged"] == 1
    assert result["changed_ids"] == {"removed": {"other": 1}, "added": {"other": 2}}
    assert result["unrelated_changed_rows"] == 3


def test_changed_tail_in_original_member_rejected(tmp_path):
    path = tmp_path / "rows.tsv"
    data = b"id\tname\nx\tfirst\ny\tsecond\n"
    path.write_bytes(data)
    pin = {"sha256": pal.digest(data)}
    assert pal.original_rows(tmp_path, path.name, {1}, pin)[1][1]["id"] == "x"
    path.write_bytes(data + b"z\tthird\n")
    with pytest.raises(ValueError, match="release member"):
        pal.original_rows(tmp_path, path.name, {1}, pin)
