"""Check signed field ownership, ambiguity, missing references and bibliography-only context."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("count_bacdive_motility_citations_20261210")


def fixture(helper):
    raw = {
        "Morphology": {
            "cell morphology": [
                {"motility": True, "@ref": 1},
                {"motility": " YES ", "@ref": [2, 3]},
                {"motility": False, "@ref": 4},
                {"motility": "no", "@ref": []},
                {"motility": "no", "@ref": [9, None]},
                {"gram stain": "positive", "@ref": 5},
                {"motility": "other", "@ref": 5},
            ]
        },
        "Reference": [
            {"@id": 1},
            {"@id": 2, "pubmed": 37},
            {"@id": "3"},
            {"@id": "03"},
            {"@id": 4},
            {"@id": 5},
        ],
    }
    mentions = [
        {"role": "reference_doi", "reference_pointer": "/0/Reference/0", "normalized_doi": "a"},
        {"role": "reference_doi", "reference_pointer": "/0/Reference/2", "normalized_doi": "b"},
        {"role": "reference_doi", "reference_pointer": "/0/Reference/5", "normalized_doi": "c"},
        {"role": "bibliography_doi", "reference_pointer": None, "normalized_doi": "a"},
        {"role": "record_doi", "reference_pointer": None, "normalized_doi": "record-version"},
    ]
    fields, other = helper.morphology_fields(
        raw, 0, mentions, "motility", helper.OTHER, helper.motility_value
    )
    assert len(other) == 1
    return dict(raw_index=0, fields=fields, other_values=other, record_doi_mentions=mentions)


def test_signed_reference_and_bibliography_accounting(helper):
    records = {3: [fixture(helper)]}
    report = helper.report([{"bacdive_id": 3, "sign": s} for s in ("yes", "no")], records)
    yes, no = report["rows"]
    assert yes["direct_doi_keys"] == ["a"]
    assert yes["reference_bindings"] == {
        "unique_with_doi": 1,
        "unique_without_doi": 1,
        "ambiguous": 1,
        "unique_with_pubmed_value": 1,
    }
    assert no["direct_doi_keys"] == []
    assert no["reference_bindings"] == {
        "unique_without_doi": 1,
        "missing_explicit_reference": 1,
        "unresolved": 1,
        "invalid_reference_id": 1,
    }
    assert len(yes["matching_fields"]) == 2 and len(no["opposite_fields"]) == 2
    assert report["summary"]["both_raw_signs"] == 2
    assert report["released_both_sign_subjects"] == 1
    assert report["occurrences_with_same_key_in_direct_reference_and_own_bibliography"] == 1
    assert report["distinct_record_keys_by_role"] == {
        "bibliography_doi": 1,
        "reference_doi": 3,
        "record_doi": 1,
    }


def test_unresolved_record_or_unmatched_sign_has_no_attached_doi(helper):
    record = fixture(helper)
    row = {"bacdive_id": 3, "sign": "yes"}
    for records, status in [([], "missing_record"), ([record, record], "ambiguous_record")]:
        answer = helper.describe(row, records)
        assert answer["status"] == status and answer["direct_doi_keys"] == []
    record["fields"]["yes"] = []
    entry = helper.describe(row, [record])
    assert entry["status"] == "no_matching_sign"
    assert entry["opposite_fields"] and not entry["direct_doi_keys"]
