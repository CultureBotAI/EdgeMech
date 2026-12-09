"""Guard the independent field-reference audit against overinterpreting an absent DOI link."""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_bacdive_shape_field_joins_20261209 import shape_values, uncatalogued_owner


def test_omitted_catalogue_anchor_can_have_one_real_reference():
    ids = Counter({"7": 1, "8": 2})
    assert uncatalogued_owner({"@ref": 7}, ids) == {"unique_raw_reference_without_literal_bibliographic_doi"}
    assert uncatalogued_owner({"@ref": ["008", 9, False]}, ids) == {
        "raw_ambiguous_reference", "raw_missing_reference", "raw_invalid_reference"
    }
    assert uncatalogued_owner({"@ref": []}, ids) == {"raw_empty_reference_list"}
    assert uncatalogued_owner({}, ids) == {"raw_owner_has_no_at_ref"}


def test_leaf_keeps_its_actual_reference_owning_object():
    inner = {"cell shape": "B", "@ref": 22}
    outer = {"cell shape": ["A", inner], "@ref": 11}
    assert list(shape_values(outer["cell shape"], "/owner", "/owner/cell shape", outer)) == [
        ("A", "/owner", outer), ("B", "/owner/cell shape/1", inner)
    ]
