import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_residual_release_med_authority_20261212")


def test_require_same_returned_med_object_and_complete_literal_doi(audit):
    target = "10.1000/abc"
    r = {"source": "MED", "id": "101", "pmid": "101", "doi": target.upper()}
    others = [
        {**r, "id": "102"},
        {**r, "source": "PMC"},
        {**r, "doi": target + "x"},
        {**r, "pmid": None},
        {**r, "pmid": "x", "id": "x"},
        {**r, "doi": None},
        r,
    ]
    proof = list(audit.matches({"resultList": {"result": others}}, {target}))
    assert len(proof) == 1
    doi, row = proof[0]
    assert (doi, row["doi_literal"], row["pointer"], row["pmid"]) == (
        target,
        target.upper(),
        "/resultList/result/6",
        "101",
    )


def test_matching_ids_still_require_ascii_pmid_digits(audit):
    record = {"doi": "10.1000/abc", "source": "MED", "id": "1٢", "pmid": "1٢"}
    assert list(audit.matches({"resultList": {"result": [record]}}, {record["doi"]})) == []


def test_control_is_checked_before_full_read(audit, monkeypatch, tmp_path):
    work = {
        "doi": audit.PILOT_DOI,
        "numbered_item_pointer": "/89386/Reference/2",
        "numbered_reference_id": "68070",
    }
    proof = {"pmid": "31982966", "pointer": "/resultList/result/0"}
    calls = []

    def scoped(root, pilot):
        calls.append(pilot)
        return [work], [proof], 1

    monkeypatch.setattr(audit, "project", scoped)
    (tmp_path / "pilot-work.tsv").write_text("different")
    with pytest.raises(ValueError, match="Persisted control differs"):
        audit.run(tmp_path, tmp_path, "full")
    assert calls == [True]
