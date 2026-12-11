"""Test the combined return's separate ordinary, registration and credit counts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from extend_ordinary_census_task101_20261211 import ORDINAL, check_scope  # noqa: E402


@pytest.fixture
def owner():
    return {
        "schema": "edgemech-public-combined-final-owner-return/v1",
        "visibility": "PUBLIC_STATUS_ONLY",
        "task": "Ordinary Task101",
        "finite_summary": {
            "selected_original": ORDINAL,
            "ordinary_completion_delta": 1,
            "source_registration_completion_delta": 1,
            "qualified_paired_delta": 0,
            "formal_credit_added": 0,
            "calibration_credit_added": 0,
            "production_credit_added": 0,
            "scientific_credit_added": 0,
            "new_quoted_words": 0,
            "canonical_saves": 0,
        },
        "source_accounting321": {
            "source_registration_added_assessments": 0,
            "source_registration_added_credit": 0,
        },
    }


def test_separate_completed_registration_is_in_scope(owner):
    check_scope(owner)


@pytest.mark.parametrize(
    ("section", "key", "wrong"),
    [
        ("finite_summary", "ordinary_completion_delta", 0),
        ("finite_summary", "ordinary_completion_delta", 2),
        ("finite_summary", "selected_original", ORDINAL + 1),
        ("finite_summary", "qualified_paired_delta", 1),
        ("finite_summary", "formal_credit_added", 1),
        ("source_accounting321", "source_registration_added_assessments", 1),
    ],
)
def test_refuse_different_accounting(owner, section, key, wrong):
    owner[section][key] = wrong
    with pytest.raises(ValueError, match="accounting scope"):
        check_scope(owner)
