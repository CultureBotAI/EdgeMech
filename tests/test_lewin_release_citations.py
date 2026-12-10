"""Distinguish a DOI on a BacDive assertion from the LPSN DOI and PMID endpoints."""

import importlib
from pathlib import Path

import pytest


def test_doi_is_a_field_citation_or_a_publication_endpoint(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("trace_lewin_release_citations_20261210")
    field = {"subject": reader.STRAIN, "object": "CHEBI:85146", "predicate": "METPO:2000002",
             "publications": reader.DOI_NODE + "|https://bacdive.dsmz.de/strain/5499",
             "primary_knowledge_source": "infores:bacdive"}
    assert reader.citation_role(field) == "strain_assimilation_field"
    for paper_id in (reader.DOI_NODE, reader.PMID_NODE):
        endpoint = {"subject": "lpsn:775397", "object": paper_id, "predicate": "biolink:close_match",
                    "publications": "", "primary_knowledge_source": "infores:lpsn"}
        assert reader.citation_role(endpoint) == "lpsn_publication_endpoint"
    for changed in ({"publications": reader.DOI_NODE + "0"}, {"primary_knowledge_source": "infores:lpsn"}):
        with pytest.raises(ValueError):
            reader.citation_role({**field, **changed})
