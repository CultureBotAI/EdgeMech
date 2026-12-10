import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("lookup_release_nodes_20261210")


def make_release(root, data):
    member = "merged-kg_nodes.tsv"
    (root / member).write_bytes(data)
    facts = {"sha256": hashlib.sha256(data).hexdigest(), "rows": 3, "bytes": len(data)}
    manifest = json.dumps({"members": {member: facts}}).encode()
    (root / "manifest.json").write_bytes(manifest)
    return hashlib.sha256(manifest).hexdigest()


def test_exact_id_all_rows_and_byte_locators(tmp_path, reader):
    data = "id\tcategory\tname\r\nx:1\tclass:A\tcafé\r\nx:10\tclass:B\tx:2\r\nx:1\tclass:C\tz".encode()
    pin = make_release(tmp_path, data)
    hits = reader.lookup(tmp_path, pin, ["x:1", "x:2"])["matches_by_id"]
    assert hits["x:2"] == []
    assert [r["physical_line"] for r in hits["x:1"]] == [2, 4]
    assert [r["fields"]["category"] for r in hits["x:1"]] == ["class:A", "class:C"]
    for row in hits["x:1"]:
        start = row["byte_offset"]
        raw = data[start:start + row["byte_length"]]
        assert raw == row["row_text"].encode()
        assert hashlib.sha256(raw).hexdigest() == row["row_sha256"]


def test_checks_even_unmatched_tail_and_manifest(tmp_path, reader):
    data = b"id\tcategory\nx:1\ta\nx:2\tb\nx:3\tc\n"
    pin = make_release(tmp_path, data)
    with pytest.raises(ValueError, match="manifest digest"):
        reader.lookup(tmp_path, "0" * 64, ["x:1"])
    (tmp_path / reader.MEMBER).write_bytes(data[:-2] + b"d\n")
    with pytest.raises(ValueError, match="Full node member"):
        reader.lookup(tmp_path, pin, ["x:1"])
