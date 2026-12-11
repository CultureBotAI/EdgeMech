"""Regression checks for duplicate-family and predecessor-delta validation in #944."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from extend_literal_doi_field_family_20261211 import check_deltas, check_new_family  # noqa: E402


@pytest.mark.parametrize(
    "previous",
    [
        {"rows": [{"family_2000002_roles": []}]},
        {"rows": [{"field_family_roles": {"METPO:2000002": ["possible"]}}]},
        {"rows": [], "family_successor_receipts": {"METPO:2000002": "old"}},
    ],
)
def test_existing_family_is_rejected(previous):
    with pytest.raises(ValueError, match="already applied"):
        check_new_family(previous, "METPO:2000002")
    check_new_family(previous, "METPO:2000003")


def test_prior_qualification_cannot_satisfy_a_reported_promotion():
    coverage = {"qualified_added": ["b"], "possible_added": [], "promoted": ["b"]}
    old = [{"doi": "a", "strongest_field_status": "qualified"},
           {"doi": "b", "strongest_field_status": "alternative_only"}]
    check_deltas(old, {"a", "b"}, {"a", "b"}, coverage)
    old[1]["strongest_field_status"] = "qualified"
    with pytest.raises(ValueError, match="Predecessor disagrees"):
        check_deltas(old, {"a", "b"}, {"a", "b"}, coverage)
