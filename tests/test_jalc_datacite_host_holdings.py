"""Check independent DOI/PMID matches and publication-byte credit in the extension reader."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import audit_jalc_datacite_host_holdings_20261211 as reader  # noqa: E402


def test_distinct_doi_and_pmid_records_stay_separate(monkeypatch):
    hits = [
        {"matched": ["doi:10.9999/test"], "record_sha256": "a", "kind": "artifact", "state": "verified_local_bytes",
         "publication_kind": False},
        {"matched": ["pmid:7"], "record_sha256": "b", "kind": "pdf", "state": "catalog_only",
         "publication_kind": True},
    ]
    monkeypatch.setattr(reader, "record_matches", lambda root, catalog, index, names: hits)
    result = reader.measure({"doi": "10.9999/test", "pmid": "7"}, None, None, None)
    assert result["doi_match"] and result["pmid_match"]
    assert not result["same_record_both"]
    assert not result["verified_publication"] and not result["verified_body"]


def test_joint_resident_publication(monkeypatch):
    hit = {"matched": ["doi:10.9999/test", "pmid:7"], "record_sha256": "c", "kind": "pdf",
           "state": "verified_local_bytes", "publication_kind": True}
    monkeypatch.setattr(reader, "record_matches", lambda root, catalog, index, names: [hit])
    result = reader.measure({"doi": "10.9999/test", "pmid": "7"}, None, None, None)
    assert result["same_record_both"] and result["verified_publication"] and result["verified_body"]
