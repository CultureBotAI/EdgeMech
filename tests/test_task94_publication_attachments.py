"""Protect released, native and record-local citation roles on synthetic cases."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import attach_task94_publication_sources_20261211 as audit  # noqa: E402


def test_an_unrelated_strain_record_does_not_remove_released_publication():
    lineage = {"route": "literal", "article_identifiers": ["example/work"]}
    row = {"paper_keys_by_role": {"literal": ["example/work"]}, "paper_doi_on_strain_record": []}
    headers = b"subject\tpublications\n"
    assert audit.release_publication(headers, b"x\tdoi:example/work\n", lineage, row) == "example/work"
    with pytest.raises(ValueError, match="citations differ"):
        audit.release_publication(headers, b"x\t\n", lineage, row)


def test_reviewed_pilot_rejects_other_bytes_permissions_and_symlinks(tmp_path, monkeypatch):
    output = tmp_path / "pilot.json"
    original = b"original control"
    output.write_bytes(original)
    output.chmod(0o600)
    monkeypatch.setattr(audit, "SAVED_PILOT", audit.sha(original))
    assert audit.private_pilot(output) == original
    output.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        audit.private_pilot(output)
    output.chmod(0o600)
    link = tmp_path / "link"
    link.symlink_to(output)
    with pytest.raises(OSError):
        audit.private_pilot(link)
    output.write_bytes(b"different")
    with pytest.raises(ValueError, match="integrity"):
        audit.private_pilot(output)
