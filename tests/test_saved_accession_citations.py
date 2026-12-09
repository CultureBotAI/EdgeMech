"""Check per-ordinal publication provenance and accepted-source restrictions, 2026-12-09."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def search(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("lookup_saved_accession_citations_20261209")


def test_identifier_roles_and_untyped_literals(search):
    def item(role, key, **flags):
        return {"role": role, "normalized_doi": key, **flags}

    data = [
        item("record_doi", "deposit"),
        item("reference_doi", "paper"),
        item("bibliography_doi", "paper"),
        item("text_candidate", "paper", also_in_typed_doi_field=True),
        {
            "role": "text_candidate",
            "unverified_token_sha256": "x",
            "also_in_typed_doi_field": False,
        },
    ]
    assert set(search.identifiers("record_doi_observations", data)) == {
        ("record_doi", "deposit"),
        ("reference_doi", "paper"),
        ("bibliography_doi", "paper"),
        ("text_candidate_also_typed", "paper"),
    }


def test_ambiguous_and_malformed_reference_are_separate(search):
    entry = {
        "literal_reference_dois": [{"normalized_doi": "10.1234/source"}],
        "pmid": "11",
        "externally_attributed_malformed_leads": [{"attributed_doi": "10.5678/lead"}],
    }
    assert (
        search.identifiers(
            "field_owner_references",
            [{"resolution": "ambiguous_reference", "reference_candidates": [entry, entry]}],
        )
        == []
    )
    assert set(
        search.identifiers(
            "field_owner_references",
            [{"resolution": "unique_reference", "reference_candidates": [entry]}],
        )
    ) == {
        ("field_literal_doi", "10.1234/source"),
        ("field_pmid", "11"),
        ("field_externally_attributed_lead", "10.5678/lead"),
    }


def test_nonunique_record_is_excluded_from_accepted_roster(search):
    keys = search.key_reader(None, None)
    for disposition in (
        "ambiguous_raw_records",
        "unmatched",
        "conflicts_with_same_endpoint_locator",
        "producer_encoding_only",
    ):
        assert keys({"resolution": disposition}) == set()


def test_roster_refuses_tampered_receipt_or_report(search, tmp_path):
    proof_path = tmp_path / "partition-2-readback.json"
    report_path = tmp_path / "partition-2.json"
    payload = search.encoded({"partition": 2, "bindings": search.BINDINGS})
    report_path.write_bytes(payload)
    record = {"partition": 2, "verification": "passed", "report_sha256": search.digest(payload)}
    receipt = search.encoded(record)
    proof_path.write_bytes(receipt)
    entry = {
        "partition": 2,
        "report_sha256": search.digest(payload),
        "receipt_sha256": search.digest(receipt),
    }
    assert search.accepted_report(tmp_path, entry)["partition"] == 2
    report_path.write_bytes(payload + b" ")
    with pytest.raises(ValueError, match="SHA-256"):
        search.accepted_report(tmp_path, entry)
