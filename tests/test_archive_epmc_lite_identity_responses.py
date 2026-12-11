import importlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest


def test_report_scoped_reproducible_archive(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    tool = importlib.import_module("archive_epmc_lite_identity_responses_20261211")
    query = "SRC:MED AND (EXT_ID:7)"
    url = tool.ENDPOINT + "?query=SRC%3AMED+AND+%28EXT_ID%3A7%29&resultType=lite&format=json&pageSize=1"
    filename = tool.digest(url.encode()) + ".json"
    payload = {"request": {"queryString": query, "resultType": "LITE", "pageSize": 1},
               "hitCount": 1, "resultList": {"result": [{"source": "MED", "id": "7", "pmid": "7"}]}}
    raw = json.dumps(payload, indent=2).encode() + b"\n"
    (tmp_path / filename).write_bytes(raw)
    (tmp_path / "previous.json").write_bytes(b"retained elsewhere")
    entry = {"requested": ["7"], "returned": ["7"], "url": url, "file": filename,
             "sha256": tool.digest(raw), "local_note": "private content"}
    report = tmp_path / "report.json"
    report.write_bytes(tool.encoded({"pages": [entry], "internal_path": "/private/path"}))
    pin = tool.digest(report.read_bytes())
    target = tmp_path / "bundle.zip"
    first = tool.archive(report, pin, tmp_path, target)
    assert tool.archive(report, pin, tmp_path, target) == first
    with ZipFile(target) as saved:
        member = "responses/" + filename
        assert saved.namelist() == ["manifest.json", member]
        assert saved.read(member) == raw
        assert json.loads(saved.read("manifest.json")) == {"pages": [{
            "member": member, "url": url, "requested": ["7"], "returned": ["7"],
            "bytes": len(raw), "sha256": tool.digest(raw),
        }]}
    (tmp_path / filename).write_bytes(raw.rstrip())
    with pytest.raises(ValueError, match="digest"):
        tool.archive(report, pin, tmp_path, target)
    assert tool.digest(target.read_bytes()) == first["sha256"]
