"""Keep a missing PMID, a different indexed paper and a registry DOI distinct."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from resolve_bacdive_med_exceptions_20261210 import (  # noqa: E402
    acquisition_ids,
    doi_records,
    pubmed_summary,
    registered_work,
)


def test_cross_paper_pmid_cannot_substitute_for_raw_doi():
    row = {"raw_doi": "10.11/first", "raw_pmid": "81", "indexed_doi": "10.11/second"}
    assert acquisition_ids(row, {"doi": ["10.11/second"]}, []) == {
        "doi": "10.11/first", "interchangeable_pmid": None,
    }
    row.pop("indexed_doi")
    assert acquisition_ids(row, {"reported_error": "cannot get document summary"}, [])[
        "interchangeable_pmid"
    ] is None
    assert acquisition_ids(row, {"doi": ["10.11/FIRST"]}, [])["interchangeable_pmid"] == "81"


def test_summary_preserves_missing_document_and_rejects_service_errors():
    keyed = {"result": {"uids": ["8"], "8": {"uid": "8", "error": "cannot get document summary"}}}
    assert pubmed_summary(keyed, "8") == {"reported_error": "cannot get document summary"}
    keyed["result"]["8"]["uid"] = "9"
    with pytest.raises(ValueError):
        pubmed_summary(keyed, "8")
    keyed["result"]["8"]["uid"] = "8"
    keyed["result"]["8"]["error"] = "server busy"
    with pytest.raises(ValueError):
        pubmed_summary(keyed, "8")


def test_doi_query_keeps_separate_publication_sources():
    query = 'DOI:"10.11/example"'
    request = {"queryString": query, "resultType": "lite", "cursorMark": "*", "pageSize": 100,
               "sort": "", "synonym": False}
    payload = {"request": request, "hitCount": 1, "resultList": {"result": [
        {"source": "PPR", "id": "PPR8", "doi": "10.11/EXAMPLE"}
    ]}}
    assert doi_records(payload, query, "10.11/example")[0]["pmid"] is None
    payload["resultList"]["result"][0]["doi"] = "10.11/different"
    with pytest.raises(ValueError):
        doi_records(payload, query, "10.11/example")


@pytest.mark.parametrize(("field", "altered"), [
    ("resultType", "core"), ("cursorMark", "next"), ("pageSize", 1), ("pageSize", 100.0),
    ("sort", "DATE"), ("synonym", True),
])
def test_empty_doi_result_still_requires_the_requested_page(field, altered):
    query = 'DOI:"10.11/example"'
    request = {"queryString": query, "resultType": "lite", "cursorMark": "*", "pageSize": 100,
               "sort": "", "synonym": False}
    payload = {"request": request, "hitCount": 0, "resultList": {"result": []}}
    assert doi_records(payload, query, "10.11/example") == []
    request[field] = altered
    with pytest.raises(ValueError):
        doi_records(payload, query, "10.11/example")


def test_registry_requires_exact_identity_and_complete_response():
    payload = {"status": "ok", "message-type": "work-list", "message": {
        "items": [{"DOI": "10.11/other", "type": "journal-article"}], "total-results": 1
    }}
    with pytest.raises(ValueError):
        registered_work(payload, "10.11/example")
    payload["message"]["items"] = []
    with pytest.raises(ValueError):
        registered_work(payload, "10.11/example")
