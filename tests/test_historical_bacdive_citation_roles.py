"""Check per-occurrence incidence and DOI deduplication across raw source roles."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from attach_historical_bacdive_citations_77_20261211 import role_summary  # noqa: E402


def test_raw_role_counts_and_key_union():
    reference = {"role": "reference_doi", "normalized_doi": "10.1234/example"}
    bibliography = dict(reference, role="bibliography_doi")
    text_candidate = {"role": "text_candidate"}
    result = role_summary([reference, reference, bibliography, text_candidate])
    assert result["raw_mention_incidences"] == {
        "reference_doi": 2,
        "bibliography_doi": 1,
        "text_candidate": 1,
    }
    assert result["distinct_normalized_keys_by_role"] == {
        "reference_doi": ["10.1234/example"],
        "bibliography_doi": ["10.1234/example"],
    }
    assert result["distinct_normalized_keys"] == ["10.1234/example"]
    assert role_summary([])["distinct_normalized_keys"] == []


def test_unknown_role_is_rejected():
    with pytest.raises(ValueError, match="Unknown raw DOI role"):
        role_summary([{"role": "direct_field"}])
