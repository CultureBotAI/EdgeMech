"""Exercise bibliographic identity, abstract presence, and occurrence accounting."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_microbedecoder_abstract_access_20261210")


def med():
    return {
        "doi": "10.1234/X",
        "source": "MED",
        "id": "10",
        "pmid": "10",
        "title": "A <i>sample</i> title.",
        "abstractText": "<p>Summary.</p>",
    }


def test_exact_enrolled_identities(audit):
    r = med()
    assert audit.doi_records([r], {"10.1234/x"}) == {"10.1234/x": r}
    for rows in (
        [r, r],
        [{**r, "doi": "elsewhere"}],
        [{**r, "source": "PMC"}],
        [{**r, "pmid": "11"}],
    ):
        with pytest.raises(ValueError):
            audit.doi_records(rows, {"10.1234/x"})
    ok = audit.compare(r, {"A sample title"}, {"10"})
    assert ok["status"] == "verified_abstract"
    assert ok["abstract_text_sha256"] == audit.digest(b"Summary.")
    assert audit.compare(r, {"Something else"}, {"10"})["status"] == "identity_needs_review"
    assert audit.compare(r, {"A sample title"}, {"11"})["abstract_text_sha256"] is None


def test_no_record_and_no_abstract_are_distinct(audit):
    assert audit.compare(None, {"Title"}, set())["status"].startswith("not_returned")
    for markup in (None, "<p> </p>", "No abstract available."):
        result = audit.compare({**med(), "abstractText": markup}, {"A sample title"}, set())
        assert result["status"] == "verified_record_without_abstract"
        assert result["abstract_text_sha256"] is None


def test_query_scope_and_complete_first_page(audit, tmp_path, monkeypatch):
    request = {
        "queryString": 'DOI:"10.1234/x"',
        "resultType": "core",
        "pageSize": 100,
        "cursorMark": "*",
    }
    response = {"request": request, "hitCount": 1, "resultList": {"result": [med()]}}
    for total in (1, 2, True):
        raw = json.dumps({**response, "hitCount": total}).encode()
        monkeypatch.setitem(audit.PAGES, "control", audit.digest(raw))
        (tmp_path / "control.response").write_bytes(raw)
        if type(total) is int and total == 1:
            assert audit.page(tmp_path, "control", request["queryString"]) == [med()]
        else:
            with pytest.raises(ValueError):
                audit.page(tmp_path, "control", request["queryString"])
        with pytest.raises(ValueError):
            audit.page(tmp_path, "control", 'DOI:"unrequested"')


@pytest.mark.parametrize("records", [[], {}, "", None])
def test_empty_result_requires_array(audit, tmp_path, monkeypatch, records):
    query = 'TITLE:"Example"'
    request = {"queryString": query, "resultType": "core", "pageSize": 100, "cursorMark": "*"}
    raw = json.dumps(
        {"request": request, "hitCount": 0, "resultList": {"result": records}}
    ).encode()
    monkeypatch.setitem(audit.PAGES, "control", audit.digest(raw))
    (tmp_path / "control.response").write_bytes(raw)
    if records == []:
        assert audit.page(tmp_path, "control", query) == []
    else:
        with pytest.raises(ValueError):
            audit.page(tmp_path, "control", query)


def test_only_primary_roles_increment_original_coverage(audit):
    one = {
        "status": "verified_abstract",
        "previous_text_kinds": [],
        "occurrences_by_role": {"historical_correction_notice": [1, 2]},
    }
    before = {**one, "previous_text_kinds": ["pdf"], "occurrences_by_role": {"literal": [3]}}
    primary = {**one, "occurrences_by_role": {"proposed_primary": [1]}}
    summary = audit.rollup([one, before, primary])
    assert summary["originals"] == 3
    assert summary["prior_text_originals"] == 1
    assert summary["additional_originals_with_abstract"] == 1
    assert summary["remaining_without_verified_text"] == 1
    assert audit.previous_depth(
        {
            "managed_records": [
                {"kind": "pdf", "doi_alias_count": 2, "state": "verified_local_bytes"},
                {"kind": "abstract", "doi_alias_count": 1, "state": "unavailable"},
            ],
            "november_retrieval": {"documents": [{"kind": "oa_fulltext"}]},
        }
    ) == ["oa_fulltext"]


def test_pdf_locator_requires_same_pmc_article_and_free_index_entry(audit):
    link = {
        "site": "Europe_PMC",
        "availabilityCode": "F",
        "documentStyle": "pdf",
        "url": "https://europepmc.org/articles/PMC123?pdf=render",
    }
    source = {
        "pmcid": "PMC123",
        "inPMC": "Y",
        "hasPDF": "Y",
        "isOpenAccess": "N",
        "fullTextIdList": {"fullTextId": ["PMC123"]},
        "fullTextUrlList": {"fullTextUrl": [link]},
    }
    assert audit.pmc_pdf_locator(source) == {
        "pmcid": "PMC123",
        "url": link["url"],
        "availability_code": "F",
        "indexed_open_access": "N",
    }
    oa = {
        **source,
        "isOpenAccess": "Y",
        "fullTextUrlList": {"fullTextUrl": [{**link, "availabilityCode": "OA"}]},
    }
    assert audit.pmc_pdf_locator(oa)["availability_code"] == "OA"
    for patch in (
        {"pmcid": None},
        {"hasPDF": "N"},
        {"inPMC": "N"},
        {"fullTextIdList": {"fullTextId": ["PMC999"]}},
        {"fullTextIdList": {"fullTextId": "PMC1234"}},
        {"fullTextUrlList": {"fullTextUrl": [{**link, "availabilityCode": "S"}]}},
        {"fullTextUrlList": {"fullTextUrl": [{**link, "url": link["url"].replace("123", "99")}]}},
    ):
        assert audit.pmc_pdf_locator({**source, **patch}) is None


def test_indexed_pdf_coverage_excludes_notice_and_already_covered_original(audit):
    primary = {
        "occurrences_by_role": {"historical_title_match": [1, 2]},
        "pmc_pdf_locator": {"pmcid": "PMC1"},
        "previous_text_kinds": [],
        "status": "verified_record_without_abstract",
    }
    notice = {**primary, "occurrences_by_role": {"historical_correction_notice": [2, 3, 4]}}
    held = {
        **primary,
        "occurrences_by_role": {"literal": [1, 3]},
        "pmc_pdf_locator": None,
        "status": "verified_abstract",
    }
    assert audit.locator_summary([primary, notice, held]) == {
        "doi_keys_with_indexed_pdf": 2,
        "originals_with_indexed_primary_pdf": 2,
        "originals_with_indexed_primary_pdf_without_prior_or_current_text": 1,
    }
