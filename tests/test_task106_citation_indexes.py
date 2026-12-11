"""A citation on a different RDF subject cannot be assigned to the selected reaction."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_task106_citation_indexes_20261211 import native_pmids


def test_native_citations_require_selected_directional_owner():
    pmids = ["12999797", "2", "3", "4", "5", "6"]
    subject = '<rdf:Description rdf:about="http://rdf.rhea-db.org/19598">'
    statements = [
        f'<rh:citation rdf:resource="http://rdf.ncbi.nlm.nih.gov/pubmed/{pmid}"/>' for pmid in pmids
    ]
    rows = [f"{n}\t{line}" for n, line in enumerate([subject, *statements], 20)]
    excerpt = "\n".join(rows).encode()
    assert native_pmids(excerpt) == dict(zip(pmids, range(21, 27), strict=True))
    with pytest.raises(ValueError, match="another RDF owner"):
        native_pmids(excerpt.replace(b"/19598", b"/19597"))
    with pytest.raises(ValueError, match="Duplicate citation"):
        native_pmids(excerpt + b"\n" + rows[-1].encode())
    with pytest.raises(ValueError, match="citation set differs"):
        native_pmids(excerpt.replace(b"rdf.ncbi.nlm.nih.gov", b"rdf-ncbi.nlm.nih.gov", 1))
