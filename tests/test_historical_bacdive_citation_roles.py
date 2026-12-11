"""Check per-occurrence incidence and DOI deduplication across raw source roles."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from attach_historical_bacdive_citations_77_20261211 import (  # noqa: E402
    index_for,
    publish_exports,
    role_summary,
)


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


def test_portable_exports_and_separate_pilot_names(tmp_path):
    row = {
        "ordinal": 1,
        "occurrence_id": "urn:one",
        "row_sha256": "row",
        "census_partition_sha256": "partition",
    }
    mentions = [{"role": "reference_doi", "normalized_doi": "10.1234/example"}]
    entry = {
        **row,
        "report_path": "lookups/1.json",
        "report_sha256": "digest",
        "record_resolution": "all_ids_have_raw_records",
        **role_summary(mentions),
    }
    index = index_for([entry], mentions)
    publish_exports(tmp_path, [row], index, True)
    publish_exports(tmp_path, [row], index, False)
    assert (tmp_path / "index-77.tsv").read_bytes() == (tmp_path / "pilot-index.tsv").read_bytes()
    assert (tmp_path / "lookup-reports.sha256").read_text() == "digest  lookups/1.json\n"
    assert (tmp_path / "roster-77.tsv").read_text() == "1\turn:one\trow\tpartition\n"
    assert (tmp_path / "distinct-role-keys.tsv").read_text() == "reference_doi\t10.1234/example\n"
    assert (tmp_path / "distinct-keys.txt").read_text() == "10.1234/example\n"
