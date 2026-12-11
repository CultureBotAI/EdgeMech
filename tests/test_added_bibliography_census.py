"""Check native bibliography ownership and the independent counting units (2026-12-11)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_added_bibliography_census_20261211 import added_item, totals  # noqa: E402


def test_count_two_bibliography_items_on_one_raw_record_once_per_case():
    shared = {"doi": "10.9999/work", "raw_record_pointer": "/4", "cases": [1, 2]}
    items = {"/4/External links/literature/1": shared, "/4/External links/literature/2": shared}
    assert totals(items, "cases") == {
        "native_items": 2,
        "works": 1,
        "cases": 2,
        "raw_records": 1,
        "item_case_pairs": 4,
    }


def test_reject_numbered_reference_disguised_as_bibliography():
    ptr = "/4/Reference/2"
    row = {
        "v5_confirmed_doi": "10.9999/work",
        "v4_confirmed_doi": "",
        "openalex_candidate_doi": "10.9999/work",
        "item_pointer": ptr,
        "record_pointer": "/4",
        "pmid": "2",
        "native_role": "bibliography",
        "medra_disposition": "primary_article_verified",
    }
    native = {
        ptr: {
            "bacdive_id": 10,
            "source_role": "bibliography",
            "raw_record_pointer": "/4",
            "pmid": "2",
        }
    }
    with pytest.raises(ValueError, match="Bibliographic work or native item differs"):
        added_item(row, native)
