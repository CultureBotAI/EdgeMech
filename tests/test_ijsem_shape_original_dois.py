"""Conservative identity, direct-reference and computed citation boundaries."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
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
