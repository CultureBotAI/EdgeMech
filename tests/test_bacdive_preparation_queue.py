import importlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def queue(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts/adhoc"))
    return importlib.import_module("queue_remaining_bacdive_citations_20261208")


def receipt(queue):
    # Only the identifiers and hashes from the accepted M5 readback are needed here.
    hashes = ROOT / "tests/data/bacdive-20261208-revision-2-sidecar-digests.json"
    return {"phase": "batch", "checked": 25, "new_in_phase": 24, "queued": 25,
            "production_credit": 0, "manifest_sha256": queue.MANIFEST[3], "raw_sha256": queue.RAW_SHA,
            "dispositions": {"agreeing_field": 23, "record_only": 2},
            "sidecar_sha256": json.loads(hashes.read_bytes())}


def test_queue_complement_and_retry(queue, tmp_path):
    source = receipt(queue)
    dest = tmp_path / "next.jsonl"
    summary = queue.publish_queue(ROOT, source, dest)
    data = dest.read_bytes()
    lines = [json.loads(line) for line in data.splitlines()]
    actual = [r["occurrence"] for r in lines]
    historical = {r["occurrence_id"] for pin in (queue.FIRST, queue.FRESH) for r in queue.pinned_rows(ROOT, pin)}
    prepared = set(source["sidecar_sha256"])
    expected = [r for r in queue.pinned_rows(ROOT, queue.MANIFEST)
                if r["origin_transform"] == "bacdive/edges.tsv" and r["occurrence_id"] not in historical | prepared]
    assert summary["queued"] == 623
    assert actual == sorted(expected, key=queue.order_key)
    assert all(r["preparation_status"] == "preparation_pending" and
               r["scientific_review_status"] == "scientific_review_queued" for r in lines)
    inode = dest.stat().st_ino
    assert queue.publish_queue(ROOT, source | {"elapsed_seconds": 123.456}, dest) == summary
    assert dest.stat().st_ino == inode and dest.read_bytes() == data
    source["sidecar_sha256"][next(iter(prepared))] = "d" * 64
    with pytest.raises(ValueError, match="accepted revision"):
        queue.publish_queue(ROOT, source, dest)
    assert dest.read_bytes() == data


def test_superseded_batch_cannot_publish_fresh_queue(queue, tmp_path):
    source = receipt(queue)
    # Only these two LPSN case hashes changed between the first and final readbacks.
    source["sidecar_sha256"].update({
        "urn:kg-microbe:occurrence:v1:abd525dcdfdce627eeadc56d5b359009d2a44de52c43d07807332c014c809d4e":
            "b29b90e709cae3e7641f707d021df31d39e5c1c0c3010dc338d87be86a29f03c",
        "urn:kg-microbe:occurrence:v1:afe83fdb963e9317bed680d062dc29557e10b3133048ecdd26037fb0823af5e1":
            "4dc39f4a8e294fa78ae9d7c082b4b079968a60be0a6ed93afb69e2d603b5ed43",
    })
    dest = tmp_path / "next.jsonl"
    with pytest.raises(ValueError, match="accepted revision"):
        queue.publish_queue(ROOT, source, dest)
    assert not dest.exists()


@pytest.mark.parametrize(("name", "value"), [
    ("phase", "canary"), ("checked", 24), ("queued", 24), ("production_credit", False),
    ("raw_sha256", "0" * 64), ("manifest_sha256", "0" * 64), ("sidecar_sha256", {}),
    ("dispositions", None), ("dispositions", {"agreeing_field": 25}),
    ("dispositions", {"agreeing_field": 23, "record_only": 2.0}),
])
def test_bad_readback_cannot_create_queue(queue, tmp_path, name, value):
    dest = tmp_path / "next.jsonl"
    with pytest.raises(ValueError):
        queue.publish_queue(ROOT, receipt(queue) | {name: value}, dest)
    assert not dest.exists()
