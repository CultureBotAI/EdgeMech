"""Check September source roles for descriptive temperature classes, 2026-12-14."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_temperature_keyword_citations")


def test_general_tag_uses_its_parent_and_keeps_distinct_matching_positions(reader):
    record = {
        "General": {"@ref": 4, "keywords": ["hyperthermophilic", "THERMOPHILIC", " thermophilic "]},
        "Culture and growth conditions": {"culture temp": {"@ref": 9, "temperature": "thermophilic"}},
    }
    assert list(reader.tag_positions(record, 1, "thermophilic")) == [
        ("keyword", "/1/General/keywords/1", 4), ("keyword", "/1/General/keywords/2", 4)]


def test_shared_route_accepts_trimmed_scalar_but_does_not_lowercase_it(reader):
    record = {"General": {"keywords": " mesophilic ", "@ref": 5}}
    assert list(reader.tag_positions(record, 6, "mesophilic")) == [("keyword", "/6/General/keywords", 5)]
    record["General"]["keywords"] = "MESOPHILIC"
    assert not list(reader.tag_positions(record, 6, "mesophilic"))


def test_keyword_candidate_overlap_and_distinct_review_cohorts(reader):
    compare = importlib.import_module("compare_temperature_keyword_citations_1115")
    row = {"ordinal": 3, "occurrence_id": "occ", "row_sha256": "hash", "doi": "work",
           "keyword_shape": "keyword_array", "endpoint": "METPO:1000616", "eligible": 1, "mixed": 1,
           "public_m5": 0, "registered_m5": 0, "prior_source_roles": "", "prior_li_role": "General",
           "reference_status": "same_doi_on_all_references"}
    counts = compare.increments([dict(row, reference_status="doi_on_some_references"), row])["work"]
    assert counts["thermophilic_mixed"] == counts["keyword_array_mixed"] == counts["additional_to_signed_mixed"] == 1
    assert counts["additional_to_signed_and_li_mixed"] == counts["thermophilic_public_m5"] == 0
    assert compare.increments([dict(row, prior_source_roles="seven")])["work"]["additional_to_signed_mixed"] == 0
    with pytest.raises(ValueError, match="Duplicate qualified"):
        compare.increments([row, row])


def test_temperature_export_inherits_each_prior_union(reader):
    exporter = importlib.import_module("append_temperature_keyword_citations_1115")
    prior = {}
    for n, group in enumerate(exporter.GROUPS):
        prior[f"microaerotolerant_signed_union_{group}"] = 8 - n
        prior[f"microaerotolerant_union_with_li_candidates_{group}"] = 10 - n
    values = exporter.new_cells(prior, {"additional_to_signed_eligible": 2, "additional_to_signed_and_li_eligible": 1})
    assert values["temperature_signed_union_eligible"] == 10
    assert values["temperature_union_with_li_candidates_eligible"] == 11
    assert values["temperature_signed_union_registered_m5"] == 5
