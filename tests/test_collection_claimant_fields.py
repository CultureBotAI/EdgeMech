"""Distinguish an accession repeated in one scalar from an accession on two records."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_collection_claimant_fields_20261212")


def field(helper, index, reference):
    parent = {"@ref": 7, "culture collection no.": "TEST 1), TEST 1"}
    raw = {"General": {"BacDive-ID": 40 + index}, "Reference": [{"@id": 7, "doi/url": reference}]}
    return helper.claim_field(
        raw,
        index,
        f"/{index}/External links/culture collection no.",
        parent,
        [
            {"index": 0, "source": "TEST 1)", "literal": False},
            {"index": 1, "source": " TEST 1", "literal": True},
        ],
    )


@pytest.fixture
def witness():
    return {
        "field": "/0/External links/culture collection no.",
        "bacdive_id": 40,
        "ref_pointer": "/0/External links/@ref",
        "ref_id": "7",
        "token": "TEST 1",
        "item": "/0/Reference/0",
        "doi_pointer": "/0/Reference/0/doi~1url",
        "literal_spans": [["10.1234/example", 0, len("10.1234/example")]],
    }


def possible(witnesses):
    return {"doi": "10.1234/example", "ordinal": 1, "witnesses": json.dumps(witnesses)}


def test_repeated_tokens_preserve_the_field_owner(helper, witness):
    row = possible([witness])
    result = helper.bindings(row, [field(helper, 0, row["doi"])])
    assert result["total_tokens"] == 2
    assert result["class"] == "unique_field"
    assert result["field_and_item_proven"]


def test_same_reference_number_on_different_records(helper, witness):
    row = possible([witness])
    fields = [field(helper, 0, row["doi"]), field(helper, 1, "https://example.org/catalogue/2")]
    result = helper.bindings(row, fields)
    assert result["class"] == "multiple_owner"
    assert result["native_ref_id_values"] == ["7"]
    assert result["record_local_items"] == ["/0/Reference/0", "/1/Reference/0"]
    assert not result["field_and_item_proven"]
    assert not result["same_cited_work_for_all_claimants"]


def test_unreported_parent_difference_fails(helper):
    fields = [
        {"producer_record_taxa": [{"target": "NCBITaxon:1"}]},
        {"producer_record_taxa": [{"target": "NCBITaxon:2"}]},
    ]
    with pytest.raises(ValueError, match="Record taxon targets differ"):
        helper.parent_comparison({"ordinal": 7, "taxid": "2"}, fields, None)


def test_witness_requires_native_pointer_and_span(helper, witness):
    fields = [field(helper, 0, "10.1234/example")]
    for witnesses in (
        [],
        [witness | {"doi_pointer": "/0/Reference/0/title"}],
        [witness | {"literal_spans": [["10.1234/example", 1, 16]]}],
    ):
        with pytest.raises(ValueError, match="source witness"):
            helper.bindings(possible(witnesses), fields)


def test_span_coordinates_preserve_native_doi_url(helper, witness):
    prefix = " https://doi.org/"
    literal = "10.1234/Example"
    fields = [field(helper, 0, prefix + literal + " ")]
    row = possible([witness | {"literal_spans": [[literal, len(prefix), len(prefix + literal)]]}])
    assert helper.bindings(row, fields)["field_and_item_proven"]


HEADER = "subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications\n"


def test_wrong_physical_family_rejected_with_matching_hash(helper, tmp_path):
    row = {"subject": "kgmicrobe.strain:TEST-1", "taxid": "2"}
    line = "kgmicrobe.strain:TEST-1\tbiolink:close_match\tNCBITaxon:2\tskos:closeMatch\tinfores:bacdive\t\n"
    path = tmp_path / "release.tsv"
    path.write_text(HEADER + line)
    with pytest.raises(ValueError, match="identity disagrees"):
        helper.checked_rows(path, {1: (row, hashlib.sha256(line.encode()).hexdigest())})


@pytest.mark.parametrize(
    "relation,source",
    [("rdfs:subClassOf", "infores:bacdive"), ("skos:closeMatch", "infores:other")],
)
def test_inconsistent_companion_edges_rejected(helper, tmp_path, relation, source):
    path = tmp_path / "producer.tsv"
    path.write_text(
        HEADER
        + f"kgmicrobe.strain:bacdive_40\tbiolink:close_match\tkgmicrobe.strain:TEST-1\t{relation}\t{source}\t\n"
    )
    with pytest.raises(ValueError, match="claimant edge relation or source"):
        helper.producer_claims(path, {"kgmicrobe.strain:TEST-1": [{"bacdive_id": 40}]})


def test_two_fields_on_one_record_are_one_parent_claimant(helper):
    raw = {"record_index": 0, "producer_record_taxa": [{"target": "NCBITaxon:2"}]}
    fields = [raw | {"field": "/0/External links/0"}, raw | {"field": "/0/External links/1"}]
    assert (
        helper.parent_comparison({"ordinal": 1, "taxid": "2"}, fields, None) == "one_record_target"
    )


def test_inconsistent_dispute_evidence_rejected(helper, tmp_path):
    path = tmp_path / "disputes.tsv"
    path.write_text("strain_id\tresolution\nTEST\tcollapsed\nTEST\tcollapsed\n")
    with pytest.raises(ValueError, match="Duplicate producer dispute"):
        helper.selected_disputes(path, {"TEST"})
    fields = [
        {"bacdive_id": n, "producer_record_taxa": [{"target": f"NCBITaxon:{n}"}]} for n in (1, 2)
    ]
    dispute = {
        "parents": "NCBITaxon:1|NCBITaxon:2",
        "bacdive_ids": "1|2",
        "resolution": "collapsed",
        "asserted_parent": "NCBITaxon:2",
        "parent_count": "3",
    }
    with pytest.raises(ValueError, match="conflict evidence disagree"):
        helper.parent_comparison({"ordinal": 1, "taxid": "2"}, fields, dispute)
