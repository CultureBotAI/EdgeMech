"""Keep strict failures, unevaluable endpoints, house allowances and METPO binding distinct."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from audit_bacdive_shape_models_20261209 import endpoint, project_result, strict_side
from bacdive_shape_model_authorities_20261209 import class_ancestry
from check_bacdive_shape_model_cohort_20261209 import readback


def test_multiple_or_missing_release_nodes_have_no_selected_categories():
    one = {"category": "biolink:OntologyClass|biolink:PhenotypicQuality", "name": "shape", "description": ""}
    a = (1, "row-one", one)
    b = (2, "row-two", one)
    assert endpoint([]) == ({"binding": "missing", "categories": [], "members": []}, {})
    result, selected = endpoint([a, b])
    assert selected == {} and result["binding"] == "ambiguous" and len(result["members"]) == 2
    assert endpoint([a])[0]["description_present"] is False


def test_mixin_fit_unknown_category_and_description_are_separate():
    classes = {"leaf": {"mixins": ["mixin"]}, "mixin": {"is_a": "parent"}, "parent": {"description": "known"}}
    toolkit = SimpleNamespace(get_element=lambda curie: SimpleNamespace(name="leaf") if curie == "known" else None)
    checker = {"_toolkit": lambda: toolkit}
    parents, complete, described = class_ancestry(classes, checker, ["known"])
    assert complete and not described
    assert strict_side("parent", parents, complete) == "passes"
    assert strict_side("other", parents, complete) == "fails"
    parents, complete, _ = class_ancestry(classes, checker, ["unknown", "known"])
    assert strict_side("parent", parents, complete) == "passes"
    assert strict_side("other", parents, complete) == "unresolved"


def test_acceptance_requires_both_evaluable_endpoints_and_an_actual_check():
    info = SimpleNamespace(severity="INFO", message="Domain/range OK across 1 constrained edges")
    allowance = SimpleNamespace(severity="INFO", message="under a house allowance")
    warning = SimpleNamespace(severity="WARNING", message="violations")
    assert project_result([info], False) == "unresolved"
    assert project_result([info], True) == "accepted_strictly"
    assert project_result([allowance, info], True) == "accepted_under_house_rule"
    assert project_result([allowance, warning], True) == "violation"
    with pytest.raises(ValueError, match="skipped"):
        project_result([], True)


def test_reopened_population_requires_its_measured_bytes(tmp_path):
    artifact = tmp_path / "result.json"
    artifact.write_text('{"rows":[],"selected_ordinal":null}')
    with pytest.raises(ValueError, match="measured bytes"):
        readback(artifact, tmp_path / "unused-inventory")


def test_unregistered_ordinal_cannot_choose_its_own_digest(tmp_path):
    artifact = tmp_path / "other.json"
    artifact.write_text('{"rows":[],"selected_ordinal":3154309,"expected_sha256":"supplied-by-artifact"}')
    with pytest.raises(ValueError, match="independent expected"):
        readback(artifact, tmp_path / "unused-inventory")
    with pytest.raises(ValueError, match="measured bytes"):
        readback(artifact, tmp_path / "unused-inventory", "0" * 64)
