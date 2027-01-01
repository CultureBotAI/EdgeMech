"""Verify that the independent v11 replay distinguishes missing and invalid bodies."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


def test_physical_bytes_and_pdf_format_are_independent(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    replay = importlib.import_module("replay_v11_work_holdings_20261212")
    content = b"stored as PDF, but HTML"
    obj = hashlib.sha256(content).hexdigest()
    entry = {"kind": "pdf", "object_sha256": obj, "size_bytes": len(content)}
    canonical = json.dumps(entry).encode()
    pin = hashlib.sha256(canonical).hexdigest()
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / (pin + ".json")).write_bytes(canonical)
    assert replay.check_record(tmp_path, pin, entry) is False
    directory = tmp_path / "objects" / "sha256" / obj[:2]
    directory.mkdir(parents=True)
    (directory / obj).write_bytes(content)
    with pytest.raises(ValueError, match="Invalid payload"):
        replay.check_record(tmp_path, pin, entry)


def test_reported_payload_metadata_and_multiplicity(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    replay = importlib.import_module("replay_v11_work_holdings_20261212")
    entry = {"kind": "artifact", "size_bytes": 4, "object_sha256": "d"}
    catalog = {"p": entry}
    row = {**entry, "record_sha256": "p"}
    assert replay.reported_records([row], catalog) == {"p": row}
    with pytest.raises(ValueError, match="Reported payload"):
        replay.reported_records([{**row, "kind": "pdf"}], catalog)
    with pytest.raises(ValueError, match="Repeated report"):
        replay.reported_records([row, row], catalog)
