"""Preserve native venue roles when a DOI and PMID jointly identify a paper (#321)."""

import gzip
import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_bibliographic_venue_pair_20261211")


def test_same_record_requires_both_identifiers_and_retains_both_directions(audit):
    refs = [
        {"@id": "22", "journal": "Syst. Appl. Microbiol. 12: 3–8 2000", "doi/url": "10.9999/A", "pubmed": 51},
        {"@id": 23, "journal": audit.IJSEM, "doi/url": "10.9999/b", "pubmed": 52},
    ]
    bib = [
        {"DOI": "https://doi.org/10.9999/a", "Pubmed-ID": "51", "journal": audit.IJSEM, "year": 2000},
        {"DOI": "10.9999/b", "Pubmed-ID": "52", "journal": audit.SAM},
        {"DOI": "10.9999/a", "Pubmed-ID": "99", "journal": audit.SAM},
        {"DOI": "10.9999/c", "Pubmed-ID": "51", "journal": audit.SAM},
        {"DOI": "10.9999/a", "journal": audit.SAM},
    ]
    rows = audit.joint_rows(*audit.collect(29, {"Reference": refs, "External links": {"literature": bib}}))
    assert [r["status"] for r in rows] == [
        "specified_venue_disagreement", "specified_venue_disagreement",
        "no_joint_counterpart", "no_joint_counterpart", "incomplete_or_ambiguous_key",
    ]
    assert rows[0]["reference"]["reference_id"] == "22"
    assert rows[0]["bibliography"]["pointer"] == "/29/External links/literature/0"
    assert rows[0]["reference"]["pmid_raw"] == 51
    assert rows[0]["bibliography"]["pmid_raw"] == "51"
    assert rows[1]["reference"]["venue"] == audit.IJSEM
    assert len(audit.joint_rows(*audit.collect(30, {"External links": {"literature": bib[1]}}))) == 1


def test_singletons_same_venue_duplicates_and_unrecognized_labels(audit):
    ref = {"@id": 2, "doi/url": "10.1234/x", "pubmed": 9, "journal": audit.SAM}
    bib = {"DOI": "10.1234/x", "Pubmed-ID": "9", "journal": "Syst Appl Microbiol"}
    other = dict(bib, journal="Syst Appl Microbiol Reports")
    record = {"Reference": ref, "External links": [{"literature": [bib, bib, other]}]}
    rows = audit.joint_rows(*audit.collect(0, record))
    assert [r["status"] for r in rows] == ["same_venue", "same_venue", "other_or_missing_counterpart_venue"]
    assert len({r["bibliography"]["pointer"] for r in rows}) == 3
    assert {r["reference"]["pointer"] for r in rows} == {"/0/Reference"}
    assert audit.venue("Int J Syst Bacteriol") == "other"
    assert audit.venue("0723-2020") == "other"
    assert audit.venue(None) == "missing"
    assert audit.venue("INT J SYST EVOL MICROBIOL.") == audit.IJSEM
    assert audit.item(dict(ref, **{"doi/url": "10.1234/x 10.9876/y"}), "/path", "reference")[0] is None


def test_pilot_with_removed_med_evidence_refuses_before_full_audit(audit, tmp_path, monkeypatch):
    path = tmp_path / "pilot.gz"
    genuine = b'{"discrepant_works":[{"med":[{"pmid":"1"}]}]}'
    monkeypatch.setattr(audit, "PILOT_JSON_SHA", hashlib.sha256(genuine).hexdigest())
    path.write_bytes(gzip.compress(genuine))
    assert audit.load_verified_pilot(path)["discrepant_works"][0]["med"][0]["pmid"] == "1"
    path.write_bytes(gzip.compress(b'{"discrepant_works":[]}'))
    with pytest.raises(ValueError, match="incomplete pilot"):
        audit.load_verified_pilot(path)
