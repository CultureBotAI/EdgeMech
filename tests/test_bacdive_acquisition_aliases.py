"""Check item-specific acquisition aliases and retention of native citation roles."""

import copy
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def alias(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("lookup_bacdive_acquisition_aliases_20261210")


def case():
    pointer = "/2/Reference/0/doi~1url"
    witness = {
        "record_index": 2,
        "bacdive_id": 4,
        "role": "reference_doi",
        "pointer": pointer,
        "reference_pointer": "/2/Reference/0",
        "reference_id": "15",
        "raw_reference_id_json": "15",
        "raw_token": "10.1000/old",
        "normalized_doi": "10.1000/old",
        "start_char": 0,
        "end_char": 11,
    }
    decision = {
        "indexed_final_doi": "10.1000/indexed",
        "indexed_pmid": "21",
        "pubmed_url": "u",
        "registry_metadata_sha256": "s",
        "interpretation": "verified catalogue entry",
    }
    redirect = {
        "status": 301,
        "location": "https://doi.org/10.1000/wrong",
        "matches_cited_publication": False,
    }
    mention = {
        "role": witness["role"],
        "pointer": pointer,
        "reference_pointer": witness["reference_pointer"],
        "reference_id": "15",
        "raw_doi": witness["raw_token"],
        "normalized_doi": witness["raw_token"],
        "character_span": [0, 11],
    }
    other = {
        **mention,
        "pointer": "/2/External links/literature/DOI",
        "role": "bibliography_doi",
        "reference_id": None,
        "reference_pointer": None,
        "raw_doi": decision["indexed_final_doi"],
        "normalized_doi": decision["indexed_final_doi"],
        "character_span": [0, 15],
    }
    record = {"record_pointer": "/2", "doi_occurrences": [mention, other]}
    strain = {"bacdive_id": 4, "resolution": "unique_raw_record", "records": [record]}
    return {"scope_disposition": "eligible", "strains": [strain]}, {
        pointer: (witness, decision, redirect)
    }


def test_redirect_and_distinct_same_record_role_survive(alias):
    native, items = case()
    unmodified = copy.deepcopy(native)
    (row,) = alias.acquisition_matches(native, items)
    assert row["raw_mention"]["normalized_doi"] == "10.1000/old"
    assert row["resolver_observation"]["location"].endswith("/wrong")
    assert row["external_acquisition"]["doi"] == "10.1000/indexed"
    assert row["external_acquisition"]["pmid"] == "21"
    assert [m["role"] for m in row["same_record_indexed_key_mentions"]] == ["bibliography_doi"]
    assert native == unmodified


@pytest.mark.parametrize(
    "field,value",
    [
        ("role", "bibliography_doi"),
        ("character_span", [1, 12]),
        ("reference_pointer", "/2/Reference/1"),
        ("reference_id", "9"),
        ("raw_doi", "10.1000/other"),
        ("normalized_doi", "10.1000/other"),
    ],
)
def test_matched_pointer_requires_every_source_coordinate(alias, field, value):
    native, items = case()
    native["strains"][0]["records"][0]["doi_occurrences"][0][field] = value
    with pytest.raises(ValueError, match="differs"):
        alias.acquisition_matches(native, items)


def test_unrelated_pointer_never_yields_alias(alias):
    native, items = case()
    native["strains"][0]["records"][0]["doi_occurrences"][0]["pointer"] = "/2/Reference/99/doi~1url"
    assert not alias.acquisition_matches(native, items)


@pytest.mark.parametrize("field,value", [("bacdive_id", 8), ("record_pointer", "/8")])
def test_strain_and_record_binding(alias, field, value):
    native, items = case()
    strain = native["strains"][0]
    (strain if field == "bacdive_id" else strain["records"][0])[field] = value
    with pytest.raises(ValueError, match="differs"):
        alias.acquisition_matches(native, items)


def test_ineligible_or_ambiguous_never_gets_external_identifier(alias):
    native, items = case()
    native["scope_disposition"] = "excluded"
    assert not alias.acquisition_matches(native, items)
    native["scope_disposition"] = "eligible"
    native["strains"][0]["resolution"] = "multiple_raw_records"
    assert not alias.acquisition_matches(native, items)
