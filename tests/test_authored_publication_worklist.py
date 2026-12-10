"""Keep a DOI's repository claims, actual holdings and case-level field links distinct."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from authored_publication_worklist_20261210 import source_status, worklist  # noqa: E402


def test_open_pdf_flags_must_come_from_the_same_pair():
    stock = {"m1": [], "m5": [{"kind": "abstract"}]}
    pairs = [{"hasPDF": "Y", "isOpenAccess": "N", "full_text_ids": []},
             {"hasPDF": "N", "isOpenAccess": "Y", "full_text_ids": ["PMC123"]}]
    assert source_status(stock, "no_match", pairs) == "pdf_reported"
    assert source_status(stock, "fulltext", pairs) == "earlier_body_evidence"
    stock["m5"].append({"kind": "pdf"})
    assert source_status(stock, "no_match", pairs) == "body_verified_1706"


def test_citation_on_another_original_does_not_become_a_field_binding():
    doi = "10.1234/article"
    link = {"family": "historical_assay_mapping", "field": "/0/trait", "owner": "/0",
            "reference_id": "1", "item": "/0/ref",
            "mentions": [{"acquisition_doi": doi, "literal": "10.1234/alias",
                          "pointer": "/0/ref/doi", "basis": "external_citation_identity_only"}]}
    native_link = {**link, "family": "signed_gram", "route": "bactotraits_native_record",
                   "stock_citation_original": 9}
    citation = {"ordinal": 2, "role": "bibliography_doi"}
    inputs = {
        "fields": {"rows": [{"ordinal": 1, "occurrence_id": "first", "row_sha256": "row",
                             "bindings": [link, native_link]}]},
        "citations": {"case_index_sha256": "index", "keys": {
            doi: {"citations": [citation], "m1_highest": "no_match", "m1_records": []}}},
        "med": {"pairs": []}, "library": {"resources": {}},
    }
    row = worklist(inputs, {doi})["dois"][doi]
    assert row["record_citations"] == [citation]
    direct, native = row["field_bindings"]
    assert direct["ordinal"] == native["ordinal"] == 1
    assert direct["literal"] == "10.1234/alias"
    assert direct["family"] == "historical_assay_mapping"
    assert "route" not in direct and "stock_citation_original" not in direct
    assert native["family"] == "signed_gram"
    assert native["route"] == "bactotraits_native_record"
    assert native["stock_citation_original"] == 9
    assert row["source_status"] == "other_source_lookup"
