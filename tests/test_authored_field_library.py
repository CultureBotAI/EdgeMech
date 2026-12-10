"""Field ownership and library-scope regression controls for the offline 191-case join."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from authored_field_library_20261210 import (
    NATIVE_STAIN,
    STOCK_ORIGINAL,
    native_observations,
    observation,
    resolve,
    summarize,
)


def sample():
    parent = "/2/Morphology"
    item = "/2/Reference/0"
    raw = {2: {"Morphology": {"gram stain": "negative", "@ref": 5},
               "Reference": [{"@id": 5}, {"@id": 7}]}}
    field = observation(parent + "/gram stain", parent + "/@ref", 5, item, "signed_gram")
    mention = {"role": "reference_doi", "pointer": item + "/doi~1url", "reference_id": "5",
               "normalized_doi": "10.0/raw", "reference_pointer": item,
               "identity": {"acquisition_doi": "10.0/resolved", "basis": "external_citation_identity_only"}}
    record = {"doi_occurrences": [mention], "record_internal_field_reference_links": [
        {"owner_pointer": parent, "reference_id": "5"}]}
    catalog = {"10.0/resolved": {"m1_highest": "pdf", "citations": [
        {"ordinal": 8, "role": "reference_doi", "raw_key": "10.0/raw",
         "pointer": mention["pointer"], "identity_basis": "external_citation_identity_only",
         "record_route": "release"}]}}
    return field, raw, {"/2": record}, catalog


def test_identity_correction_stays_on_its_exact_raw_item():
    field, raw, cases, catalog = sample()
    [mention] = resolve(field, 8, raw, cases, catalog)["mentions"]
    assert (mention["literal"], mention["acquisition_doi"], mention["highest"]) == (
        "10.0/raw", "10.0/resolved", "pdf")
    catalog["10.0/resolved"]["citations"][0]["ordinal"] = 9
    with pytest.raises(ValueError, match="another original"):
        resolve(field, 8, raw, cases, catalog)


def test_only_bound_item_and_role_supply_field_availability():
    field, raw, cases, catalog = sample()
    source = cases["/2"]["doi_occurrences"][0]
    cases["/2"]["doi_occurrences"] = [
        {**source, "reference_pointer": "/2/Reference/1", "reference_id": "7"},
        {**source, "role": "bibliography_doi"}]
    row = resolve(field, 8, raw, cases, catalog)
    assert not row["mentions"]
    counts = summarize([{"bindings": [row]}, {"bindings": []}])["originals_by_strongest_field_source"]
    assert counts == {"bound_reference_without_acquisition_doi": 1, "unchecked": 1}


def test_ambiguous_reference_and_unrelated_owner_refused():
    field, raw, cases, catalog = sample()
    raw[2]["Reference"].append({"@id": 5})
    with pytest.raises(ValueError, match="uniquely"):
        resolve(field, 8, raw, cases, catalog)
    with pytest.raises(ValueError, match="another observation"):
        observation("/2/Morphology/value", "/2/Other/@ref", 5, "/2/Reference/0", "test")


def test_native_producer_keeps_separate_stock_occurrence(monkeypatch, tmp_path):
    import authored_field_library_20261210 as reader

    row = {"ordinal": NATIVE_STAIN, "row_sha256": "row", "occurrence_id": "original",
           "release": {"triple": ["taxon:1", "biolink:has_phenotype", "METPO:1000699"]},
           "historical_producer_matches": [{"table": "bactotraits", "same_relation_and_source": True,
                                           "differing_shared_columns": []}]}
    owner = {"record_index": 4, "bacdive_id": 9, "owner_pointer": "/4/Morphology",
             "ref_pointer": "/4/Morphology/@ref", "reference_id": "6"}
    products = {"residual": {"rows": [row]}, "native_field_owner": [owner]}
    monkeypatch.setattr(reader, "load", lambda root, key: products[key])
    data = {"crosswalk": b"bacdive:9\tdeposit\tname\ttaxon:1\n",
            "native_stain": b"Bacdive_ID;G_negative;G_positive\n9;1;0\n",
            "native_shape": b"Bacdive_ID\tfield_code_trimmed\tvalue\n9\tS_rod\t1\n"}
    monkeypatch.setattr(reader, "INPUTS", {k: (k, "test") for k in data})
    monkeypatch.setattr(reader, "checked", lambda path, sha: data[path.name])
    raw = {4: {"General": {"BacDive-ID": 9}, "Morphology": {"gram stain": "negative"}}}
    members = {NATIVE_STAIN: row}
    [(ordinal, link)] = native_observations(tmp_path, members, raw)
    assert ordinal == NATIVE_STAIN and link["stock_citation_original"] == STOCK_ORIGINAL
    assert link["route"] == "bactotraits_native_record"
    row["historical_producer_matches"][0]["differing_shared_columns"] = ["relation"]
    with pytest.raises(ValueError, match="Producer original"):
        list(native_observations(tmp_path, members, raw))
