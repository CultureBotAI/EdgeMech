"""Compare accession route ownership at the physical row, raw record and field."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_deposit_prior_accessions_20261210")


def example():
    identity = {"ordinal": 1, "occurrence_id": "urn:one", "row_sha256": "a" * 64}
    field = "/1/External links/culture collection no."
    target = {
        "bacdive_id": 3,
        "target": "kgmicrobe.strain:DSM-12",
        "record_indices": [1],
        "collection_matches": [[1, field, "DSM 12"]],
        "own_reference_dois": ["10.1000/test"],
    }
    route = {
        "endpoint_roles": ["object"],
        "collection_token": "DSM 12",
        "route_ref": "A",
        "bibliographic_flags": {
            "field_linked_publication": True,
            "record_context_bibliography": True,
        },
    }
    old = identity | {
        "accession_routes": [route],
        "explicit_locators": [{"release_field": "subject", "bacdive_id": 3}],
    }
    nodes = {
        "A": {
            "node_kind": "accession_route",
            "value": {
                "resolution": "unique_exact_accession",
                "candidate_record_refs": ["B"],
                "selected_record_pointer": "/1",
            },
        },
        "B": {
            "node_kind": "candidate_record",
            "value": {
                "record_index": 1,
                "record_pointer": "/1",
                "bacdive_id": 3,
                "matched_collection_fields": [{"collection_field_pointer": field}],
            },
        },
    }
    return identity | target, old, nodes


def test_complete_source_and_prior_flags(reader):
    row, old, nodes = example()
    result = reader.compare_row(row, old, nodes, True)
    assert result["prior"] == "same_subject_token_and_field"
    assert result["shared_field_current_dois"] == ["10.1000/test"]
    old["accession_routes"][0]["bibliographic_flags"]["field_linked_publication"] = False
    result = reader.compare_row(row, old, nodes, True)
    assert result["prior_record_bibliography"] is True
    assert not result["shared_field_current_dois"]


def test_other_subject_or_pointer_does_not_join(reader):
    row, old, nodes = example()
    other = reader.compare_row(row | {"bacdive_id": 5}, old, nodes, True)
    assert (
        other["prior"] == "unique_different_subject_record"
        and not other["shared_field_current_dois"]
    )
    row["collection_matches"][0][1] += "/other"
    result = reader.compare_row(row, old, nodes, True)
    assert result["prior"] == "same_subject_different_field_set"
    assert result["prior_field_publication"] is None and not result["shared_field_current_dois"]


def test_unmeasured_unsupported_ambiguous_and_changed_physical_identity(reader):
    row, old, nodes = example()
    missing = reader.compare_row(row, None, {}, True)
    external = reader.compare_row(row, None, {}, False)
    assert (missing["prior"], external["prior"]) == (
        "no_supported_route_row",
        "partition_outside_accession_roster",
    )
    assert missing["prior_record_bibliography"] is external["prior_field_publication"] is None
    nodes["A"]["value"]["resolution"] = "ambiguous_accession"
    assert reader.compare_row(row, old, nodes, True)["prior"] == "ambiguous_accession"
    with pytest.raises(ValueError, match="physical"):
        reader.compare_row(row, old | {"row_sha256": "b" * 64}, nodes, True)
