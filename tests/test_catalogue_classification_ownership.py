"""Test fixed-class citation ownership, ambiguous positions and record-local boundaries."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_catalogue_classification_owners_20261211 import owner_evidence


def sample():
    return {
        "General": {},
        "Safety information": {"risk assessment": {"biosafety level": "1", "@ref": 4}},
        "Reference": [
            {"@id": 4, "doi/url": "https://doi.org/10.5555/sample"},
            {"@id": 5, "doi/url": "10.5555/other"},
        ],
    }


def test_unique_immediate_parent_keeps_only_its_own_reference():
    state, positions, roles = owner_evidence(sample(), 7)
    assert state == "unique_source_field"
    assert positions[-1] == ["/7/Reference/0", 4]
    assert roles == ["doi", "10.5555/sample"]


@pytest.mark.parametrize(
    "change,expected",
    [
        ("competing_keyword", "possible_keyword_writer"),
        ("alternative_spelling", "possible_alternate_field_spelling"),
        ("scalar_keyword", "possible_keyword_writer"),
        ("duplicate_item", "absent_or_ambiguous_numbered_item"),
        ("invalid_ref", "missing_or_unresolved_immediate_reference"),
    ],
)
def test_competing_and_unresolved_sources_remain_unattributed(change, expected):
    record = sample()
    section = record["Safety information"]
    item = section["risk assessment"]
    if change == "competing_keyword":
        record["General"]["keywords"] = ["BSL-1"]
    elif change == "alternative_spelling":
        section["risk assessment"] = [item, {"biosafety level": "BSL-1", "@ref": 5}]
    elif change == "scalar_keyword":
        record["General"]["keywords"] = "tag1"
    elif change == "duplicate_item":
        record["Reference"].append(deepcopy(record["Reference"][0]))
    else:
        item["@ref"] = True
    assert owner_evidence(record, 7) == (expected, [], [])


@pytest.mark.parametrize(
    "reference,expected",
    [
        (4, "alternative_fields_same_numbered_source"),
        (5, "alternative_fields_different_numbered_sources"),
    ],
)
def test_alternative_fields_preserve_reference_consensus(reference, expected):
    record = sample()
    first = record["Safety information"]["risk assessment"]
    record["Safety information"]["risk assessment"] = [first, {**first, "@ref": reference}]
    state, positions, roles = owner_evidence(record, 7)
    assert state == expected
    assert positions[0][0] != positions[1][0]
    assert ("10.5555/other" in roles) == (reference == 5)
