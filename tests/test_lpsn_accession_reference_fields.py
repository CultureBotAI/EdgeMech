"""Check record-local accession citations and bibliography boundaries on synthetic metadata."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from trace_lpsn_accession_reference_fields_20261211 import source_record  # noqa: E402


def test_record_publication_does_not_become_an_accession_reference():
    raw = {"id": 7, "molecules": [{"database": " INSDC-example ", "identifier": " DEF ", "kind": "catalogue label"}],
           "publication_doi": "example/work", "publication_pmid": 12, "ijsem_list_doi": "example/list"}
    context, owners = source_record(raw, "7")
    assert context == {"publication_doi": "example/work", "publication_pmid": 12, "ijsem_list_doi": "example/list"}
    assert owners["DEF"] == [{"pointer": "/molecules/0/identifier", "extra_fields": [],
                              "item_citation_extent": "no_citation_field"}]


def test_duplicate_raw_owner_and_unassessed_citation_field_are_visible():
    raw = {"id": 7, "molecules": [{"database": "other", "identifier": "X"},
                                  {"database": "insdc", "identifier": "X"},
                                  {"database": "insdc", "identifier": "X", "citation": "local ref"},
                                  {"database": "insdc", "identifier": " "}]}
    _, owners = source_record(raw, "7")
    assert list(owners) == ["X"]
    assert [r["pointer"] for r in owners["X"]] == ["/molecules/1/identifier", "/molecules/2/identifier"]
    assert owners["X"][1]["extra_fields"] == ["citation"]
    assert owners["X"][1]["item_citation_extent"] == "additional_fields_unassessed"
    with pytest.raises(ValueError, match="taxon ID"):
        source_record(raw, "8")


def test_full_phase_requires_immutable_private_control(tmp_path, monkeypatch):
    import trace_lpsn_accession_reference_fields_20261211 as audit

    control = tmp_path / "control"
    control.write_bytes(b"synthetic-control")
    control.chmod(0o600)
    monkeypatch.setattr(audit, "PILOT", audit.digest(control.read_bytes()))
    audit.check_pilot(control)
    control.write_bytes(b"other")
    with pytest.raises(ValueError, match="differs"):
        audit.check_pilot(control)
    control.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        audit.check_pilot(control)
