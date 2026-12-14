"""Regression checks for the December 14 Figshare deposit and article identity audit."""

import importlib
import json
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def verifier(monkeypatch):
    directory = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
    monkeypatch.syspath_prepend(str(directory))
    return importlib.import_module("check_figshare_type_publications_20261214")


def test_collection_codes_preserve_spelling_and_bank(verifier):
    assert verifier.deposits("DSMZ 002; DSM 002(T); BCC 076T | BCC 76; LMG 5x") == {
        ("DSM", "002"),
        ("BCC", "076"),
        ("BCC", "76"),
    }


def test_internal_equals_signs_and_equivalent_deposits(verifier):
    assert verifier.deposits("DSM=21156|JCM=15391= BCC = 076T; notDSM=99") == {
        ("DSM", "21156"),
        ("JCM", "15391"),
        ("BCC", "076"),
    }


def test_verified_candidates_reject_ordinal_substitution(verifier, monkeypatch):
    row = {"data_row": 4, "ordinals": [1, 2]}
    authentic = json.dumps({"pair_candidates": [row]}).encode()
    monkeypatch.setattr(verifier, "CANDIDATE_SHA256", {sha256(authentic).hexdigest()})
    assert verifier.verified_candidates(authentic, 2) == [{**row, "ordinals": [2]}]
    with pytest.raises(ValueError, match="Expected one candidate"):
        verifier.verified_candidates(authentic, -1)
    with pytest.raises(ValueError, match="Unexpected candidate report"):
        verifier.verified_candidates(authentic.replace(b"[1, 2]", b"[-1, 2]"), None)


def test_authority_snapshot_checks_names_and_contents(tmp_path, verifier, monkeypatch):
    with pytest.raises(ValueError, match="Missing species-authority directory"):
        verifier.species_records(tmp_path / "absent", set())
    data = b'{"category":"genus"}'
    path = tmp_path / "1.json"
    manifest = f"{sha256(data).hexdigest()}  {path.name}\n".encode()
    monkeypatch.setattr(verifier, "AUTHORITY_INVENTORY_SHA256", sha256(manifest).hexdigest())
    with pytest.raises(ValueError, match="differs"):
        verifier.species_records(tmp_path, set())
    path.write_bytes(data)
    assert verifier.species_records(tmp_path, set()) == ({}, 1)
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="differs"):
        verifier.species_records(tmp_path, set())


@pytest.mark.parametrize(
    ("bank_ids", "med_pmids", "expected"),
    [
        (["BCC 076", "LMG 24"], ["123"], True),
        (["BCC 076", "BCC 76"], ["123"], False),
        (["BCC 076", "LMG 24"], ["123", "124"], False),
        (["BCC 076", "LMG 24"], [], False),
    ],
)
def test_primary_work_requires_two_banks_and_one_own_pmid(verifier, bank_ids, med_pmids, expected):
    work = "10.1234/example"
    candidate = dict(
        work=work,
        species="Genus species",
        banks=["BCC076", "BCC76", "LMG24"],
        bacdive_id=1,
        data_row=4,
        ordinals=[8],
        accession="AB12345",
        literal_doi=work,
        first_page="MM",
        year="2007",
    )
    authority = dict(id=10, type_names=bank_ids, molecules=[], doi=work, pmid="123")
    med = [dict(pmid=pmid, pages="1276–1285", year="2007") for pmid in med_pmids]
    (result,) = verifier.check([candidate], {work: med}, {"genus species": [authority]})
    assert bool(result["independently_identified_article_work"]) == expected
    assert result["year_and_first_page_match"] is False


def test_archive_must_be_pinned_and_have_its_own_med_identifier(tmp_path, verifier):
    work = "10.1234/example"
    path = tmp_path / "archive.json"
    page = {"resultList": {"result": [{"doi": work, "source": "MED", "id": "2", "pmid": "1"}]}}
    data = json.dumps(page).encode()
    path.write_bytes(data)
    with pytest.raises(ValueError, match="Different archived source"):
        verifier.med_records(tmp_path, {path.name: "0" * 64}, {work})
    with pytest.raises(ValueError, match="Unverified MED PMID"):
        verifier.med_records(tmp_path, {path.name: sha256(data).hexdigest()}, {work})
