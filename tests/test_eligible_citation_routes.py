"""Check citation-route accounting on repeated, overlapping and excluded occurrence evidence."""
import hashlib
import importlib
import json
from pathlib import Path

import numpy as np
import pytest


@pytest.mark.parametrize("substitution", ["extractor", "normalizer", "fields", "parser_hash", "normalizer_hash"])
def test_unregistered_parser_rejected_before_opening_inputs(monkeypatch, substitution):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("profile_eligible_citation_routes_20261209")
    changes = {
        "extractor": (mod.evidence_campaign, "references", lambda _: ({}, [])),
        "normalizer": (mod.evidence_campaign, "identifier", lambda _: ("pmid", "1")),
        "fields": (mod.evidence_campaign, "REFERENCE_FIELDS", ("publications",)),
        "parser_hash": (mod, "PARSER_SHA", "0" * 64),
        "normalizer_hash": (mod, "NORMALIZER_SHA", "0" * 64),
    }
    monkeypatch.setattr(*changes[substitution])
    with pytest.raises(ValueError):
        mod.profile(None, None, None, None, None, None)


def test_citation_routes_cross_by_original_ordinal(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("profile_eligible_citation_routes_20261209")
    header = ("primary_knowledge_source", "publications", "source_citation", "prego_evidence",
              "prego_evidence_url", "source_citation_base64", "value_encoding")
    cases = [
        ("source1", "doi:10.1234/a|doi:10.1234/a", "", "", "", "", ""),
        ("source1", "doi:10.1234/a", "", "", "https://pubmed.ncbi.nlm.nih.gov/77/", "", ""),
        ("source2", "https://bacdive.dsmz.de/strain/2", "", "", "", "", ""),
        ("source2", "", "", "", "", "", ""),
        ("source3", "PMID:99", "", "", "", "", ""),
    ]
    member = tmp_path / "merged-kg_edges.tsv"
    member.write_text("\n".join("\t".join(row) for row in [header, *cases]) + "\n")
    checksum = hashlib.sha256(member.read_bytes()).hexdigest()
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"members": {member.name: {"rows": 5, "sha256": checksum}}}))
    summary = dict(release_manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
                   edge_member_sha256=checksum, first_row=1, last_row=5, scope_manifest_sha256="scope",
                   catalog_sha256="catalog", bridge_sha256="bridge", gross_join_sha256="gross",
                   graph_occurrences={"eligible": {"input_rows": 4, "any_bibliographic_locator": 2},
                                      "excluded": {"input_rows": 1}})
    mask = np.array([True, True, True, True, False])
    record = mod.DOI_BITS["reference_doi"]
    flags = np.array([0, record, record, mod.DOI_BITS["record_doi"], 0], dtype=np.uint8)
    monkeypatch.setattr(mod, "verified_coverage", lambda *_: (mask, flags, summary))
    args = (tmp_path, None, None, None, None, None)
    report = mod.profile(*args)
    assert report["overlap"] == dict(graph_only=1, both=1, record_only=1, neither=1)
    assert report["routes"] == dict(doi_only=1, doi_and_pmid=1, pmid_only=0,
                                    other_reference_text=1, no_reference_text=1)
    assert report["by_source"]["source3"]["excluded"] == 1
    assert (report["distinct_doi_candidates"], report["distinct_pmid_candidates"]) == (1, 1)
    assert report["scientific_review_credit"] == 0
    member.write_bytes(member.read_bytes().replace(b"PMID:99", b"PMID:98"))
    with pytest.raises(ValueError, match="digest"):
        mod.profile(*args)
