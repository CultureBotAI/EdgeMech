"""Check source-specific counting and input authority for the #321 aggregate, 2026-12-09."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("aggregate_release_accession_results_20261209")


def test_field_doi_and_pmid_must_use_unique_owner_reference(audit):
    both = {
        "literal_reference_dois": [{}],
        "pmid": "123",
        "externally_attributed_malformed_leads": [{}],
    }
    ignored = {
        "literal_reference_dois": [],
        "pmid": None,
        "externally_attributed_malformed_leads": [{}],
    }

    def link(resolution, entries):
        return {"resolution": resolution, "reference_candidates": entries}

    assert audit.flags_for_links(
        [
            link("unresolved_reference", []),
            link("ambiguous_reference", [both, both]),
            link("unique_reference", [ignored]),
        ]
    ) == (False, False)
    assert audit.flags_for_links(
        [link("unique_reference", [both]), link("unique_reference", [both])]
    ) == (True, True)


def test_joint_baseline_and_field_union_are_occurrence_counts(audit):
    # A directly matched DOI and PMID can describe the same occurrence.
    out = audit.stats_one(True, True, True, True, False, False, False)
    assert (
        out["accession_record_or_field_publication"]
        == out["field_publication"]
        == out["field_doi_and_pmid"]
        == 1
    )
    assert out["accession_lead_without_graph_or_explicit_record_bibliography"] == 1
    for graph_doi, graph_pmid, explicit in (
        (True, False, False),
        (False, True, False),
        (False, False, True),
    ):
        out = audit.stats_one(False, False, True, True, graph_doi, graph_pmid, explicit)
        assert (
            out["field_publication"]
            == out["accession_record_or_field_publication"]
            == out["field_pmid"]
            == 1
        )
        assert (
            out["accession_record_context_doi"]
            == out["accession_lead_without_graph_or_explicit_record_bibliography"]
            == 0
        )


def test_inventory_refuses_unverified_or_unbound_sibling(audit, tmp_path):
    report, receipt = audit.filenames(tmp_path, 12)
    report.write_bytes(b"{}")
    receipt.write_text(
        json.dumps(
            {
                "partition": 12,
                "verification": "passed",
                "report_sha256": audit.digest(report.read_bytes()),
            }
        )
    )
    good = audit.roster_bytes([12], tmp_path)
    assert good.split(b"\t")[0] == b"12"
    report.write_bytes(b'{"changed":true}')
    with pytest.raises(ValueError, match="saved pair"):
        audit.roster_bytes([12], tmp_path)
    receipt.write_text(
        json.dumps(
            {
                "partition": 12,
                "verification": "failed",
                "report_sha256": audit.digest(report.read_bytes()),
            }
        )
    )
    with pytest.raises(ValueError, match="saved pair"):
        audit.roster_bytes([12], tmp_path)


def test_claim_is_bound_to_one_saved_row(audit):
    no_evidence = audit.stats_one(False, False, False, False, True, False, True)
    assert no_evidence["graph_doi_or_pmid"] == 1
    assert no_evidence["accession_lead_with_graph_identifier"] == 0
    assert no_evidence["accession_record_or_field_publication"] == 0
