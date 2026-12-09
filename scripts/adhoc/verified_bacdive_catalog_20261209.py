"""Open the exact SHA-256-pinned BacDive SQLite image for read-only queries (#372, 2026-12-09)."""

import hashlib
import sqlite3
from contextlib import closing, contextmanager


@contextmanager
def verified_catalog(path, expected_sha256):
    image = path.read_bytes()
    if hashlib.sha256(image).hexdigest() != expected_sha256:
        raise ValueError("Unexpected BacDive catalog SHA-256")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(image)
        del image
        db.execute("PRAGMA query_only=ON")
        yield db
