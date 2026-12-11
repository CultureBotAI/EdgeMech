"""Preserve typed JSON evidence in canonical bindings and the positive control."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import audit_external_doi_holdings_v4_20261211 as audit  # noqa: E402


def test_catalog_with_float_instead_of_canonical_integer(tmp_path):
    identifier = "pmid:123"
    entry = {"identifiers": [identifier], "kind": "pdf", "size_bytes": 10}
    raw = json.dumps(entry).encode()
    pin = audit.sha(raw)
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / (pin + ".json")).write_bytes(raw)
    with pytest.raises(ValueError, match="Canonical record"):
        audit.record_matches(tmp_path, {pin: {**entry, "size_bytes": 10.0}},
                             {identifier: {pin}}, {identifier})


def test_pilot_count_float_blocks_full_measurement(tmp_path, monkeypatch):
    selection = tmp_path / "pairs.tsv"
    selection.write_text("doi\tpmid\n")
    monkeypatch.setattr(audit, "SELECTORS", audit.sha(selection.read_bytes()))
    status = {"root": str(tmp_path), "status": "ok", "node": "test", "catalog_records": 0, "network_used": False}
    (tmp_path / "status.json").write_text(json.dumps(status))
    (tmp_path / "catalog.json").write_text("{}")
    for f in ("started.utc", "finished.utc"):
        (tmp_path / f).write_text("2026-12-11T18:00:00Z")
    control = {"matched": ["doi:" + audit.CONTROL_DOI, "pmid:" + audit.CONTROL_PMID],
               "kind": "fulltext", "record_sha256": audit.CONTROL_RECORD, "object_sha256": audit.CONTROL_OBJECT,
               "size_bytes": 141076, "state": "verified_local_bytes"}
    monkeypatch.setattr(audit, "record_matches", lambda *args: [control])
    pilot = audit.measurement("pilot", selection, tmp_path)
    (tmp_path / "pilot.json").write_text(json.dumps({**pilot, "catalog_records": 0.0}))
    with pytest.raises(ValueError, match="Stored positive control differs"):
        audit.measurement("full", selection, tmp_path)
