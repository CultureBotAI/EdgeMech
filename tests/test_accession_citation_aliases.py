"""Check #544 accession-only aliases, field ownership and occurrence multiplicity."""

import importlib
import os
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("lookup_accession_citation_aliases_20261210")


@pytest.fixture
def sample():
    pointer = "/0/Reference/1/doi~1url"
    mention = {
        "role": "reference_doi",
        "pointer": pointer,
        "reference_pointer": "/0/Reference/1",
        "reference_id": "7",
        "normalized_doi": "10.1000/printed",
    }
    source = {
        "/0": {
            "raw_mention": mention,
            "raw_bacdive_id": 23,
            "same_record_indexed_key_mentions": [],
            "external_acquisition": {"doi": "10.1000/indexed", "pmid": "42"},
        }
    }
    field = {
        "collection_field_pointer": "/0/External links/culture collection no.",
        "field_owner_references": [],
    }
    record = {
        "record_pointer": "/0",
        "bacdive_id": 23,
        "record_doi_observations": [deepcopy(mention)],
        "matched_collection_fields": [field],
    }
    route = {
        "resolution": "unique_exact_accession",
        "selected_record_pointer": "/0",
        "candidate_records": [record],
    }
    native = {
        "explicit_release_lookup": {"strains": []},
        "accession_routes": [
            {"collection_token": "DSM 123", "endpoint_roles": ["subject"], "route": route}
        ],
    }
    return native, source


def test_record_alias_is_separate_from_field_and_explicit_sources(helper, sample):
    native, source = sample
    (item,) = helper.matched_sources(native, source)
    assert not item["same_reference_already_reached_by_explicit_locator"]
    (field,) = item["collection_routes"]
    assert field["field_references_with_this_raw_doi"] == []
    assert item["raw_reference_pointer"] == source["/0"]["raw_mention"]["pointer"]

    mention = source["/0"]["raw_mention"]
    native["explicit_release_lookup"]["strains"] = [
        {"resolution": "unique_raw_record", "records": [{"doi_occurrences": [mention]}]}
    ]
    link = {
        "resolution": "unique_reference",
        "reference_id": "7",
        "reference_id_pointer": "/0/External links/@ref",
        "reference_candidates": [
            {"reference_pointer": mention["reference_pointer"], "literal_reference_dois": [mention]}
        ],
    }
    native["accession_routes"][0]["route"]["candidate_records"][0]["matched_collection_fields"][0][
        "field_owner_references"
    ].append(link)
    native["accession_routes"].append(deepcopy(native["accession_routes"][0]))
    native["accession_routes"][1].update(collection_token="JCM 123", endpoint_roles=["object"])
    (item,) = helper.matched_sources(native, source)
    assert item["same_reference_already_reached_by_explicit_locator"]
    assert len(item["collection_routes"]) == 2
    assert all(
        route["field_references_with_this_raw_doi"] == [link["reference_id_pointer"]]
        for route in item["collection_routes"]
    )
    link["resolution"] = "ambiguous_reference"
    assert not helper.matched_sources(native, source)[0]["collection_routes"][0][
        "field_references_with_this_raw_doi"
    ]


def test_ignore_ambiguous_accession_and_reject_another_references_literal(helper, sample):
    native, source = sample
    route = native["accession_routes"][0]["route"]
    route["resolution"] = "ambiguous_accession"
    assert not helper.matched_sources(native, source)
    route["resolution"] = "unique_exact_accession"
    route["candidate_records"][0]["record_doi_observations"][0]["pointer"] = (
        "/0/Reference/2/doi~1url"
    )
    with pytest.raises(ValueError, match="raw owner"):
        helper.matched_sources(native, source)


def test_unrelated_explicit_owner_does_not_hide_increment(helper, sample):
    native, source = sample
    unrelated = dict(source["/0"]["raw_mention"], pointer="/1/Reference/1/doi~1url")
    native["explicit_release_lookup"]["strains"] = [
        {"resolution": "unique_raw_record", "records": [{"doi_occurrences": [unrelated]}]}
    ]
    rows = [
        {
            "ordinal": 1,
            "occurrence_id": "one",
            "matches": helper.matched_sources(native, source),
            "explicit_release_locators": [{"bacdive_id": 9}],
        }
    ]
    counts = helper.summarize(rows)
    assert (
        counts["with_any_explicit_locator"]
        == counts["occurrences_with_an_additional_accession_reference"]
        == 1
    )
    assert counts["occurrences_with_same_reference_by_explicit_locator"] == 0
    with pytest.raises(ValueError, match="Duplicate"):
        helper.summarize(rows + rows)


def test_private_exclusive_publication(helper, tmp_path):
    out = tmp_path / "receipt.json"
    helper.publish(out, b"first")
    assert out.read_bytes() == b"first" and out.stat().st_mode & 0o777 == 0o600
    os.chmod(out, 0o644)
    with pytest.raises(FileExistsError):
        helper.publish(out, b"first")
    assert out.stat().st_mode & 0o777 == 0o644


def test_key_metadata_deduplicates_roles_and_keeps_external_pmids_separate(helper):
    summarize = importlib.import_module("summarize_accession_doi_metadata_20261210").classify
    roles = {"reference_doi": ["first", "dataset"], "bibliography_doi": ["first", "printed"]}
    items = {
        "first": {
            "same_item_pmids": {"4": {}, "5": {}},
            "resource_type_from_scheme": "unclassified",
            "metadata_triage": "same_item_pmid",
        },
        "dataset": {
            "same_item_pmids": {},
            "resource_type_from_scheme": "StrainInfo dataset",
            "metadata_triage": "title_field_only_without_pmid_or_journal",
        },
        "printed": {
            "same_item_pmids": {},
            "resource_type_from_scheme": "unclassified",
            "metadata_triage": "journal_field_without_pmid",
        },
    }
    registry = {"printed": {"state": "missing_at_both_registries"}}
    aliases = {"printed": ("indexed", "9")}
    result = summarize(roles, items, registry, aliases)
    assert result["counts"]["accession_typed_doi_keys_examined"] == 3
    assert result["counts"]["global_distinct_same_item_pmids"] == 2
    one = summarize(roles, items, registry, aliases, "printed")["rows"][0]
    assert one == result["rows"][-1]
    assert one["global_same_item_pmids"] == []
    assert not one["externally_identified"]["indexed_doi_in_accession_typed_keys"]
    with pytest.raises(ValueError, match="outside"):
        summarize(roles, items, registry, aliases, "indexed")
    with pytest.raises(ValueError, match="registry scope"):
        summarize(roles, items, {}, aliases)


def test_changed_roster_fails_before_private_output(helper, monkeypatch, tmp_path):
    import sys

    triage = importlib.import_module("summarize_accession_doi_metadata_20261210")
    wrong = tmp_path / "substituted.json"
    wrong.write_text("{}")
    out = tmp_path / "out.json.gz"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "triage",
            "--accession-keys",
            str(wrong),
            "--same-item",
            str(wrong),
            "--registry",
            str(wrong),
            "--aliases",
            str(wrong),
            "--out",
            str(out),
            "--all",
        ],
    )
    with pytest.raises(ValueError, match="SHA-256"):
        triage.main()
    assert not out.exists()
