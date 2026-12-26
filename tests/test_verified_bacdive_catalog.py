"""Verify the catalogue bytes consumed by the four shape readers (#372)."""

import hashlib
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from verified_bacdive_catalog_20261209 import verified_catalog


def test_replacement_between_digest_and_connect_uses_verified_bytes(tmp_path, monkeypatch):
    path = tmp_path / "catalog.sqlite"
    with closing(sqlite3.connect(path)) as original:
        original.execute("CREATE TABLE records (value TEXT)")
        original.execute("INSERT INTO records VALUES ('original')")
        original.commit()
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    real_connect = sqlite3.connect

    def replace_before_connect(*args, **kwargs):
        path.write_bytes(b"replaced after digest")
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", replace_before_connect)
    with verified_catalog(path, expected) as db:
        assert db.execute("SELECT value FROM records").fetchall() == [("original",)]
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            db.execute("DELETE FROM records")
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        db.execute("SELECT value FROM records")
    assert path.read_bytes() == b"replaced after digest"


def test_invalid_digest_rejected_before_sqlite_opens(tmp_path, monkeypatch):
    path = tmp_path / "wrong.sqlite"
    path.write_bytes(b"untrusted")
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("SQLite opened unverified input"))
    with pytest.raises(ValueError, match="SHA-256"), verified_catalog(path, "0" * 64):
        pytest.fail("unverified catalogue accepted")
