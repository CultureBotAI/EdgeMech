"""Regression checks for the public identifier comparison, EdgeMech #321, 2026-12-10."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_bacdive_pubmed_identities_20261210 as check  # noqa: E402


def page(items):
    return {
        "request": {"queryString": check.search_query(["100", "101"])},
        "hitCount": len(items),
        "resultList": {"result": items},
    }


def test_declared_zero_results_preserve_unresolved_ids():
    assert check.parse(page([]), ["100", "101"]) == {}
    assert check.compare("10.1234/a", "100", None)["status"] == "PMID_NOT_RETURNED"


def test_matching_and_disagreeing_raw_dois_remain_distinct():
    source = {"id": "100", "pmid": "100", "source": "MED", "doi": "10.1234/A"}
    record = check.parse(page([source]), ["100", "101"])["100"]
    assert check.compare("10.1234/a", "100", record)["status"] == "DOI_MATCH"
    other = check.compare("10.1234/b", "100", record)
    assert (other["status"], other["raw_doi"], other["indexed_doi"]) == (
        "DOI_DIFFERS",
        "10.1234/b",
        "10.1234/A",
    )
    assert check.compare("10.1234/a", "100", {})["status"] == "INDEXED_DOI_ABSENT"


def test_only_ascii_case_is_normalized_in_the_source_roster():
    assert check.compare("10.1234/s", "100", {"doi": "10.1234/S"})["status"] == "DOI_MATCH"
    assert check.compare("10.1234/s", "100", {"doi": "10.1234/ſ"})["status"] == "DOI_DIFFERS"


@pytest.mark.parametrize("field,value", [("source", "PMC"), ("id", "999"), ("pmid", "999")])
def test_rejects_unrequested_records(field, value):
    item = {"source": "MED", "id": "100", "pmid": "100", field: value}
    with pytest.raises(ValueError):
        check.parse(page([item]), ["100", "101"])


def test_rejects_duplicate_or_incomplete_page():
    item = {"source": "MED", "id": "100", "pmid": "100"}
    with pytest.raises(ValueError):
        check.parse(page([item, item]), ["100", "101"])
    with pytest.raises(ValueError):
        check.parse({**page([item]), "hitCount": 2}, ["100", "101"])


def test_offline_replay_checks_the_query_and_preserves_the_cache(tmp_path):
    ids = ["100", "101"]
    query = check.search_query(ids)
    cache = tmp_path / (check.sha(query.encode()) + ".json")
    payload = json.dumps(page([])).encode()
    check.save_once(cache, payload)
    check.save_once(cache, payload)
    with pytest.raises(ValueError):
        check.save_once(cache, b"rewritten")
    assert check.get_page(tmp_path, ids, True) == ({}, check.sha(payload))
    with pytest.raises(ValueError):
        check.parse(json.loads(payload), list(reversed(ids)))
    with pytest.raises(FileNotFoundError):
        check.get_page(tmp_path, ["102"], True)
