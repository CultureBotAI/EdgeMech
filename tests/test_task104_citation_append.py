"""Verify that imported case reports remain bound to their indexed identity and role."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_task104_citation_indexes_20261211 import digest, encoded, indexed  # noqa: E402


def test_report_path_and_physical_identity_are_checked(tmp_path):
    report = {
        "ordinal": 1,
        "occurrence_id": "urn:one",
        "row_sha256": "row",
        "raw_mentions": [{"role": "record_doi", "normalized_doi": "10.1234/version"}],
    }
    data = encoded(report)
    sha = digest(data)
    (tmp_path / "case.json").write_bytes(data)
    row = {**report, "path": "case.json", "sha": sha}
    manifest = f"{sha}  case.json\n".encode()
    role = indexed(tmp_path, [row], manifest, "path", "sha")
    assert role["raw_mention_incidences"] == {"record_doi": 1}
    with pytest.raises(ValueError, match="different cases"):
        indexed(tmp_path, [dict(row, ordinal=2)], manifest, "path", "sha")
    with pytest.raises(ValueError, match="Report pin differs"):
        indexed(tmp_path, [dict(row, path="another.json")], manifest, "path", "sha")
    with pytest.raises(ValueError):
        indexed(tmp_path, [row, row], manifest, "path", "sha")
