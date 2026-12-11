"""Check native citation positions, historical scope, and the private pilot before cohort expansion."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import ncbi_taxdump_citation_rows_20261211 as ncbi  # noqa: E402
import trace_bacdive_direct_taxid_citations_20261211 as trace  # noqa: E402


def test_citation_membership_preserves_namespace_row_and_multiplicity():
    line = b"30\t|\tKey\t|\t0\t|\t89\t|\t \t|\tTitle. doi:10.1234/m\t|\t91 13 91 \t|\n"
    targets = {"91": {"citations": []}, "90": {"citations": []}}
    cites = {}
    ncbi.attach_citation(7, line, targets, set(targets), cites)
    assert targets["91"]["citations"] == [{"cit_id": "30", "taxid_list_index": 0},
                                           {"cit_id": "30", "taxid_list_index": 2}]
    assert not targets["90"]["citations"]
    assert (cites["30"]["pubmed_id"], cites["30"]["medline_id"]) == ("0", "89")
    assert cites["30"]["doi_literals"] == [{"column": "text", "literal": "10.1234/m", "key": "10.1234/m",
                                            "span": [11, 20]}]
    assert cites["30"]["sha256"] == hashlib.sha256(line).hexdigest()


def test_selector_prefers_array_strain_but_keeps_singleton_rank():
    base = "/19/General/NCBI tax id"
    one = {"owner": base, "id": 3, "level": "subspecies"}
    assert trace.selected_owner({"numeric": [one]}) == one
    arr = [{"owner": base + "/0", "id": 3, "level": "species"},
           {"owner": base + "/1", "id": 4, "level": "strain"}]
    assert trace.selected_owner({"numeric": arr})["id"] == 4
    assert trace.selected_owner({"numeric": [dict(one, owner=base + "/0")]}) is None


def test_selector_keeps_unmatched_release_numeric_and_separate_native_numbers():
    raw = {"record_index": 9, "numeric": [{"owner": "/9/General/NCBI tax id", "id": 14,
                                            "level": "subspecies", "id_pointer": "/numeric"}]}
    r = {"ordinal": 33, "occurrence_id": "one", "release_row_sha256": "sha", "target": "17", "bacdive_id": 88,
         "release_nodes": [{"name": "G a"}], "name_owner_identifiers": {"pmid": ["12"], "doi": [], "registry_doi": []},
         "numeric_owner_identifiers": {"pmid": [], "doi": [], "registry_doi": []}, "matching_numeric_indices": [],
         "producer": [], "exact_species_indices": [0], "disposition": "numeric_no_match"}
    tax = {"citations": [{"cit_id": "99"}], "names": [], "nodes": [], "deleted": [], "merged": [{"redirect_target": "23"}]}
    got = trace.bind(r, raw, tax, {"99": {"medline_id": "12", "pubmed_id": "0"}}, {})
    assert (got["native_taxid_status"], got["selected_numeric_status"]) == ("merged", "different_target")
    assert got["matching_native_pubmed_citation_ids"] == []
    assert got["native_medline_token_equal_to_name_owner_pmid"] == ["99"]
    with pytest.raises(ValueError, match="different physical identity"):
        trace.bind(r, raw, tax, {"99": {"medline_id": "12", "pubmed_id": "0"}},
                   {33: {"occurrence_id": "two", "release_row_sha256": "sha"}})


def test_incorrect_private_pilot_never_expands(tmp_path, monkeypatch):
    pilot = tmp_path / "private.json.gz"
    pilot.write_bytes(b"tampered")
    pilot.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["cmd", "--kg", ".", "--root", ".", "--archive", ".", "--out", "unused",
                                      "--verified-pilot", str(pilot)])
    monkeypatch.setattr(trace, "run", lambda *_: pytest.fail("entered the expensive join"))
    with pytest.raises(ValueError, match="digest"):
        trace.main()
