"""Guard exact PMID matching and the distinction between deletion and DOI identity."""

import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_bacdive_deleted_pmids_20261210 import compare, listed_pmids  # noqa: E402


def test_complete_decimal_identifiers_only():
    snapshot = gzip.compress(b"1234\n456\r\n")
    assert listed_pmids(snapshot, {b"123", b"456"}) == {"456"}


@pytest.mark.parametrize("invalid", [b"", b"123\n0\n", b"123\n456,789\n"])
def test_reject_invalid_snapshot_even_after_a_match(invalid):
    with pytest.raises(ValueError):
        listed_pmids(gzip.compress(invalid), {b"123"})


def test_deleted_record_keeps_literal_source_and_prior_acquisition_decision():
    row = {
        "original": {"raw_doi": "10.1/example", "raw_pmid": "123", "status": "PMID_NOT_RETURNED"},
        "pubmed_by_raw_pmid": {"result": {"reported_error": "cannot get document summary"}},
        "acquisition_identifiers": {"doi": "10.1/example", "interchangeable_pmid": None},
    }
    result, = compare([row], {"123"})
    assert result["in_deleted_pmid_list"] is True
    assert result["raw_pmid"] == "123"
    assert result["acquisition_identifiers"] == row["acquisition_identifiers"]
