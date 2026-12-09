"""Conservative identity, direct-reference and computed citation boundaries."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_ijsem_shape_original_doi_pilot_20261209 as pilot
from match_ijsem_shape_source_rows_20261209 import Compilation
from trace_ijsem_shape_original_dois_20261209 import cross_reference, summarize


def source(codes="DSM=123|JCM=456", name="alpha", designation="R-1", shape="rod", doi="10.5555/A"):
    return {"Genus name": "Example", "species name": name, "strain name": designation,
            "culture collection codes": codes, "cell shape": shape, "article doi": doi}


def match(rows, species="Example alpha", designation="R-1", deposited="DSM 123, JCM 456", shape="rod-shaped"):
    return Compilation(enumerate(rows, 1)).match(species, designation, [deposited], [shape])


def test_identity_routes_and_conflicts():
    assert match([source(codes="DSM=123")])[2] == "10.5555/a"
    assert match([source()], species="Renamed beta")[2] == "10.5555/a"
    assert match([source(codes="DSM=123")], species="Renamed beta")[0] == "insufficient_independent_strain_identity"
    assert match([source(codes="DSM=123|DSM=234")], species="Renamed beta",
                 deposited="DSM 123, DSM 234")[2] is None
    assert match([source(), source(codes="DSM=123", name="other")])[0] == "competing_source_rows"
    assert match([source(designation="different")])[0] == "conflicting_strain_designation"
    assert match([source(codes="XY=123")], deposited="XY 123")[2] is None


def test_conflicting_common_collection_withholds_both_identity_routes():
    state, (candidate,), doi = match([source()], deposited="DSM 123, JCM 999")
    assert state == "conflicting_collection_accessions" and doi is None
    assert candidate["conflicting_collection_accessions"] == [
        {"collection": "JCM", "raw_codes": ["999"], "dataset_codes": ["456"]},
    ]
    assert match([source(codes="DSM=123|JCM=456|KCTC=789")], species="Older name",
                 deposited="DSM 123, JCM 456, KCTC 999")[0] == "conflicting_collection_accessions"
    assert match([source()], deposited="DSM 123, JCM 456, KCTC 999")[2] == "10.5555/a"
    assert match([source()], deposited="DSM 123, JCM 456, JCM 999")[2] == "10.5555/a"


def test_shape_original_doi_and_typed_link_remain_independent():
    assert match([source(shape="short rod")])[2] is None
    assert match([source(doi="10.5555/A and 10.6666/B")])[2] is None
    assert match([source(doi="doi:10.5555/A")])[2] == "10.5555/a"
    assert match([source(doi="10.1128/mSphere.00237-17")])[2] is None
    raw = {"Reference": [{"@id": 2, "ID_cross_reference": [5, 99]}, {"@id": 5}]}
    target = "/1/Reference/1"
    leads = [{"reference_pointer": target, "normalized_doi": "10.5555/a"}]
    edges = cross_reference(raw, 1, "/1/Reference/0", {"5": [(target, 5)]}, leads)
    assert [(e["state"], e["literal"]) for e in edges] == [("unique_target", 5), ("unresolved_target", 99)]
    row = {"computed_original_article_doi": "10.5555/a", "disposition": "matched",
           "raw_cross_references_by_compiler_owner": {"a": edges}, "separate_same_record_bibliography_for_computed_doi": []}
    report = summarize([row])
    assert report["resolved_raw_cross_reference_to_computed_original_occurrences"] == 1
    assert report["same_record_corroborated_occurrences"] == 0
    assert report["raw_cross_reference_states_by_occurrence_nonexclusive"] == {"unique_target": 1, "unresolved_target": 1}
    assert report["scientific_review_credit"] == report["calibration_credit"] == report["production_credit"] == 0


@pytest.mark.parametrize("change", ["drop", "relocate", "literal", "disposition", *pilot.INPUTS])
def test_pilot_rejects_rebound_raw_pointers_and_snapshot_ids_with_matching_content_digest(tmp_path, monkeypatch, change):
    fields = source(codes="DSM=123|JCM=456")
    record = {"data_row": 9, "file_sha256": "dataset", "file_id": 2, "dataset_doi": "doi", "fields": fields}
    token = {"normalized_doi": "10.5555/compiler", "raw_token": "10.5555/Compiler"}
    old = {"ordinal": 44, "occurrence_id": "id", "row_sha256": "row", "bacdive_id": 4, "object": "term",
           "producer_rows": [1], "compilation_source_row": record, "shared_collection_accessions": ["DSM 123", "JCM 456"],
           "bacdive_species": "Renamed alpha", "bacdive_designation": "R-1", "bacdive_deposits": ["DSM 123", "JCM 456"],
           "field_pointer": "/1/shape", "field_ref_pointer": "/1/ref", "reference_id": 7, "field_value": "rod",
           "literal_compilation_doi": token, "cross_reference_pointer": "/1/Reference/2/ID_cross_reference",
           "cross_reference_id": 12, "matching_target_entries_within_raw_record": [],
           "original_description_doi_from_dataset": "10.5555/a",
           "separate_raw_strain_bibliography": {"doi": "10.5555/a", "pointer": "/1/literature/1"},
           "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0}
    prior = tmp_path / "prior.json"
    prior.write_text(json.dumps(old))
    monkeypatch.setattr(pilot, "PILOT_SHA", hashlib.sha256(prior.read_bytes()).hexdigest())
    row = {k: old[k] for k in ("occurrence_id", "row_sha256", "bacdive_id", "object", "producer_rows",
                               "scientific_review_credit", "calibration_credit", "production_credit")}
    row.update(row_number=44, raw_record_indices=[1], disposition="strain_shape_and_original_article_doi_matched",
               compilation_row_candidates=[{"data_row": 9, "fields": fields, "matching_deposits": old["shared_collection_accessions"],
                                           "same_designation": True, "same_taxon_name": False, "conflicting_collection_accessions": []}],
               raw_identity=[{"owner_pointer": "/1/Name and taxonomic classification", "species": old["bacdive_species"], "strain_designation": "R-1"}],
               raw_collection_fields=[{"pointer": "/1/External links/culture collection no.", "literal": "DSM 123, JCM 456"}],
               retained_shape_by_pointer={"/1/shape": "rod"}, computed_original_article_doi="10.5555/a",
               literal_compiler_source_paths=[dict(token, field_pointer="/1/shape", ref_pointer="/1/ref", owner_pointer="/1",
                                                   reference_pointer="/1/Reference/2", field_raw_reference_id=7, entry_raw_reference_id=7)],
               raw_cross_references_by_compiler_owner={"/1/Reference/2": [{"literal": 12, "pointer": old["cross_reference_pointer"],
                                                                         "state": "unresolved_target", "targets": []}]},
               separate_same_record_bibliography_for_computed_doi=[{"pointer": "/1/literature/1", "role": "bibliography_doi",
                                                                   "raw_token": "10.5555/a", "normalized_doi": "10.5555/a"}])
    summary = dict(pilot.INPUTS, dataset_sha256="dataset", dataset_file_id=2, dataset_doi="doi", ordinal=44,
                   scientific_review_credit=0, calibration_credit=0, production_credit=0)

    def save():
        data = (json.dumps(row) + "\n").encode()
        (tmp_path / "occurrences.jsonl").write_bytes(data)
        summary["output_occurrences_sha256"] = hashlib.sha256(data).hexdigest()
        (tmp_path / "summary.json").write_text(json.dumps(summary))

    save()
    assert pilot.check(tmp_path, prior)["verified"]
    if change == "drop":
        row["raw_collection_fields"] = []
    elif change == "relocate":
        row["raw_collection_fields"][0]["pointer"] = "/10000/External links/culture collection no."
    elif change == "literal":
        row["raw_collection_fields"][0]["literal"] = "DSM 321, JCM 456"
    elif change == "disposition":
        row["disposition"] = "unresolved"
    else:
        summary[change] = "0" * 64
    save()
    with pytest.raises(ValueError):
        pilot.check(tmp_path, prior)
