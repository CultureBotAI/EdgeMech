"""Verify literal item ownership and preservation of DOI-free morphology observations."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("reconcile_authored_morphology_fields_20261210")


@pytest.fixture
def example():
    owner = "/1/Morphology/cell morphology/1"
    reference = "/1/Reference/0"
    doi = {
        "role": "reference_doi",
        "normalized_doi": "10.1000/example",
        "pointer": reference + "/doi~1url",
        "start_char": 0,
        "end_char": 15,
    }
    item = {
        "pointer": reference,
        "doi_mentions": [doi],
        "pubmed": 42,
        "catalogue": None,
        "doi_or_url": "10.1000/example",
    }
    field = {
        "field_pointer": owner + "/gram stain",
        "raw_value": "negative",
        "reference_field": owner + "/@ref",
        "bindings": [{"resolution": "unique", "raw_id": 3, "items": [item]}],
    }
    mention = {
        "role": "reference_doi",
        "normalized_doi": "10.1000/example",
        "pointer": doi["pointer"],
        "reference_pointer": reference,
        "character_span": [0, 15],
    }
    return field, mention


def test_only_exact_observation_owner_is_direct(helper, example):
    field, mention = example
    owners = helper.normalized_fields("signed_gram", [field])
    other = dict(mention, pointer="/1/External links/literature/0/DOI", role="bibliography_doi")
    (found,) = helper.ownership(owners, [other, mention])
    assert found["source_mention"] == mention
    assert found["reference_locator"] == field["reference_field"]
    assert owners[0]["references"][0]["candidate_items"][0]["reported_pmid"] == 42
    for wrong in (
        other,
        dict(mention, character_span=[1, 16]),
        dict(mention, reference_pointer="/1/Reference/1"),
    ):
        with pytest.raises(ValueError, match="single direct-source"):
            helper.ownership(owners, [wrong])


def test_unresolved_and_doi_free_reference_are_retained(helper, example):
    field, mention = example
    binding = field["bindings"][0]
    binding["resolution"] = "ambiguous"
    owners = helper.normalized_fields("signed_gram", [field])
    assert owners[0]["references"][0]["candidate_items"]
    assert helper.ownership(owners, [mention]) == []
    binding.update(
        resolution="unique",
        items=[
            dict(
                binding["items"][0],
                doi_mentions=[],
                catalogue="Collection",
                doi_or_url="https://example.org/catalogue",
            )
        ],
    )
    owners = helper.normalized_fields("signed_gram", [field])
    assert owners[0]["references"][0]["candidate_items"][0]["catalogue"] == "Collection"
    assert helper.ownership(owners, [mention]) == []
