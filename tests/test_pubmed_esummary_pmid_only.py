import importlib
import json
import sys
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


def test_page_error_is_checkpointed_in_full_path(tmp_path, tool, monkeypatch):
    targets = ["2", "3", "4"]
    monkeypatch.setattr(tool, "cohort", lambda root: targets)
    pilot_member = {"uid": "2", "articleids": [{"idtype": "pubmed", "value": "2"}]}
    control = {"uid": tool.POSITIVE,
               "articleids": [{"idtype": "pubmed", "value": tool.POSITIVE},
                              {"idtype": "doi", "value": tool.EXPECTED_DOI}]}
    selected = ["2", tool.POSITIVE]
    good = page(selected, {"2": pilot_member, tool.POSITIVE: control})
    bad = json.loads(page([], {}))
    bad["error"] = "backend failure"

    def saved_page(directory, group, fetch):
        raw = good if group == selected else json.dumps(bad).encode()
        return {"sha256": tool.digest(raw), "file": "stored.json"}, raw, tool.project_page(raw, group)

    monkeypatch.setattr(tool, "page_bytes", saved_page)
    args = ["reader", "--root", str(tmp_path), "--out", str(tmp_path), "--phase"]
    for phase in ("plan", "pilot"):
        monkeypatch.setattr(sys, "argv", [*args, phase])
        tool.main()
    monkeypatch.setattr(sys, "argv", [*args, "full"])
    with pytest.raises(tool.ProviderPageError):
        tool.main()
    checkpoints = list(tmp_path.glob("partial-*.json"))
    assert len(checkpoints) == 1
    partial = json.loads(checkpoints[0].read_bytes())
    assert partial["failed_group"] == ["3", "4"]
    assert partial["failure"] == "ProviderPageError"
    assert list(partial["completed_targets"]) == ["2"]
    assert not (tmp_path / "full.json").exists()
