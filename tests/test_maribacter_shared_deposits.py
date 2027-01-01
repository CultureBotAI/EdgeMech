"""Check which evidence can distinguish the two frozen Maribacter records."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_maribacter_shared_deposits_20261214")


def test_equals_within_and_between_identifiers(audit):
    assert audit.deposit_codes("KCTC = 12966T=CCUG=47098T|DSM=198400") == {"KCTC12966", "CCUG47098"}


def test_shared_deposits_retain_both_owners(audit, monkeypatch):
    def record(bid, deposits, accession):
        return {
            "General": {"BacDive-ID": bid},
            "External links": {"culture collection no.": deposits},
            "Sequence information": {"16S sequences": {"accession": accession}},
            "Morphology": {"cell morphology": [{}]},
        }

    first = record(5604, "DSM 19840, KCTC 12966", "AY271623")
    second = record(132751, "DSM 16470, KCTC 12966", "AY2716230")
    monkeypatch.setattr(audit, "iter_records", lambda _: [(5589, first), (55749, second)])
    total, owners, _ = audit.archive_owners(None)
    assert total == 2
    assert [row[1] for row in owners["KCTC12966"]] == [5604, 132751]
    assert [row[1] for row in owners["AY271623"]] == [5604]


def test_similar_doi_is_not_the_cited_compilation(audit, monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "confirm_identity", lambda _: None)
    record = {
        "morphology": {"@ref": [30026]},
        "field_references": [["/5589/Reference/2", 30026, audit.COMPILER + "0"]],
    }
    with pytest.raises(ValueError, match="compilation reference"):
        list(audit.physical_links(tmp_path, {"native_record_evidence": {5604: record}}))
