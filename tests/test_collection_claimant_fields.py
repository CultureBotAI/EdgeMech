"""Distinguish an accession repeated in one scalar from an accession on two records."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_collection_claimant_fields_20261212")


def field(helper, index, reference):
    parent = {"@ref": 7, "culture collection no.": "TEST 1), TEST 1"}
    raw = {"General": {"BacDive-ID": 40 + index}, "Reference": [{"@id": 7, "doi/url": reference}]}
    return helper.claim_field(raw, index, f"/{index}/External links/culture collection no.", parent,
                              [{"index": 0, "source": "TEST 1)", "literal": False},
                               {"index": 1, "source": " TEST 1", "literal": True}])


def test_repeated_tokens_preserve_the_field_owner(helper):
    row = {"doi": "10.1234/example", "witnesses": "[]"}
    result = helper.bindings(row, [field(helper, 0, row["doi"])])
    assert result["total_tokens"] == 2
    assert result["class"] == "unique_field"
    assert result["field_and_item_proven"]


def test_same_reference_number_on_different_records(helper):
    row = {"doi": "10.1234/example", "witnesses": "[]"}
    fields = [field(helper, 0, row["doi"]), field(helper, 1, "https://example.org/catalogue/2")]
    result = helper.bindings(row, fields)
    assert result["class"] == "multiple_owner"
    assert result["native_ref_id_values"] == ["7"]
    assert result["record_local_items"] == ["/0/Reference/0", "/1/Reference/0"]
    assert not result["field_and_item_proven"]
    assert not result["same_cited_work_for_all_claimants"]


def test_unreported_parent_difference_fails(helper):
    fields = [{"producer_record_taxa": [{"target": "NCBITaxon:1"}]},
              {"producer_record_taxa": [{"target": "NCBITaxon:2"}]}]
    with pytest.raises(ValueError, match="Record taxon targets differ"):
        helper.parent_comparison({"ordinal": 7, "taxid": "2"}, fields, None)
