"""Exercise the standalone pilot's read-only catalogue snapshot before the cohort (#387)."""

import hashlib
import importlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


def test_taxonomy_snapshot_is_immutable_and_digest_bound(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    pilot = importlib.import_module("pilot_bacdive_taxonomic_classification_owner_20261209")
    path = tmp_path / "catalog.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE records(id)")
        db.execute("INSERT INTO records VALUES (42)")
        db.commit()
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    with pilot.verified_catalog(path, expected) as snapshot:
        path.write_bytes(b"replacement")
        assert snapshot.execute("SELECT id FROM records").fetchall() == [(42,)]
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            snapshot.execute("DELETE FROM records")
    with pytest.raises(ValueError, match="Digest mismatch"), pilot.verified_catalog(path, expected):
        pytest.fail("The replacement was accepted")
