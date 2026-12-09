"""Verify the separate identity and bibliography criteria for designation-only sources."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("adjudicate_residual_designation_citation_owners_20261209")


def decide(
    audit,
    designation="1131",
    deposit="DSM 2",
    extra_raw=False,
    taxon="Genus prior",
    source_types=None,
    target_types="OTHER 3",
    aliases=None,
):
    gt = {
        "source": "archive",
        "data_ordinal": 8,
        "accession": "RS_GCF_000000321.1",
        "ncbi_genbank_assembly_accession": "GCA_000000123.2",
        "ncbi_strain_identifiers": designation,
    }
    row = {
        "ordinal": 5,
        "occurrence_id": "o",
        "row_sha256": "h",
        "native_row": 83,
        "strain_status": "designation_only_in_all_three",
        "native_lpsn": "7",
        "released_lpsn": "8",
        "reported_bacdive_id": "2",
        "release_metadata_hits": [gt],
        "native_metadata_hits": [gt],
        "assembly_status": "paired_versions_on_same_metadata_row",
        "release_assembly": "GCF_000000321.1",
        "token_comparisons": [
            {"raw_index": 1, "bacdive_id": 2, "three_source_designations": [designation]}
        ],
    }
    ds = {deposit} if deposit else set()
    native = {
        "record_lnk": "8",
        "genus_name": "Genus",
        "sp_epithet": "prior",
        "subsp_epithet": "",
        "nomenclatural_type": source_types
        if source_types is not None
        else "; ".join([designation, *ds]),
    }
    released = {**native, "genus_name": "Current", "nomenclatural_type": target_types}
    source = {
        "occurrence_id": "o",
        "row_sha256": "h",
        "held_in_join_policy": False,
        "native_lpsn": "7",
        "released_lpsn": "8",
        "gss_route": "direct_synonym_to_correct_name",
        "gss_rows": {"7": native, "8": released},
        "raw_record_candidates": [
            {
                "raw_index": 1,
                "shared_designation_tokens": [designation],
                "shared_deposit_tokens": sorted(ds),
                "deposit_field_matches": {},
                "designation_field_matches": {},
            }
        ],
    }
    mention = {
        "role": "reference_doi",
        "literal": "Test",
        "normalized_doi": "test",
        "resource_type": "unclassified",
        "pointer": "/1/ref/doi",
        "span": [0, 4],
        "reference_id": 1,
        "reference_pointer": "/1/ref",
    }
    raw = {"raw_index": 1, "bacdive_id": 2, "typed_mentions": [mention]}
    owners = [(1, ds), (2, ds if extra_raw else {"DIFFERENT 1"})]
    return audit.traced_occurrence(
        row,
        source,
        raw,
        {"organism": "other", "terminal_species": [taxon]},
        {designation: 15},
        {designation: owners},
        aliases,
    )


def test_numeric_label_with_external_name_and_unique_deposit(audit):
    result = decide(audit)
    assert result["decision"] == "accept_record_bibliography_owner"
    assert result["matching_raw_designation_records"] == 2
    assert not result["released_type_has_designation"]
    assert result["source_mentions"][0]["role"] == "reference_doi"


@pytest.mark.parametrize(
    "link,alias_type,supported",
    [
        ("8", "1131; DSM 2", True),
        ("77", "1131; DSM 2", False),
        ("8", "1131; DSM 22", False),
    ],
)
def test_third_gss_name_requires_same_target_and_isolate(audit, link, alias_type, supported):
    source = {"record_no": "9", "record_lnk": link, "nomenclatural_type": alias_type}
    result = decide(
        audit, taxon="Third prior", target_types="1131; DSM 2", aliases={"Third prior": [source]}
    )
    assert (result["decision"] == "accept_record_bibliography_owner") == supported


@pytest.mark.parametrize(
    "args,reason",
    [
        ({"extra_raw": True}, "competing_bacdive_record_with_same_designation_and_deposit"),
        ({"deposit": ""}, "no_independent_collection_deposit_in_native_and_raw_record"),
        ({"taxon": "Another species"}, "assembly_taxon_name_requires_additional_authority"),
        (
            {"source_types": "1131; DSM 22"},
            "native_gss_type_does_not_bind_both_designation_and_shared_deposit",
        ),
        ({"designation": "type strain"}, "generic_designation"),
    ],
)
def test_unsupported_routes_require_specific_evidence(audit, args, reason):
    result = decide(audit, **args)
    assert result["decision"] == "hold" and reason in result["hold_reasons"]
