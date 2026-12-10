"""Guard the individual publisher controls and the 46-key access distinction."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import measure_bacdive_publisher_abstracts_20261210 as check  # noqa: E402


def observation(doi, text="The authors describe the original specimen."):
    url, boundary = check.CONTROLS[doi]
    return {"title": "Original title", "url": url, "observed_utc": "2026-12-10T22:55:00+00:00",
            "section_lines": ["## Abstract", text, boundary]}


def case():
    return {"registry_titles": ["Original title"], "state": "index_record_not_found",
            "source": {"receipt_sha256": "a" * 64}, "record_local_field_mentions": 1,
            "typed_mentions": {"reference_doi": 1, "bibliography_doi": 0}, "historical_pmid": None}


@pytest.mark.parametrize("changes", [
    {"title": "Different title"},
    {"url": "https://example.org/other"},
    {"section_lines": ["## Abstract", "Description of this work…", "* Published Online:"]},
    {"section_lines": ["## Abstract", "No abstract is available for this article.", "* Published Online:"]},
    {"section_lines": ["## Abstract", "Original text", "## Methods", "* Published Online:"]},
    {"section_lines": ["## Abstract", "Original text"]},
])
def test_reject_wrong_or_incomplete_section(changes):
    with pytest.raises(ValueError):
        check.section_receipt(check.FIRST, case(), {**observation(check.FIRST), **changes})


def test_report_separates_restricted_and_book_from_observed():
    receipts = {doi: check.section_receipt(doi, case(), observation(doi)) for doi in check.CONTROLS}
    cases = {doi: case() for doi in [*receipts, check.BOOK, "10.1016/other"]}
    result = check.inventory(cases, receipts)
    assert result["publisher_status_counts"] == {"complete_publisher_abstract_observed": 2,
                                                 "book_doi_no_article_abstract_assessed": 1,
                                                 "publisher_abstract_availability_unresolved": 1}
    assert result["rows"]["10.1016/other"]["publisher_evidence"] is None
    proof = result["rows"][check.FIRST]["publisher_evidence"]
    assert proof["abstract_sha256"] == check.digest(b"The authors describe the original specimen.")
    assert "specimen" not in str(result)
