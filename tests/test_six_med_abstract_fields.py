"""December 2026. Check the six-record abstract-shape comparison."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import compare_six_med_abstract_fields_20261210 as fields  # noqa: E402


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ({}, "ABSENT"),
        ({"a": None}, "NULL"),
        ({"a": ""}, "EMPTY"),
        ({"a": " <p>&nbsp;</p>  "}, "MARKUP_OR_WHITESPACE"),
        ({"a": "<p>No abstract available.</p>"}, "PLACEHOLDER"),
        ({"a": "<jats:title>Summary</jats:title>"}, "PLACEHOLDER"),
        ({"a": "<jats:title>Summary</jats:title><jats:p>A sentence.</jats:p>"}, "TEXT"),
        ({"a": "<jats:p>A sentence.</jats:p>"}, "TEXT"),
    ],
)
def test_absent_empty_and_text_are_distinct(source, expected):
    result = fields.abstract_shape(source, "a")
    assert result["field_state"] == expected
    assert (result["raw_sha256"] is None) == (source.get("a") is None)


def test_wrong_type_and_title_markup():
    with pytest.raises(ValueError, match="scalar"):
        fields.abstract_shape({"a": []}, "a")
    assert fields.words("<i>N. examples</i>: the study.") == fields.words("N. examples — the study")


def test_nonmatching_title_is_kept_separate_from_text_evidence():
    assert fields.corresponding_state(None) == "NO_WORK"
    assert (
        fields.corresponding_state({"field_state": "TEXT", "normalized_title_match": False})
        == "TITLE_DIFFERS"
    )
