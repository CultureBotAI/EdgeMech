"""Verify grouped retrospective DOI, native-PMID and public-filename bindings."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_retrospective_citation_group_20261211 import enrollment_witnesses
from retrospective_citation_source_roles_20261211 import (
    endpoint_pmids,
    field_reference,
    prego,
    verify_catalogue_position,
)


def test_catalogue_reference_needs_the_exact_native_numbered_position():
    catalogue = {"@id": 5, "doi/url": "https://example.org/catalog"}
    record = {
        "External links": {"@ref": 5},
        "Reference": [{"@id": 20, "doi/url": "10.1234/article"}, catalogue],
    }
    verify_catalogue_position([(3, record)], 3, "/3/Reference/1", 5, catalogue)
    with pytest.raises(ValueError):
        verify_catalogue_position([(3, record)], 3, "/3/Reference/0", 5, catalogue)


def test_endpoint_pmid_is_on_the_expected_taxonomy_node():
    mapping = dict(
        producer_fields=dict(subject="GTDB:example", object="NCBITaxon:42"),
        normalized_ncbi_taxid="42",
    )
    raw = "\t".join(["NCBITaxon:42", "", "", "", "PMID:31", *([""] * 8)]) + "\n"
    node = dict(
        fields=dict(id="NCBITaxon:42", xref="PMID:31"),
        row_text=raw,
        byte_length=len(raw),
        row_sha256=hashlib.sha256(raw.encode()).hexdigest(),
    )
    nodes = {"matches_by_id": {"GTDB:example": [], "NCBITaxon:42": [node]}}
    assert endpoint_pmids(mapping, nodes) == ["31"]
    node["fields"]["xref"] = "PMID:99"
    with pytest.raises(ValueError):
        endpoint_pmids(mapping, nodes)
    nodes["matches_by_id"]["NCBITaxon:40"] = nodes["matches_by_id"].pop("NCBITaxon:42")
    with pytest.raises(ValueError):
        endpoint_pmids(mapping, nodes)


def test_native_pmid_and_external_med_work_remain_separate():
    lineage = dict(
        ordinal=8,
        occurrence_id="occ",
        row_sha256="sha",
        source_pmids=["31"],
        registered_bacdive_med_pairs={"31": []},
        standard_publications_cell="",
    )
    med = {"observations": {"page": {"pmid": "31", "pmcid": "PMC55", "doi": "10.1234/example"}}}
    args = ({"record_resolution": "no_explicit_locator"}, lineage, med, (8, "occ", "sha"))
    result = prego(*args)
    assert result["native_pmid"] == "31" and result["direct_article_dois"] == []
    assert result["same_pmid_external_med_doi"] == "10.1234/example"
    lineage["standard_publications_cell"] = "doi:10.1234/example"
    with pytest.raises(ValueError):
        prego(*args)


def test_native_join_checks_the_parent_of_the_doi():
    item = "/3/Reference/1"
    owner = "/3/section"
    record = dict(
        record_pointer="/3",
        record_internal_field_reference_links=[
            dict(owner_pointer=owner, ref_pointer=owner + "/@ref", reference_id="5")
        ],
        doi_occurrences=[
            dict(
                pointer=item + "/doi~1url",
                normalized_doi="10.1234/example",
                reference_pointer=item,
                role="reference_doi",
                reference_id="5",
            )
        ],
    )
    args = (record, owner + "/field", owner, item, "10.1234/example")
    assert field_reference(*args)["immediate_reference_id"] == "5"
    record["doi_occurrences"][0]["reference_id"] = "7"
    with pytest.raises(ValueError):
        field_reference(*args)


def test_original_receipt_is_bound_to_the_physical_owner_and_its_public_return():
    public = b"public"
    sha = hashlib.sha256(public).hexdigest()
    identity = dict(ordinal=3, occurrence_id="occ", row_sha256="row")
    limits = ["metadata only"]
    addition = dict(
        entry=identity,
        public_final_locator=dict(path="/operator/final.json", bytes=len(public), sha256=sha),
        native_completion_utc="date",
        public_reading_limits=limits,
    )
    actual = dict(
        physical_identity=identity,
        native_completion_utc="date",
        locator_reading_limits=limits,
        locator=dict(sha256=sha, filename="final.json"),
    )
    args = ([addition], {"by_original": {"3": actual}}, {"handoff/originals/final.json": public})
    enrollment_witnesses(*args)
    assert addition["public_evidence_file"] == "final.json"
    actual["locator_reading_limits"] = ["article"]
    with pytest.raises(ValueError):
        enrollment_witnesses(*args)
