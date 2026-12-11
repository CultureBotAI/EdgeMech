import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_residual_pmid_openalex_20261211")


def work(pmid, key, doi=None):
    ident = "https://openalex.org/W" + key
    ids = {"openalex": ident, "pmid": "https://pubmed.ncbi.nlm.nih.gov/" + pmid}
    if doi:
        ids["doi"] = doi
    return {"id": ident, "ids": ids, "doi": doi}


def page(works):
    return {"meta": {"count": len(works)}, "results": works}


def test_disambiguate_records_and_roles(reader):
    good = work("10", "20", "https://doi.org/10.1234/AB")
    conflict = work("11", "21", "https://doi.org/10.1234/x")
    conflict["ids"]["doi"] = "https://doi.org/10.1234/y"
    document = page([good, conflict, work("12", "22"), work("12", "23"), work("13", "24")])
    result = reader.project(json.dumps(document), ["10", "11", "12", "13", "14"])
    assert result["10"]["matches"][0]["doi"] == "10.1234/ab"
    assert [row["status"] for row in result.values()] == [
        "same_work_doi", "inconsistent_or_unparsed_doi", "multiple_works", "no_doi", "not_returned",
    ]


def test_different_or_incomplete_membership_fails(reader):
    item = work("10", "20")
    with pytest.raises(ValueError, match="Unexpected returned PMID"):
        reader.project(json.dumps(page([item])), ["11"])
    with pytest.raises(ValueError, match="repeats"):
        reader.project(json.dumps(page([item, item])), ["10"])
    with pytest.raises(ValueError, match="Incomplete"):
        reader.project(json.dumps({"meta": {"count": 1}, "results": []}), ["10"])


def test_cache_rejects_unexpected_fields(tmp_path, reader):
    import hashlib

    ids = ["10"]
    url = reader.request_url(ids)
    path = tmp_path / (hashlib.sha256(url.encode()).hexdigest() + ".json")
    path.write_text(json.dumps({"url": url, "extra": "unrelated cached data"}))
    with pytest.raises(ValueError, match="Unexpected cached response fields"):
        reader.get_page(tmp_path, ids, False)


def test_multiple_page_work_collision_and_malformed_doi(reader):
    first = reader.project(json.dumps(page([work("10", "90", 123)])), ["10"])
    assert first["10"]["status"] == "inconsistent_or_unparsed_doi"
    later = reader.project(json.dumps(page([work("11", "90")])), ["11"])
    seen = set()
    reader.observe_work_ids(seen, first)
    with pytest.raises(ValueError, match="multiple request pages"):
        reader.observe_work_ids(seen, later)
