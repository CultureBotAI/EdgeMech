"""Keep the accession collection field separate from the taxon name and numerical identifier."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def comparison(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_deposit_taxonomy_prior_accessions_20261210")


def inputs():
    identity = dict(ordinal=1, occurrence_id="urn:test", row_sha256="a" * 64)
    path = "/21/External links/culture collection no."
    owner = dict(index=21, bacdive_id=9, matches=[[path, "DSM 5"]])
    row = identity | dict(
        subject="kgmicrobe.strain:DSM-5",
        owners=[owner],
        strict_name_doi=["10.1000/name"],
        strict_numeric_doi=[],
        strict_name_pmid=[],
    )
    binding = dict(
        endpoint_roles=["subject"],
        collection_token="DSM 5",
        route_ref="r",
        bibliographic_flags=dict(record_context_bibliography=True, field_linked_publication=True),
    )
    old = identity | dict(accession_routes=[binding])
    nodes = {
        "r": {
            "node_kind": "accession_route",
            "value": {
                "resolution": "unique_exact_accession",
                "selected_record_pointer": "/21",
                "candidate_record_refs": ["c"],
            },
        },
        "c": {
            "node_kind": "candidate_record",
            "value": {
                "record_pointer": "/21",
                "record_index": 21,
                "bacdive_id": 9,
                "matched_collection_fields": [{"collection_field_pointer": path}],
            },
        },
    }
    return row, old, nodes


def test_collection_publication_is_independent_of_taxon_name_or_numeric_evidence(comparison):
    row, old, nodes = inputs()
    result = comparison.accession_context(row, old, nodes, True)
    assert result["accession_status"] == "same_owner_deposit_and_field"
    assert result["prior_collection_publication"] is True
    counts = comparison.summarize([result])
    assert counts["prior_collection_publication_and_current_name_doi"] == 1
    assert counts["prior_collection_publication_and_current_numeric_taxon_doi"] == 0


def test_ambiguous_records_wrong_endpoint_and_other_pointer_preserve_unknown(comparison):
    row, old, nodes = inputs()
    row["owners"] *= 2
    assert (
        comparison.accession_context(row, old, nodes, True)["prior_collection_publication"] is None
    )
    row["owners"].pop()
    row["owners"][0]["matches"][0][0] += "/other"
    assert (
        comparison.accession_context(row, old, nodes, True)["accession_status"]
        == "same_owner_different_collection_fields"
    )
    old["accession_routes"][0]["endpoint_roles"] = ["object"]
    assert (
        comparison.accession_context(row, old, nodes, True)["accession_status"]
        == "no_matching_subject_route"
    )


def test_missing_coverage_and_conflicting_physical_identity(comparison):
    row, old, nodes = inputs()
    absent = comparison.accession_context(row, None, {}, True)
    excluded = comparison.accession_context(row, None, {}, False)
    assert (absent["accession_status"], excluded["accession_status"]) == (
        "no_supported_row",
        "outside_prior_partitions",
    )
    assert absent["prior_record_bibliography"] is excluded["prior_collection_publication"] is None
    with pytest.raises(ValueError, match="Physical"):
        comparison.accession_context(row, old | {"occurrence_id": "another"}, nodes, True)
