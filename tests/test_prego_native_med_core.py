"""Check private PREGO abstract measurement and occurrence unions. December 2026."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import prego_native_med_core_20261210 as audit  # noqa: E402


@pytest.mark.parametrize(("item", "status"), [
    (None, "MED_NOT_RETURNED"),
    ({}, "FIELD_ABSENT"),
    ({"abstractText": None}, "FIELD_NULL"),
    ({"abstractText": "<p> </p>"}, "EMPTY_TEXT"),
    ({"abstractText": "<p>Abstract</p>"}, "PLACEHOLDER"),
    ({"abstractText": "<jats:title>Summary</jats:title>"}, "PLACEHOLDER"),
    ({"abstractText": "<b>Abstract:</b> No abstract available."}, "PLACEHOLDER"),
    ({"abstractText": "N/A"}, "PLACEHOLDER"),
])
def test_nulls_are_disjoint(item, status):
    row = audit.observation(item, "a")
    assert row["status"] == status
    assert row["abstract_sha256"] is None


def test_exact_field_hash_and_access_flags():
    value = " <b>Summary</b><p>A short account.</p> "
    row = audit.observation({"abstractText": value, "isOpenAccess": "N"}, "a")
    assert row["status"] == "TEXT" and row["format"] == "europe_pmc_med_core"
    assert row["abstract_characters"] == len(value.strip())
    assert row["abstract_sha256"] == audit.digest(value.encode())
    assert row["source_sha256"] == "a" and row["open_access_flag"] == "N"
    assert value not in row.values()
    with pytest.raises(ValueError):
        audit.observation({"abstractText": []}, "a")


def test_mixed_occurrences_repeat_mentions_but_count_once():
    rows = [{"ordinal": 1, "source_pmids": ["12", "11", "12"]},
            {"ordinal": 2, "source_pmids": ["12", "14"]},
            {"ordinal": 3, "source_pmids": ["13"]}]
    traced, counts = audit.coverage(rows, {"11"}, {"12"})
    assert counts == {"both": 1, "additional_only": 1, "no_measured_text": 1}
    assert traced[0]["source_pmids"] == ["12", "11", "12"]
    assert traced[0]["additional_pmids_with_text"] == ["12", "12"]
