import importlib
import json
from pathlib import Path

import pytest


def test_registration_and_absence_are_distinct(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("check_candidate_doi_registry_20261211")
    record = {"DOI": "10.1234/AB", "type": "journal-article", "title": ["Title"]}
    message = {"total-results": 1, "items": [record]}
    page = {"status": "ok", "message-type": "work-list", "message": message}
    keys = ["10.1234/ab", "10.2345/c"]
    result = reader.project(json.dumps(page), keys)
    assert result[keys[0]] == {"state": "crossref_registered", "result_index": 0, "record": record}
    assert result[keys[1]] == {"state": "not_returned"}
    message["total-results"] = 2
    with pytest.raises(ValueError, match="Incomplete"):
        reader.project(json.dumps(page), keys)
    message["items"].append(record)
    with pytest.raises(ValueError, match="repeated"):
        reader.project(json.dumps(page), keys)
