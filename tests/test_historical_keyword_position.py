"""One native field and enclosing catalogue reference in the dated historical reader."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_historical_keyword_position_20261211 import raw_position  # noqa: E402


@pytest.fixture
def record():
    return {"General": {"keywords": ["fixture"], "@ref": 4},
            "Reference": [{"@id": 4, "doi/url": "https://www.dsmz.de/collection/example"}]}


def test_keyword_has_only_enclosing_catalogue_reference(record):
    source = raw_position(record, 3, {"fixture"})
    assert source["native_field"] == "/3/General/keywords/0"
    assert source["section_reference_pointer"] == "/3/General/@ref"
    assert source["numbered_item_pointer"] == "/3/Reference/0"
    assert source["item_level_reference"] is None and source["direct_article_identifiers"] == []


@pytest.mark.parametrize("fault", ["sibling", "case", "numbered_duplicate", "paper", "missing_keyword"])
def test_competing_fields_or_different_reference_refused(record, fault):
    if fault == "sibling":
        record["Extra"] = {"title": "fixture"}
    elif fault == "case":
        record["General"]["keywords"] = ["FIXTURE"]
    elif fault == "numbered_duplicate":
        record["Reference"].append({"@id": "04"})
    elif fault == "paper":
        record["Reference"][0]["pubmed"] = "123"
    else:
        record["General"]["keywords"] = []
    with pytest.raises(ValueError):
        raw_position(record, 3, {"fixture"})
