"""Synthetic pointer, counting and identifier regressions for a taxonomy citation attachment."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from native_taxonomy_citation_evidence_20261211 import contextual, numbered  # noqa: E402


def item(role, path, reference_id=None):
    doi = "10.1234/example"
    return {"role": role, "pointer": path, "reference_pointer": path.rsplit("/", 1)[0] if reference_id else None,
            "reference_id": reference_id, "normalized_doi": doi, "raw_doi": doi}


def example():
    rows = [item("reference_doi", "/8/Reference/3/doi~1url", "42"),
            item("bibliography_doi", "/8/External links/literature/DOI")]
    record = {"record_pointer": "/8", "doi_occurrences": rows, "record_internal_field_reference_links": [
              {"owner_pointer": "/8/General", "ref_pointer": "/8/General/@ref", "reference_id": "42"}]}
    context = {"BacDive-ID": 2, "NCBI tax id": {"NCBI tax id": 99, "Matching level": "species"}}
    public = {"corroborating_BacDive_record": 2, "record_DOI_occurrences": {"numbered": 1, "bibliography": 1,
              "record_version": 0}, "Example_reference_id": 42, "Example_DOI": "10.1234/example"}
    return {"bacdive_id": 2, "records": [record]}, context, public, "NCBITaxon:99"


def test_section_owner_is_contextual():
    got = contextual(*example())
    assert got["contextual_article_doi"] == "10.1234/example"
    assert got["general_section_reference_scope"] == "BacDive General section"


@pytest.mark.parametrize("fault", ["record", "sibling", "role", "same_numeric_type", "other_work", "wrong_taxid", "owner"])
def test_roles_remain_on_the_same_record(fault):
    doc, raw, public, target = example()
    row = doc["records"][0]
    if fault == "record":
        row["doi_occurrences"][1]["pointer"] = "/9/External links/literature/DOI"
    elif fault == "sibling":
        row["record_internal_field_reference_links"][0]["owner_pointer"] = "/8/External links"
    elif fault == "role":
        row["doi_occurrences"][0]["role"] = "bibliography_doi"
    elif fault == "same_numeric_type":
        public["record_DOI_occurrences"]["numbered"] = True
    elif fault == "other_work":
        public["Example_DOI"] = "10.1234/another"
    elif fault == "owner":
        row["doi_occurrences"][0]["reference_id"] = "41"
    else:
        raw["NCBI tax id"]["NCBI tax id"] = 100
    with pytest.raises(ValueError):
        contextual(doc, raw, public, target)


@pytest.mark.parametrize("data", [b"x:header\n", b"0:header\n", b"data\n"])
def test_original_source_line_prefix_required(data):
    with pytest.raises(ValueError):
        numbered(data)
