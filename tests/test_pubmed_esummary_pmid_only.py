import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_pmid_only_pubmed_esummaries_20261211")


def page(ids, members):
    return json.dumps({"header": {"type": "esummary", "version": "0.3"},
                       "result": {"uids": ids, **members}}).encode()


def test_distinct_native_and_secondary_ids(tool):
    member = {"uid": "2", "articleids": [{"idtype": "pubmed", "value": "2"},
                                         {"idtype": "doi", "value": " 10.1234/DE "},
                                         {"idtype": "other", "value": "10.4321/other"}]}
    rows = tool.project_page(page(["2"], {"2": member}), ["1", "2"])
    assert rows["1"] == {"status": "not_returned"}
    assert rows["2"]["normalized_dois"] == ["10.1234/de"]
    assert rows["2"]["doi_articleids"] == [" 10.1234/DE "]
    assert rows["2"]["status"] == "one_typed_doi"
    member["articleids"].append({"idtype": "doi", "value": "10.4321/x"})
    assert tool.identifier_row(member, "2")["status"] == "conflicting_typed_dois"
    member["articleids"].append({"idtype": "doi", "value": None})
    assert tool.identifier_row(member, "2")["status"] == "malformed_typed_doi"
    member["articleids"] = [{"idtype": "pubmed", "value": "2"}]
    assert tool.identifier_row(member, "2")["status"] == "no_typed_doi"
    member["articleids"].append({"idtype": "pubmed", "value": "3"})
    assert tool.identifier_row(member, "2")["status"] == "pubmed_articleid_mismatch"
    assert tool.identifier_row(member, "1")["status"] == "uid_mismatch"
    assert tool.identifier_row(None, "2")["status"] == "uid_mismatch"
    assert tool.identifier_row({"uid": "2", "error": "deleted"}, "2")["status"] == "provider_item_error"


@pytest.mark.parametrize("ids,members", [
    (["2", "2"], {"2": {}}), (["3"], {"3": {}}), ([], {"2": {}}), (["2"], {}),
])
def test_unexpected_page_membership(tool, ids, members):
    with pytest.raises(ValueError, match="membership"):
        tool.project_page(page(ids, members), ["2"])


def test_immutable_request_replay(tmp_path, tool, monkeypatch):
    group = ["2"]
    raw = page(group, {"2": {"uid": "2", "articleids": [{"idtype": "pubmed", "value": "2"}]}})

    class Response:
        status = 200

        def __init__(self, url, timeout):
            self.url = url

        def geturl(self):
            return self.url

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return raw

    monkeypatch.setattr(tool, "urlopen", Response)
    receipt, saved, observations = tool.page_bytes(tmp_path, group, fetch=True)
    assert saved == raw and observations["2"]["status"] == "no_typed_doi"
    monkeypatch.setattr(tool, "urlopen", lambda *args, **kwargs: pytest.fail("unexpected fetch"))
    assert tool.page_bytes(tmp_path, group, fetch=False) == (receipt, raw, observations)
    (tmp_path / receipt["file"]).write_bytes(b"{}")
    with pytest.raises(ValueError, match="digest"):
        tool.page_bytes(tmp_path, group, fetch=False)
