"""The isolation category is read from the verified file descriptor."""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import read_bacdive_isolation_category_locators_20261211 as reader  # noqa: E402


def test_switching_path_after_hash_does_not_change_record(tmp_path, monkeypatch):
    original, replacement, path = (tmp_path / n for n in ("original", "replacement", "source"))
    original.write_bytes(b'[{"row":0},{"row":1}]')
    replacement.write_bytes(b'[{"row":0},{"row":999}]')
    path.symlink_to(original)
    monkeypatch.setattr(reader, "RAW_SHA", hashlib.sha256(original.read_bytes()).hexdigest())
    measure = hashlib.file_digest

    def switch_path(stream, algorithm):
        result = measure(stream, algorithm)
        path.unlink()
        path.symlink_to(replacement)
        return result

    monkeypatch.setattr(hashlib, "file_digest", switch_path)
    assert reader.raw_record(path, 1) == {"row": 1}
    assert path.resolve() == replacement
