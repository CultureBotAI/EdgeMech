import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from prepare_gtdb_taxon_label_case_20261211 import digest, source_name  # noqa: E402


def test_summary_is_parsed_from_the_authenticated_bytes(tmp_path, monkeypatch):
    path = tmp_path / "summary.gz"
    row = b'{"tax_name":"source sp000000001"}\n'
    original = gzip.compress(row)
    changed = gzip.compress(b'{"tax_name":"source sp000000001","other":2}\n')
    path.write_bytes(original)
    read_bytes = Path.read_bytes

    def replace_after_snapshot(self):
        snapshot = read_bytes(self)
        self.write_bytes(changed)
        return snapshot

    monkeypatch.setattr(Path, "read_bytes", replace_after_snapshot)
    found = source_name(path, digest(original), "source sp000000001")
    assert found["complete_line_sha256"] == digest(row)
    assert read_bytes(path) == changed
    with pytest.raises(ValueError, match="digest changed"):
        source_name(path, digest(original), "source sp000000001")
