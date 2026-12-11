"""Synthetic controls for source-keyed bibliographic comparison only."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_residual_openalex_bibliography_20261211 import (  # noqa: E402
    compare_fields,
    page_range,
    project_page,
)


def example():
    return ({"pubdate": "1986 Apr", "title": "An example.", "volume": "4", "issue": "1", "pages": "219-26"},
            {"title": "An <i>example</i>", "publication_year": 1986,
             "biblio": {"volume": "4", "issue": "1", "first_page": "219", "last_page": "226"}})


def test_short_range_and_formatting_are_reported_separately_from_disagreement():
    pubmed, work = example()
    assert page_range("219-26") == ("219", "226")
    assert compare_fields(pubmed, work)[1] == "bibliographically_corroborated"
    work["biblio"]["first_page"] = "220"
    statuses, decision = compare_fields(pubmed, work)
    assert statuses["first_page"] == "differ" and decision == "candidate_discrepant"


def test_insufficient_coordinates_do_not_confirm_a_candidate():
    pubmed, work = example()
    work["biblio"] = {}
    assert compare_fields(pubmed, work)[1] == "candidate_insufficient"


def test_same_pmid_and_two_doi_fields_are_required():
    pubmed, work = example()
    url = "https://doi.org/10.1234/example"
    work.update(id="https://openalex.org/W1", doi=url, ids={
        "openalex": "https://openalex.org/W1", "pmid": "https://pubmed.ncbi.nlm.nih.gov/99/", "doi": url})
    expected = {"99": {"status": "same_work_doi", "matches": [{"doi": "10.1234/example", "work_doi": url,
                 "typed_doi": url, "result_index": 0, "work": work["id"]}]}}
    summaries = {"99": {"uid": "99", "fields": pubmed, "source_sha256": "a"*64}}

    def compare():
        raw = json.dumps({"meta": {"count": 1}, "results": [work]}).encode()
        return project_page(raw, {"requested": ["99"], "sha256": hashlib.sha256(raw).hexdigest()}, expected, summaries)

    assert compare()["99"]["works"][0]["bibliographic_status"] == "bibliographically_corroborated"
    work["ids"]["doi"] = "https://doi.org/10.1234/different"
    with pytest.raises(ValueError, match="Discordant"):
        compare()
    work["ids"]["pmid"] = "https://pubmed.ncbi.nlm.nih.gov/98/"
    with pytest.raises(ValueError, match="identity"):
        compare()
