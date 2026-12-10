"""Keep field attribution, source ambiguity, and two original occurrences distinct."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from join_signed_gram_citations_20261210 import describe, report  # noqa: E402


def observation(pointer, resolution, *keys):
    items = [{"doi_mentions": [{"normalized_doi": key} for key in keys]}]
    return {"field_pointer": pointer, "bindings": [{"resolution": resolution, "items": items}]}


def test_direct_key_stays_on_matching_sign_and_unique_parent():
    record = {
        "observations": {"positive": [observation("/positive", "unique", "10.5555/positive")],
                         "negative": [observation("/negative", "ambiguous", "10.5555/ambiguous")]},
        "record_doi_mentions": [{"normalized_doi": "10.5555/bibliography", "role": "bibliography_doi"}],
    }
    positive = {"ordinal": 1, "bacdive_id": 1, "sign": "positive"}
    negative = {"ordinal": 2, "bacdive_id": 1, "sign": "negative"}
    data = report([positive, negative], {1: [record]}, "full")
    first, second = data["occurrences"]
    assert first["direct_doi_keys"] == ["10.5555/positive"]
    assert second["direct_doi_keys"] == []
    assert second["status"] == "matching_field_record_dois_only"
    assert second["has_reference_gap"] is True
    assert data["summary"]["occurrences"] == 2
    assert data["summary"]["distinct_subjects"] == 1
    assert data["summary"]["distinct_direct_doi_keys"] == 1


def test_absent_or_ambiguous_source_never_claims_a_field():
    row = {"ordinal": 1, "bacdive_id": 1, "sign": "negative"}
    record = {"observations": {"positive": [], "negative": []}, "record_doi_mentions": []}
    for records, expected in [([], "missing_record"), ([record, record], "ambiguous_record"),
                              ([record], "no_matching_raw_sign")]:
        result = describe(row, records)
        assert result["status"] == expected
        assert result["direct_doi_keys"] == result["fields"] == []
