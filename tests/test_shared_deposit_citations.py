"""Check record ownership, physical multiplicity and census identity, 2026-12-13."""
import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts/adhoc/count_shared_deposit_citations.py"
SPEC = importlib.util.spec_from_file_location("shared_deposit_citations", PATH)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def row(ordinal, record, target, *typed):
    return {"ordinal": ordinal, "occurrence_id": str(ordinal), "row_sha256": str(ordinal),
            "bacdive_id": record, "target": target, "own_reference_dois": typed}


def test_only_distinct_records_can_contribute_another_owners_qualified_pair():
    rows = [row(1, 11, "A", "x", "y"), row(2, 11, "A"), row(3, 12, "A", "x"),
            row(4, 13, "A", "y"), row(5, 14, "B", "z")]
    result = audit.count_shared(rows, {1: {"x", "y"}, 3: {"x"}, 5: {"z"}}, {4: ("4", "4")})
    assert result["pairs_supported_by_both"] == 4
    assert result["cross_record_pairs"] == 4  # row 2: x; row 3: y; row 4: x and y
    assert result["receiving_originals"] == 3
    assert result["cross_record_pairs_on_enrolled_originals"] == 2
    assert result["distinct_cross_record_dois"] == 2
    assert result["shared_deposit_identifiers"] == 1


def test_unproven_doi_and_wrong_census_identity():
    rows = [row(1, 11, "A", "x"), row(2, 12, "A")]
    assert audit.count_shared(rows, {1: {"y"}}, {})["cross_record_pairs"] == 0
    with pytest.raises(ValueError, match="Census identity"):
        audit.count_shared(rows, {}, {1: ("2", "1")})


def test_census_occurrence_cannot_move_to_another_ordinal_or_appear_twice():
    rows = [row(1, 11, "A", "x"), row(2, 12, "A")]
    with pytest.raises(ValueError, match="Census identity"):
        audit.count_shared(rows, {}, {3: ("2", "2")})
    with pytest.raises(ValueError, match="Repeated census occurrence"):
        audit.count_shared(rows, {}, {2: ("2", "2"), 3: ("2", "2")})
    assert audit.count_shared(rows, {}, {1: ("1", "1"), 3: ("3", "1")})["originals_in_census"] == 1
