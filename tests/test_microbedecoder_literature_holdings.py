"""A correction notice, ambiguous catalog entry or supplement cannot supply a primary body."""

import importlib
from pathlib import Path


def test_separate_historical_correction_and_distinct_originals(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    audit = importlib.import_module("audit_microbedecoder_literature_holdings_20261210")
    original = {"occurrence_id": "case", "row_sha256": "sha", "row_number": 12,
                "references": {}, "fields": {"source_citation": "original title"}}
    resolution = {"resolutions": [{"source_citation": "original title", "resolved_doi": "doi:notice"}]}
    overlay = {"proposals": [{"originals": [{"occurrence_id": "case", "row_sha256": "sha"}],
                              "historical_candidate": {"doi": "notice"}, "proposed_primary": {"doi": "paper"}}]}
    roles = audit.citation_rows([original], resolution, overlay)
    assert dict(roles["notice"]) == {"historical_correction_notice": [12]}
    assert dict(roles["paper"]) == {"proposed_primary": [12]}
    pdf = {"kind": "pdf", "state": "verified_local_bytes", "doi_alias_count": 1}
    rows = [
        {"doi": "notice", "occurrences_by_role": roles["notice"], "managed_records": [pdf], "november_retrieval": None},
        {"doi": "paper", "occurrences_by_role": roles["paper"],
         "managed_records": [dict(pdf, doi_alias_count=2), dict(pdf, kind="supplement")],
         "november_retrieval": {"documents": [{"kind": "abstract"}]}},
    ]
    counts = audit.availability_counts(rows)["combined"]
    assert counts["article_body"] == {"doi_keys": 1, "distinct_originals_with_candidate_text": 0}
    assert counts["article_or_abstract"] == {"doi_keys": 2, "distinct_originals_with_candidate_text": 1}
