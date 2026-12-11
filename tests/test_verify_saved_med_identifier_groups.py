"""Check the raw response's own identifiers and request on the offline verifier."""

import hashlib
import importlib
import json
from pathlib import Path
from urllib.parse import urlencode

import pytest


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    verify = importlib.import_module("verify_saved_med_identifier_groups_20261211")
    query = "SRC:MED AND (EXT_ID:11)"
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urlencode(
        {"query": query, "resultType": "lite", "format": "json", "pageSize": 1}
    )
    name = hashlib.sha256(url.encode()).hexdigest() + ".json"
    receipt = {"url": url, "file": name, "requested": ["11"], "returned": ["11"]}
    item = {"source": "MED", "id": "11", "pmid": "11", "doi": "10.1234/CASE"}
    page = {
        "hitCount": 1,
        "request": {"queryString": query, "resultType": "LITE", "pageSize": 1},
        "resultList": {"result": [item]},
    }

    def check(*, positive_control=None, url_suffix="", returned=("11",)):
        data = json.dumps(page).encode()
        (tmp_path / name).write_bytes(data)
        receipt["sha256"] = hashlib.sha256(data).hexdigest()
        return verify.verify_page({**receipt, "url": url + url_suffix, "returned": list(returned)}, ["11"], tmp_path,
                                  positive_control=positive_control)

    return item, page, check


@pytest.mark.parametrize("label", ["lite", "LITE"])
def test_positive_retains_raw_case(sample, label):
    _, page, check = sample
    page["request"]["resultType"] = label
    assert check(positive_control="11") == {"11": "10.1234/CASE"}


@pytest.mark.parametrize("key,value", [("source", "PMC"), ("id", "12"), ("pmid", "12")])
def test_different_source_or_id(sample, key, value):
    item, _, check = sample
    item[key] = value
    with pytest.raises(ValueError):
        check()


def test_altered_echo_or_count(sample):
    _, page, check = sample
    page["request"]["queryString"] = "SRC:MED AND (EXT_ID:12)"
    with pytest.raises(ValueError, match="echo"):
        check()
    page["request"]["queryString"] = "SRC:MED AND (EXT_ID:11)"
    page["hitCount"] = True
    with pytest.raises(ValueError, match="membership"):
        check()


def test_positive_control_must_return_its_med_record(sample):
    _, page, check = sample
    page["hitCount"] = 0
    page["resultList"]["result"] = []
    assert check(returned=[]) == {}
    with pytest.raises(ValueError, match="Positive control"):
        check(positive_control="11", returned=[])


@pytest.mark.parametrize("suffix", ["&extra=", "&query="])
def test_extra_empty_query_values_are_visible(sample, suffix):
    _, _, check = sample
    with pytest.raises(ValueError, match="URL query differs"):
        check(url_suffix=suffix)
