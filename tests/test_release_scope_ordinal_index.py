"""Check the one-based ordinal lookup and class boundaries for the post-PR299 scope audit."""

import importlib
import json
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_lookup_crosses_shards_and_preserves_independent_evidence_flags(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    index = importlib.import_module("build_release_scope_index_20261209")
    parts = []
    for i, data in enumerate((bytes([0, 21]), bytes([26, 19]))):
        name = f"{i}.zlib"
        packed = zlib.compress(data)
        (tmp_path / name).write_bytes(packed)
        parts.append(dict(first=2*i+1, last=2*i+2, file=name, sha256=index.sha(packed),
                          uncompressed_sha256=index.sha(data)))
    raw = json.dumps(dict(format="edgemech-release-ordinal-flags/v1", occurrences=4, member_sha256="fixture",
                          partitions=parts)).encode()
    (tmp_path / "manifest.json").write_bytes(raw)
    pin = index.sha(raw)
    records = [index.lookup(tmp_path, pin, n) for n in (1, 2, 3, 4)]
    assert [r["ontology_tuple_class"] for r in records] == list(index.CLASSES)
    assert [r["exclude_under_subclass"] for r in records] == [False, True, False, False]
    assert [r["exclude_under_subclass_or_partonomy"] for r in records] == [False, True, True, False]
    assert [r["exclude_under_all_ontology_tuples"] for r in records] == [False, True, True, True]
    assert [r["historical_candidate_ledger"] for r in records] == [False, True, False, False]
    assert [r["historical_ten_quote_pilot"] for r in records] == [False, False, True, False]
    for n in (0, 5):
        with pytest.raises(ValueError):
            index.lookup(tmp_path, pin, n)
    (tmp_path / parts[1]["file"]).write_bytes(zlib.compress(bytes([0, 0])))
    with pytest.raises(ValueError, match="SHA-256"):
        index.lookup(tmp_path, pin, 3)


def test_selected_bitmap_only_uses_tuple_membership(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    selector = importlib.import_module("select_release_review_scope_20261209")
    # Source-name-only, historical-only and unmarked rows are eligible.
    # A historical annotation on a matched tuple still leaves it excluded.
    flags = bytes([16, 17, 18, 19, 4, 8, 21, 0, 16])
    data = zlib.compress(flags)
    (tmp_path / "flags").write_bytes(data)
    source = {"phase": "first_partition", "partitions": [
        dict(first=1, last=len(flags), file="flags", sha256=selector.digest(data), uncompressed_sha256=selector.digest(flags))]}
    monkeypatch.setattr(selector, "source_records", lambda *_: (source, "source", "receipt"))
    output = tmp_path / "selected"
    selector.make(SimpleNamespace(source_index=tmp_path, replay=None, output=output))
    manifest = json.loads((output / "selected-scope-manifest.json").read_bytes())
    assert [manifest["eligible"], manifest["excluded"]] == [5, 4]
    assert selector.unpack(output, manifest["partitions"][0]) == bytes([0b10110001, 0b00000001])
