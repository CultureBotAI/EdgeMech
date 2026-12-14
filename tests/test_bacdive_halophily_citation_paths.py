"""Exercise the September halophily field ownership and cumulative accounting, 2026-12-14."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def readers(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return (importlib.import_module("bacdive_halophily_citation_paths"),
            importlib.import_module("compare_halophily_citations_1116"))


def test_class_and_general_tag_have_separate_named_owners(readers):
    source, _ = readers
    raw = {
        "General": {"keywords": ["non-halophilic"], "@ref": 1},
        "Physiology and metabolism": {"@ref": 2, "halophily": [
            {"halophily level": "non-halophilic", "@ref": 3},
            {"halophily level": "non-halophilic"},
            {"concentration": "non-halophilic", "@ref": 9},
        ]},
        "References": {"title": "non-halophilic", "@ref": 4},
    }
    assert list(source.positions(raw, 12, "non-halophilic")) == [
        ("keyword", "/12/General/keywords/0", 1),
        ("structured", "/12/Physiology and metabolism/halophily/0/halophily level", 3),
        ("structured", "/12/Physiology and metabolism/halophily/1/halophily level", 2),
    ]


def test_seven_frozen_synonyms_exclude_unmapped_terms_and_other_categories(readers):
    source, _ = readers
    assert set(source.TERMS) == {f"METPO:100062{n}" for n in (0, 1, 2, 3, 4, 5, 8)}
    assert list(source.positions({"General": {"keywords": ["extremely halophilic"]}}, 1, "halophilic")) == []


def test_count_all_reference_agreements_once_and_preserve_cohort_roles(readers):
    _, compare = readers
    base = {"ordinal": 2, "occurrence_id": "occ", "row_sha256": "sha", "doi": "work", "route": "keyword+structured",
            "reference_status": "same_doi_on_all_references", "prior_signed": 0, "prior_li_role": "",
            "eligible": 1, "mixed": 1, "public_m5": 0, "registered_m5": 0}
    rows = [base, dict(base, ordinal=4, prior_signed=1), dict(base, ordinal=7, prior_li_role="candidate"),
            dict(base, ordinal=11, reference_status="doi_on_some_references")]
    totals = compare.increments(rows)["work"]
    assert (totals["both_routes_eligible"], totals["additional_to_signed_mixed"],
            totals["additional_to_signed_and_li_mixed"], totals["both_routes_public_m5"]) == (3, 2, 1, 0)
    with pytest.raises(ValueError, match="Duplicate"):
        compare.increments([base, base])
