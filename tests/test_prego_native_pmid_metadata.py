"""Test the native PREGO bibliographic metadata join. December 2026."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import prego_native_pmid_metadata_20261210 as audit  # noqa: E402


def item(pmid="100", doi=None):
    return {"id": pmid, "pmid": pmid, "source": "MED", "title": "Sample.", "doi": doi,
            "hasPDF": "Y", "abstractText": "excluded"}


def write_page(path, group, entries):
    from urllib.parse import urlencode

    query = audit.search_query(group)
    url = audit.ENDPOINT + "?" + urlencode({"query": query, "resultType": "lite", "format": "json",
                                            "pageSize": len(group)})
    page = {"request": {"queryString": query, "resultType": "LITE", "pageSize": len(group)},
            "hitCount": len(entries), "resultList": {"result": entries}}
    dest = path / (audit.digest(url.encode()) + ".json")
    dest.write_bytes(json.dumps(page).encode())
    dest.chmod(0o600)


def test_project_availability_flags_without_source_text():
    measured = audit.projection(item())
    assert measured["flags"]["hasPDF"] == "Y" and measured["flags"]["isOpenAccess"] is None
    assert "abstractText" not in measured and measured["doi"] is None and measured["pmcid"] is None


def test_wrong_source_identifier_and_flag_refused():
    for change in ({"source": "PMC"}, {"id": "101"}, {"hasPDF": "yes"}, {"pmcid": "123"}):
        with pytest.raises(ValueError):
            audit.projection({**item(), **change})


def test_empty_page_and_missing_pmids_retained(tmp_path):
    group = ["100", "101"]
    write_page(tmp_path, group, [item()])
    rows, page = audit.lite_page(tmp_path, group, False)
    assert list(rows) == ["100"] and page["requested"] == group and page["returned"] == ["100"]


def test_wrong_requested_id_refused(tmp_path):
    write_page(tmp_path, ["101"], [item()])
    with pytest.raises(ValueError, match="Unexpected source"):
        audit.lite_page(tmp_path, ["101"], False)


def test_one_doi_has_distinct_native_and_historical_identifier():
    literal = "10.1/record"
    index = {literal: {"group": "historical_med_match", "pairs": [{"pmid": "1"}]}}
    link = audit.links(item("100", literal.upper()), index, {literal: ["10.1/old"]})
    assert link["literal_doi"] == literal and link["historical_item_pmids"] == ["1"]
    assert not link["historical_same_pmid_doi_match"]
    assert link["substituted_work_for_literals"] == ["10.1/old"]
    exception = {literal: {"group": "historical_med_exception", "exception": {"historical_pmid": "100"}}}
    link = audit.links(item("100", literal), exception, {})
    assert link["native_pmid_in_historical_item"] and not link["historical_same_pmid_doi_match"]


def test_ordinal_preserves_duplicate_pmids_and_mixed_predecessor_scopes():
    originals = [{"ordinal": 2, "source_pmids": ["100", "99", "100"]},
                 {"ordinal": 3, "source_pmids": ["101"]}]
    out = audit.report({"100", "101"}, originals, {"100": {"a": item()}}, {}, {}, [], {"a"})
    assert [r["selected_native_pmids"] for r in out["occurrences"]] == [["100", "100"], ["101"]]
    assert out["occurrences"][0]["source_pmids"] == ["100", "99", "100"]
    assert out["counts"] == {"prior_RETURNED": 1, "queried_NOT_RETURNED": 1}
