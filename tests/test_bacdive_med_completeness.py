"""Verify the #670 independent reader's per-pair membership, status and cache checks."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import verify_bacdive_med_completeness_20261210 as verify  # noqa: E402


def fixture(cache):
    ids = ["10", "11", "12"]
    keys = ["10.1234/a", "10.1234/b"]
    roster = {"doi_keys": {k: {"same_item_pmids": dict.fromkeys(group)}
                           for k, group in zip(keys, (ids[:2], ids[1:]), strict=True)}}
    query = "SRC:MED AND (EXT_ID:10 OR EXT_ID:11 OR EXT_ID:12)"
    records = [{"source": "MED", "id": "10", "pmid": "10", "doi": "10.1234/A"},
               {"source": "MED", "id": "11", "pmid": "11"}]
    doc = {"request": {"queryString": query, "resultType": "LITE", "cursorMark": "*", "pageSize": 3},
           "hitCount": 2, "resultList": {"result": records}}
    raw = json.dumps(doc).encode()
    q = hashlib.sha256(query.encode()).hexdigest()
    (cache / (q + ".json")).write_bytes(raw)
    table = {"roster_sha256": verify.ROSTER_SHA, "endpoint": verify.ENDPOINT, "batch_size": 128,
             "pages": [{"query_sha256": q, "response_sha256": hashlib.sha256(raw).hexdigest()}],
             "distinct_raw_keys": 2, "counts_by_pair": {"DOI_MATCH": 1, "INDEXED_DOI_ABSENT": 2, "PMID_NOT_RETURNED": 1},
             "pairs": [verify.expected_pair(keys[0], "10", records[0]), verify.expected_pair(keys[0], "11", records[1]),
                       verify.expected_pair(keys[1], "11", records[1]), verify.expected_pair(keys[1], "12", None)]}
    return roster, table


def test_shared_pmid_and_missing_member_keep_all_four_source_pairs(tmp_path):
    source, table = fixture(tmp_path)
    result = verify.check(source, table, tmp_path)
    assert (result["unique_source_pairs"], result["distinct_requested_pmids"], result["distinct_absent_pmids"]) == (4, 3, 1)


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "changed_status", "changed_digest", "external_field"])
def test_divergent_table_fails_closed(tmp_path, mutation):
    source, table = fixture(tmp_path)
    if mutation == "duplicate":
        table["pairs"].append(table["pairs"][0])
    elif mutation == "missing":
        table["pairs"].pop()
    elif mutation == "changed_status":
        table["pairs"][0]["status"] = "DOI_DIFFERS"
    elif mutation == "changed_digest":
        table["pages"][0]["response_sha256"] = "0" * 64
    else:
        table["pairs"][0]["title"] = "extra"
    with pytest.raises(ValueError):
        verify.check(source, table, tmp_path)
