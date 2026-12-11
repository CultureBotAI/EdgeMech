"""Verify source roles across the archived field, catalogue, article and release."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from collection_excerpt_citation_evidence_20261211 import (  # noqa: E402
    NEUTRAL,
    evidence,
    public_identity,
    source_roles,
)


def deposit_example():
    pointer = "/2/External links/culture collection no."
    predicate = "biolink:close_match"
    files = {
        "collection-field.txt": b'"External links": {"@ref": 6, "culture collection no.": "DSM 12",',
        "collection-reference.txt": b'{"@id":6,"doi/url":"https://www.dsmz.de/collection/catalogue/details/culture/DSM-12"},',
        "paper-reference.txt": b'{"@id":8,"doi/url":"10.1234/paper","pubmed":12},',
        "article-record.json": b'{"identifiers":["doi:10.1234/paper","pmid:12"]}',
    }
    mapping = {
        "ordinal": 5, "occurrence_id": "original", "row_sha256": "row", "bacdive_id": 90,
        "predicate": predicate, "transform": "deposit", "record_identity": "unique_record",
        "field_status": "unique_reference_items", "field_pointers": [pointer], "direct_dois": [],
        "field_to_reference_item_and_doi": [[pointer, "/2/Reference/0", None]],
    }
    record = {"record_pointer": "/2", "doi_occurrences": [
        {"role": "reference_doi", "normalized_doi": "10.1234/paper", "reference_id": "8", "reference_pointer": "/2/Reference/2"},
        {"role": "bibliography_doi", "normalized_doi": "10.1234/paper", "pointer": "/2/External links/literature/0/DOI"},
    ]}
    report = {"strains": [{"bacdive_id": 90, "records": [record]}]}
    release = {"subject": "kgmicrobe.strain:bacdive_90", "object": "kgmicrobe.strain:DSM-12", "predicate": predicate}
    return files, mapping, report, (5, "original", "row"), release


def test_catalogue_owns_deposit_field_and_paper_is_separately_attested():
    result = source_roles(*deposit_example())
    assert result["immediate_reference_id"] == 6
    assert result["direct_article_dois"] == []
    assert result["sibling_doi"] == "10.1234/paper"
    assert result["sibling_pmid"] == 12


@pytest.mark.parametrize("mismatch", ["article", "owner", "predicate", "field"])
def test_evidence_from_another_field_or_paper_is_rejected(mismatch):
    files, mapping, report, ident, release = deposit_example()
    if mismatch == "article":
        files["article-record.json"] = b'{"identifiers":["doi:10.1234/paper","pmid:120"]}'
    elif mismatch == "owner":
        mapping["field_to_reference_item_and_doi"][0][1] = "/2/Reference/2"
    elif mismatch == "predicate":
        mapping["predicate"] = "biolink:related_to"
    else:
        mapping["field_pointers"] = ["/2/Reference/2"]
    with pytest.raises(ValueError):
        source_roles(files, mapping, report, ident, release)


@pytest.mark.parametrize("key", ["ordinal", "bacdive_id"])
def test_field_identity_requires_integer_values(key):
    files, mapping, report, ident, release = deposit_example()
    mapping[key] = float(mapping[key])
    with pytest.raises(ValueError, match="Source field"):
        source_roles(files, mapping, report, ident, release)


def test_public_original_rejects_fractional_json_type():
    with pytest.raises(ValueError, match="Public final"):
        public_identity({"task": 135, "case": {"original": 5.0}}, 135)


@pytest.mark.parametrize("defect", ["producer", "group_bytes", "runtime_ordinal"])
def test_authenticated_subset_still_requires_a_complete_producer_and_typed_measurements(defect):
    fields = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\n"
    row = b"strain\tbiolink:close_match\tdeposit\tskos:closeMatch\tinfores:bacdive\n"
    files = dict.fromkeys(NEUTRAL, b"{}")
    files.update({
        "release.tsv": fields + row,
        "producer.tsv": b"subject\nstrain\n" if defect == "producer" else fields + row,
        "endpoints.tsv": b"id\nstrain\ndeposit\n",
    })
    sizes = [len(data) for data in files.values()]
    if defect == "group_bytes":
        sizes[0] = float(sizes[0])
    case = {
        "source_artifact_readback": {}, "independent_runtime_readback": {},
        "source_extent_by_reader": {}, "artifact_pins": {}, "native_completion_utc": "time",
        "actual_source_delivery": {
            "exact_group_bytes_compared": True, "group_bytes": sizes,
            "group_sha256": [hashlib.sha256(data).hexdigest() for data in files.values()],
        },
    }
    ident = (5, "original", hashlib.sha256(row).hexdigest())
    physical = {"ordinal": 5.0 if defect == "runtime_ordinal" else 5, "occurrence_id": ident[1], "row_sha256": ident[2]}
    files["public_runtime"] = json.dumps({**case, "physical_identity": physical}).encode()
    error = {"producer": "Release, producer", "group_bytes": "Case files differ", "runtime_ordinal": "Runtime and physical"}
    with pytest.raises(ValueError, match=error[defect]):
        evidence({"case": case}, {}, ident, files.__getitem__)
