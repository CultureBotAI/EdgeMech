"""Source, reference and cross-strain controls for the September BactoTraits lookup."""

import gc
import sqlite3
import sys
import weakref
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from bactotraits_native_citations_20261210 import SOURCE, NativeRoute
from measure_bactotraits_native_citations_20261210 import summarize


def fixture_route():
    route = object.__new__(NativeRoute)
    route.header = ["subject", "predicate", "object", "primary_knowledge_source", "publications"]
    fields = dict(zip(route.header, ["NCBITaxon:42", "biolink:has_phenotype", "METPO:1000699", SOURCE, ""], strict=True))
    route.producer = {tuple(fields[k] for k in route.header): [(13, "row")]}
    route.columns = {"METPO:1000699"}
    source = {"bacdive_id": 7, "native_line": 8, "native_row_sha256": "native", "crosswalk_ambiguous": False,
              "accessions": ("DEPOSIT 1",), "genus": "Example", "species": "bacterium"}
    route.candidates = {("NCBITaxon:42", "METPO:1000699"): [(source, 63, "G_negative", "1")]}
    route.raw = {7: [(11, {"DEPOSIT 1"}, "Example", "Example bacterium",
                      {"gram stain": [("/11/cell/gram stain", "negative", [29])]}, {"29": ["/11/Reference/0"]})]}
    route.deposit_frequency = {"DEPOSIT 1": 1}
    route.record_index = lambda bid: (11,)
    route.paper_mentions = lambda idx: [
        ("reference_doi", "10.example/paper", "/11/Reference/0", "29"),
        ("bibliography_doi", "10.example/other", None, None)]
    return route, fields


def test_native_column_exact_field_and_independent_bibliography():
    route, fields = fixture_route()
    out = route.bind(fields)
    assert out["source_column_index"] == 63 and out["record_index"] == 11
    assert out["field_typed_keys"] == ["10.example/paper"]
    assert out["record_typed_keys"] == ["10.example/other", "10.example/paper"]
    assert route.bind({**fields, "publications": "changed"})["disposition"] == "absent_or_ambiguous_archived_producer_row"


@pytest.mark.parametrize("count,reason", [(0, "native_property_absent"), (2, "ambiguous_native_row_or_column")])
def test_absent_or_ambiguous_native_input_has_no_citation(count, reason):
    route, fields = fixture_route()
    key = (fields["subject"], fields["object"])
    route.candidates[key] *= count
    out = route.bind(fields)
    assert out["disposition"] == reason and not out["record_typed_keys"]


def test_multiple_full_producer_rows_cannot_identify_the_archived_input():
    route, fields = fixture_route()
    route.producer[tuple(fields[k] for k in route.header)].append((14, "another"))
    result = route.bind(fields)
    assert result["disposition"] == "absent_or_ambiguous_archived_producer_row"
    assert not result["field_references"] and not result["record_typed_keys"]


def test_same_name_and_shared_deposit_alone_cannot_identify_a_strain():
    route, fields = fixture_route()
    route.deposit_frequency["DEPOSIT 1"] = 2
    assert route.bind(fields)["disposition"] == "strain_identity_not_reconciled"


def test_cross_strain_accession_disagreement_withholds_entire_route():
    route, fields = fixture_route()
    route.candidates[(fields["subject"], fields["object"])][0][0]["accessions"] = ("OTHER",)
    result = route.bind(fields)
    assert result["disposition"] == "strain_identity_not_reconciled"
    assert not result["record_typed_keys"] and not result["field_typed_keys"]


def test_opposite_observation_keeps_record_leads_out_of_field():
    route, fields = fixture_route()
    route.raw[7][0][4]["gram stain"][0] = ("/11/cell/gram stain", "positive", [29])
    result = route.bind(fields)
    assert result["record_typed_keys"] and not result["field_typed_keys"]
    assert result["field_status"] == "raw_property_absent_or_discordant"


def test_aggregate_rejects_duplicate_ordinal_and_unresolved_overlap():
    route, fields = fixture_route()
    row = {**route.bind(fields), "ordinal": 1, "scope_disposition": "eligible", "outside_old_named_routes": True}
    assert summarize([row], 5)["union"] == 6
    with pytest.raises(ValueError, match="Duplicate"):
        summarize([row, row], 5)
    with pytest.raises(ValueError, match="overlap"):
        summarize([{**row, "outside_old_named_routes": False}], 5)


def test_cached_catalogue_queries_release_native_indexes_with_the_session():
    route = object.__new__(NativeRoute)
    route.db = sqlite3.connect(":memory:")
    route.db.execute("CREATE TABLE records(record_index,bacdive_id)")
    route.db.execute("CREATE TABLE doi_occurrences(record_index,role,normalized_doi,reference_pointer,"
                     "reference_id,pointer,start_char)")
    route._indices, route._mentions = {}, {}
    assert route.record_index(7) == () and route.paper_mentions(11) == ()
    ref = weakref.ref(route)
    route.db.close()
    del route
    gc.collect()
    assert ref() is None
