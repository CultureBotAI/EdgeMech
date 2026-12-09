import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("nonblind_relation_basis_20261209")


def prior(ordinal, digest):
    return {
        "ordinal": ordinal,
        "versions": [{"source": "assessment.json", "sha256": digest, "axis_pointer": "/axes"}],
    }


def test_same_reported_category_can_have_different_bases(audit):
    a = prior(4381744, "a")
    assert audit.primary_basis(a, a) == "strict_endpoint_signature"
    assert audit.primary_basis(prior(4381744, "changed"), a) == "unknown"
    assert audit.primary_basis(prior(100, "unread"), None) == "unknown"
    assert (
        audit.primary_basis(prior(4442647, audit.PROJECT_EXAMPLE), None)
        == "documented_project_convention"
    )
    assert audit.primary_basis(prior(4442647, "changed"), None) == "unknown"


def test_scalar_authored_category_is_not_a_strict_basis(audit):
    a = prior(3076460, "scalar")
    assert audit.primary_basis(a, a) == "unknown"
    assert audit.model_result(None, "unchanged")["strict_domain"] == "unknown"


def test_source_fidelity_update_does_not_replace_relation_source(audit):
    a = prior(3451217, "source")
    update = {"source": "new.json", "sha256": "next", "axis_pointer": "/source_fidelity"}
    assert (
        audit.primary_basis(a | {"versions": [*a["versions"], update]}, a)
        == "strict_endpoint_signature"
    )


def test_shape_comparison_does_not_override_reported_categories(audit):
    checks = {
        "ordinal": 30,
        "occurrence_id": "x",
        "row_sha256": "r",
        "strict_domain": "fails",
        "strict_range": "fails",
        "project_outcome": "accepted_under_house_rule",
    }
    outcomes = audit.model_result(checks, "x", "r")
    with pytest.raises(ValueError, match="different original"):
        audit.model_result(checks, "x", "changed")
    with pytest.raises(ValueError, match="different original"):
        audit.model_result(checks, "wrong", "r")
    rows = [
        outcomes | {"reported_primary_basis": basis, "reported_primary_category": cat}
        for basis, cat in [
            ("strict_endpoint_signature", "INCORRECT"),
            ("documented_project_convention", "CORRECT"),
        ]
    ]
    tally = audit.summarize(rows)
    assert tally["reported_primary_categories"] == {"INCORRECT": 1, "CORRECT": 1}
    assert tally["reported_categories_by_basis"]["documented_project_convention"] == {"CORRECT": 1}
    assert tally["independent_shape_checker"] == [outcomes | {"originals": 2}]
