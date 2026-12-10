"""Residual MED selection and observation tests, including multiple PMIDs per DOI."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import measure_bacdive_residual_med_abstracts_20261210 as access  # noqa: E402
import select_bacdive_residual_med_abstracts_20261210 as inventory  # noqa: E402
import summarize_bacdive_residual_med_abstracts_20261210 as totals  # noqa: E402


def test_summary_keeps_multiple_pair_outcomes_on_the_same_key():
    rows = inventory.rows_for(
        [("a", "1"), ("a", "2"), ("b", "3"), ("c", "4")],
        {"a": {"bibliography": 1}, "b": {"unique_field_link": 1}, "c": {"reference": 1}},
        {"b"},
        {("a", "1"): [{"abstract_sha256": None, "response_sha256": "prior"}]},
        {"c": {"m1_2114_pdf"}},
        {},
    )
    compiler = {
        "articles": {
            "b": {
                "pmid": "3",
                "returned_doi": "b",
                "med_mapping": "frozen_doi_med_pair",
                "abstract_sha256": "abc",
                "response_sha256": "compiler",
                "exact_identifiers_returned": True,
            }
        }
    }
    result = totals.summarize(
        {"rows": rows},
        compiler,
        {
            "rows": [
                {
                    "doi": "a",
                    "pmid": "2",
                    "status": "EXACT_ABSTRACT",
                    "abstract_sha256": "new-text",
                    "core_response_sha256": "new",
                }
            ]
        },
    )
    assert result["pairs"] == 4 and result["keys"] == 3
    assert result["status_combinations_by_key"]["EXACT_ABSTRACT+EXACT_NO_ABSTRACT"] == 1
    assert result["statuses_by_pair"]["HELD_OTHER_TEXT_CORE_UNMEASURED"] == 1
    assert result["key_roles"]["bibliography_only"]["exact_CORE_abstract"] == 1
    pairs = result["by_doi"]["a"]["pairs"]
    assert [(r["pmid"], r["abstract_sha256"], r["core_response_sha256"]) for r in pairs] == [
        ("1", None, ["prior"]),
        ("2", "new-text", ["new"]),
    ]
    (held,) = result["by_doi"]["c"]["pairs"]
    assert held["prior_text_sources"] == ["m1_2114_pdf"]
    assert held["core_response_sha256"] == [] and held["abstract_sha256"] is None


def test_duplicate_doi_retains_each_pmid_and_previous_measurement():
    pairs = [("a", "1"), ("a", "2"), ("b", "3"), ("c", "4"), ("d", "5")]
    roles = {d: {"bibliography": 1} for d, _ in pairs}
    rows = inventory.rows_for(
        pairs,
        roles,
        {"b"},
        {("a", "1"): [{"abstract_sha256": None}]},
        {"c": {"historical_pdf"}},
        {"5": {"m1_pmid_abstract"}},
    )
    assert [r["selection"] for r in rows] == [
        "previously_measured_CORE",
        "unmeasured_for_this_enrollment",
        "active_separate_owner",
        "other_retained_publication_text",
        "other_retained_publication_text",
    ]
    assert rows[0]["prior_core"] != rows[1]["prior_core"]
    assert rows[-1]["prior_text_sources"] == ["m1_pmid_abstract"]


def test_groups_reuse_exact_first_and_second_queries():
    targets = {str(n): "a" for n in range(1, 149)}
    targets[access.PILOT] = access.PILOT_DOI
    full = access.select_groups(targets, "full")
    assert access.select_groups(targets, "pilot") == full[:1]
    assert access.select_groups(targets, "page") == full[:2]
    flat = [p for page in full for p in page]
    assert len(flat) == len(set(flat)) == len(targets)


@pytest.mark.parametrize(
    ("item", "state"),
    [
        (None, "PMID_NOT_RETURNED"),
        ({"title": "Old"}, "INDEXED_DOI_ABSENT"),
        ({"title": "Old", "doi": "b", "abstractText": "Other paper"}, "DOI_DIFFERS"),
        ({"title": "Old", "doi": "a", "abstractText": "<p>&nbsp;</p>"}, "EXACT_NO_ABSTRACT"),
        ({"title": "New", "doi": "a", "abstractText": "<p>Abstract</p>"}, "EXACT_ABSTRACT"),
    ],
)
def test_observation_preserves_returned_identity_and_missing_text(item, state):
    row = access.measured("1", "a", ("Old", "lite"), item, "core")
    assert row["status"] == state
    assert bool(row["abstract_sha256"]) == (state == "EXACT_ABSTRACT")
    if state == "EXACT_ABSTRACT":
        assert row["title_agrees_literally"] is False


def test_wrong_abstract_shape_does_not_become_a_zero():
    with pytest.raises(ValueError, match="Abstract must be text"):
        access.measured(
            "1", "a", ("T", "old"), {"doi": "a", "title": "T", "abstractText": []}, "new"
        )
