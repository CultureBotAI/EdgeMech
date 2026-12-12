"""Regression tests for the independent release-field verifier, EdgeMech #1385–1387."""

import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import verify_release_field_citation_evidence_20261212 as verifier


def test_sparse_pilot_receipt_stops_before_population_inputs(tmp_path, monkeypatch):
    receipt = tmp_path / "independent-pilot-v2.json"
    receipt.write_text('{"control": 1, "index_sha256": "test"}')
    receipt.chmod(0o600)
    verify = verifier.verify

    def reopen_control(root, folder, phase):
        assert phase == "pilot"
        return {"control": 1, "index_sha256": "test", "originals": 1, "map_rows_checked": 1}

    monkeypatch.setattr(verifier, "verify", reopen_control)
    with pytest.raises(ValueError, match="Saved pilot differs before full verification"):
        verify(tmp_path, tmp_path, "full")


def test_checked_database_survives_path_replacement(tmp_path):
    path = tmp_path / "sample.sqlite"
    with closing(sqlite3.connect(path)) as source:
        source.execute("CREATE TABLE example AS SELECT 123 AS value")
        source.commit()
    path.chmod(0o600)
    original = path.read_bytes()
    with closing(sqlite3.connect(":memory:")) as db:
        pin = verifier.load_index(db, path)
        path.write_bytes(b"different bytes")
        assert db.execute("SELECT value FROM example").fetchone() == (123,)
        assert pin == hashlib.sha256(original).hexdigest()


@pytest.mark.parametrize("coordinate, reference", [([999999], "31"), ([1], "another")])
def test_map_reference_and_coordinates_cannot_drift(coordinate, reference):
    base = {"ordinal": 12, "source_class": "unique_entry", "row_sha256": "row", "occurrence_id": "ord"}
    item = ["/17/Reference/4"]
    mapped = dict(base, candidates=[{"position": [1], "reference_bindings": [
        {"reference_id": "31", "candidate_items": item}]}])
    candidate = {"position": coordinate, "bindings": [
        {"reference_id": reference, "candidate_items": item, "matching_doi_fields": [item[0] + "/doi~1url"]}]}
    row = dict(base, map_source_class="unique_entry", map_sha256="map", record_pointer="/17",
               candidates=json.dumps([candidate]))
    with pytest.raises(ValueError, match="Map coordinates or references differ"):
        verifier.check_mapped_original(row, {"record_index": 17}, mapped, "map")
