"""Protect evidence identity and access scope in the 53-key additive join."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import join_bacdive_53_source_observations_20261210 as join  # noqa: E402


def test_source_reported_pmid_stays_separate_from_raw_reference(tmp_path):
    doi = "10.1234/field"
    source = {"reported_pmid": "100", "receipt_sha256": "receipt"}
    index = {"literal": doi, "work": doi, "historical_pmid": None,
             "state": "exact_work_abstract_returned", "source": source}
    observed, status = join.field_observations(tmp_path, doi, {"work_doi": doi}, index, {})
    assert status == "academic_graph_abstract_field"
    assert observed["raw_item_historical_pmid"] is None
    assert observed["semantic_scholar"]["reported_pmid"] == "100"


def test_publisher_route_limit_does_not_count_as_an_abstract(tmp_path):
    doi = "10.1234/unknown"
    index = {"literal": doi, "work": doi, "historical_pmid": None, "state": "index_record_not_found",
             "source": {"receipt_sha256": "receipt"}}
    row = {"literal_doi": doi, "secondary_index_receipt_sha256": "receipt", "publisher": "Provider",
           "publisher_status": "publisher_abstract_availability_unresolved", "route_sources": [],
           "systematic_access_limit": "requires_key", "publisher_evidence": None}
    observed, status = join.field_observations(tmp_path, doi, {"work_doi": doi}, index, {"rows": {doi: row}})
    assert status == row["publisher_status"]
    assert observed["publisher"]["publisher_evidence"] is None
    row["secondary_index_receipt_sha256"] = "other response"
    with pytest.raises(ValueError, match="receipts differ"):
        join.field_observations(tmp_path, doi, {"work_doi": doi}, index, {"rows": {doi: row}})


def test_med_abstract_requires_same_historical_pmid_and_response(tmp_path):
    pair = {"pmid": "123", "core_response_sha256": ["old-response"]}
    med = {"pmid": "123", "core_response_sha256": "different-response"}
    with pytest.raises(ValueError, match="Historical MED identity"):
        join.med_observations(tmp_path, "10.1234/med", {"pairs": [pair]}, med, {})

