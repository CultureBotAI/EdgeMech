"""Regression tests for reaction-level citations in selected, unnumbered RDF excerpts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from rhea_record_citation_evidence_20261211 import (
    bibliography_pairs,
    case_identity,
    check_reading_extent,
    reaction_pmids,
    rhea_evidence,
)


@pytest.mark.parametrize("pointers,reads", [(1.0, 0), (True, 0), (1, False), (1, 0.0)])
def test_reading_extent_requires_integer_counts(pointers, reads):
    extent = {"native_citation_pointers": 1, "article_or_abstract_contents_read": 0}
    check_reading_extent(extent, False, 1)
    extent.update(native_citation_pointers=pointers, article_or_abstract_contents_read=reads)
    with pytest.raises(ValueError, match="publication reading or pointer count"):
        check_reading_extent(extent, False, 1)


def test_bibliographic_identifiers_must_share_the_exact_native_item():
    parent = [4, "External links", "literature", 1]
    doi = {"path": [*parent, "DOI"], "value": "10.5555/example"}
    pmid = {"path": [*parent, "Pubmed-ID"], "value": "12"}
    assert bibliography_pairs([doi, pmid]) == [
        {"item_path": parent, "doi": doi["value"], "pmid": pmid["value"]}
    ]
    with pytest.raises(ValueError, match="do not share"):
        bibliography_pairs(
            [doi, {**pmid, "path": [4, "External links", "literature", 2, "Pubmed-ID"]}]
        )
    with pytest.raises(ValueError, match="Duplicate"):
        bibliography_pairs([doi, doi, pmid])


def test_only_current_reaction_can_own_the_citation():
    heading = b'<rdf:Description rdf:about="http://rdf.rhea-db.org/17">'
    citation = b'<rh:citation rdf:resource="http://rdf.ncbi.nlm.nih.gov/pubmed/3"/>'
    assert reaction_pmids(b"\n".join((heading, citation)), "17") == ["3"]
    for boundary in (b"</rdf:Description>", heading.replace(b"/17", b"/18")):
        with pytest.raises(ValueError, match="another RDF node"):
            reaction_pmids(b"\n".join((heading, boundary, citation)), "17")
    with pytest.raises(ValueError, match="repeated"):
        reaction_pmids(b"\n".join((heading, citation, citation)), "17")


@pytest.mark.parametrize(
    "level,key",
    [
        ("final", "task"),
        ("source", "task"),
        ("source", "original"),
        ("case", "ordinal"),
        ("manifest", "task"),
    ],
)
def test_rhea_identity_requires_integers(level, key):
    source = dict(
        task=1,
        original=2,
        disposition="PASS_BOUNDED_COMPLETED_SOURCE_ARTIFACT_CORRESPONDENCE",
        independent_runtime_receipt={"sha256": "3" * 64},
    )
    identity = dict(row_number="2", occurrence_id="x", row_sha256="4" * 64, physical_sha="4" * 64)
    case = dict(
        ordinal=2,
        identity=identity,
        outer={"exit_code": 0},
        source_owner_public_readback=source,
        runtime_independent={"sha256": "3" * 64},
        status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_LIMITS",
    )
    final = dict(visibility="PUBLIC", task=1, case=case)
    manifest = {"task": 1}
    assert case_identity(final, manifest["task"]) == (2, "x", "4" * 64)
    node = {"source": source, "case": case, "final": final, "manifest": manifest}[level]
    node[key] = float(node[key])
    with pytest.raises(ValueError, match="Public case identity"):
        case_identity(final, manifest["task"])


@pytest.mark.parametrize(
    "sizes,message", [([4, 4], "Repeated"), ([4.0], "byte count"), ([False], "byte count")]
)
def test_invalid_staged_manifest_fails_before_read(sizes, message):
    inputs = [{"file": "item", "bytes": n} for n in sizes]
    final = {"case": {"source_owner_public_readback": {"positive_inputs": inputs}}}
    with pytest.raises(ValueError, match=message):
        rhea_evidence(final, {}, lambda key: pytest.fail("Unexpected source read"))
