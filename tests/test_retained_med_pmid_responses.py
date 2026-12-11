"""Only the MED result's own explicit identifiers can establish a correspondence."""

import importlib
import json
from pathlib import Path

import pytest


def test_same_result_and_namespace(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    helper = importlib.import_module("find_retained_med_pmid_responses_20261211")
    items = [{"source": "PMC", "id": "12", "pmid": "12", "doi": "10.1000/other"},
             {"source": "MED", "id": "13", "doi": "10.1000/different"},
             {"source": "MED", "id": "12", "pmid": "12", "doi": "10.1000/OWN"}]
    page = {"version": "6.9", "request": {}, "resultList": {"result": items}}
    def response():
        return json.dumps(page).encode()

    assert helper.matches(response(), {"12"}) == [{"index": 2, "pmid": "12", "doi": "10.1000/own"}]
    items[2].pop("doi")
    assert helper.matches(response(), {"12"}) == [{"index": 2, "pmid": "12", "doi": None}]
    for malformed in (False, 0, [], {}):
        items[2]["doi"] = malformed
        with pytest.raises(ValueError, match="Unexpected DOI"):
            helper.matches(response(), {"12"})
    items[2].pop("doi")
    items[2]["pmid"] = "13"
    with pytest.raises(ValueError, match="explicit PMID"):
        helper.matches(response(), {"12"})
