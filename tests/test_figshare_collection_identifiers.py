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
