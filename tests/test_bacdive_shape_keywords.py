"""Synthetic checks for the eleven held cell-shape records in EdgeMech #345."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_bacdive_shape_keywords_20261209 import keyword_observation


TARGET = {"bacdive_id": 42, "object": "term:shape"}


def record(keywords, cell=None):
    item = {"General": {"BacDive-ID": 42, "keywords": keywords}}
    if cell is not None:
        item["Morphology"] = {"cell morphology": cell}
    return item


def test_repeated_exact_tags_are_distinct_and_have_no_paper_credit():
    aliases = {"tag": "term:shape"}
    raw = record(["tag", "tag in text", "TAG", " tag", {"keyword": "tag"}, "tag"])
    result = keyword_observation(raw, 7, TARGET, aliases, aliases)
    assert result["exact_shape_keywords"] == [
        {"pointer": "/7/General/keywords/0", "raw_keyword": "tag"},
        {"pointer": "/7/General/keywords/5", "raw_keyword": "tag"},
    ]
    assert result["field_linked_doi_credit"] == 0
    assert result["cell_shape_string_fields_present"] == 0


def test_conflicting_or_nonlist_tags_provide_no_alternate_lead():
    aliases = {"ambiguous": "term:shape", "another": "term:other"}
    for value in (["ambiguous", "another"], "ambiguous", None):
        raw = record(value, {"cell shape": "another", "@ref": 3})
        result = keyword_observation(raw, 7, TARGET, aliases, {"another": "term:other"})
        assert result["exact_shape_keywords"] == []
        assert result["cell_shape_string_fields_present"] == 1
        assert result["field_linked_doi_credit"] == 0


def test_check_held_status_against_field_aliases_before_keyword_filter():
    raw = record([], [{"cell shape": " ambiguous ", "@ref": 9}])
    with pytest.raises(ValueError, match="actually matches"):
        keyword_observation(raw, 7, TARGET, {"ambiguous": "term:shape"}, {})
    with pytest.raises(ValueError, match="identity"):
        keyword_observation(record([]), 7, dict(TARGET, bacdive_id=99), {}, {})
