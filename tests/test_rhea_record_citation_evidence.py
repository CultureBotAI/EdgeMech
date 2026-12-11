"""Regression tests for reaction-level citations in selected, unnumbered RDF excerpts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from rhea_record_citation_evidence_20261211 import reaction_pmids


def test_only_current_reaction_can_own_the_citation():
    heading = b'<rdf:Description rdf:about="http://rdf.rhea-db.org/17">'
    citation = b'<rh:citation rdf:resource="http://rdf.ncbi.nlm.nih.gov/pubmed/3"/>'
    assert reaction_pmids(b"\n".join((heading, citation)), "17") == ["3"]
    for boundary in (b"</rdf:Description>", heading.replace(b"/17", b"/18")):
        with pytest.raises(ValueError, match="another RDF node"):
            reaction_pmids(b"\n".join((heading, boundary, citation)), "17")
    with pytest.raises(ValueError, match="repeated"):
        reaction_pmids(b"\n".join((heading, citation, citation)), "17")
