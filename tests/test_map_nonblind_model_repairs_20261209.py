import importlib
from pathlib import Path

import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("map_nonblind_model_repairs_20261209")


def test_one_original_has_a_verified_relation_and_separate_node_fix(module):
    axes = dict(claim="CONTRADICTED_AS_STATED", subject_node="INCORRECT", object_node="CORRECT")
    result = module.status(7773546, axes)
    assert "October" in result["existing_claim_repair"]
    assert "#2098" in result["subject_node"]
    assert result["object_node"] is None


def test_correctly_typed_node_can_be_selected_for_the_wrong_original(module):
    axes = dict(claim="SUPPORTED_AS_STATED", subject_node="INCORRECT", object_node="CORRECT")
    result = module.status(3379441, axes)
    assert "#2090" in result["subject_node"]
    assert "narrower scope" in result["relation"]
    assert result["existing_claim_repair"] is None


def test_missing_previously_mapped_claim_refused(module):
    with pytest.raises(ValueError, match="inventory differs"):
        module.status(16880055, dict(claim="SUPPORTED_AS_STATED"))


@pytest.mark.parametrize(
    "number,claim,object_category,expected",
    [
        (7504, "INSUFFICIENT_EVIDENCE", "CORRECT", ("kit, well and edition", "#416")),
        (7505, "CONTRADICTED_AS_STATED", "INCORRECT", ("#2067", "still omits the assay context")),
        (7526, "SUPPORTED_AS_STATED", "CORRECT", ()),
        (7608, "SUPPORTED_AS_STATED", "CORRECT", ()),
    ],
)
def test_distinct_activity_relation_reasons(module, number, claim, object_category, expected):
    finding = module.status(
        number, dict(claim=claim, subject_node="INCORRECT", object_node=object_category)
    )
    relation = finding["relation"]
    assert relation.startswith("induced input range; KG #2068")
    if expected:
        assert all(text in relation for text in expected)
    else:
        assert relation == "induced input range; KG #2068"
