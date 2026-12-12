"""Check the dated adapter's byte-level admission and pilot-before-full guards."""

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import enroll_madin_public_projection_20261212 as adapter  # noqa: E402


def test_full_requires_saved_exact_pilot(tmp_path):
    result = {"value": 1}
    with pytest.raises(FileNotFoundError):
        adapter.check_pilot(tmp_path, "pilot.json", result, True)
    expected = adapter.check_pilot(tmp_path, "pilot.json", result, False)
    assert adapter.check_pilot(tmp_path, "pilot.json", result, True) == expected
    (tmp_path / "pilot.json").write_bytes(b'{"value":1}')
    with pytest.raises(ValueError):
        adapter.check_pilot(tmp_path, "pilot.json", result, True)


def test_manifest_checks_same_sized_member_and_confines_path(tmp_path):
    directory = tmp_path / "roster"
    directory.mkdir()
    path = directory / "one"
    path.write_bytes(b"a")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    line = f"{digest}  one\n".encode()
    assert adapter.manifest_members(directory, line) == {"one": b"a"}
    with pytest.raises(ValueError):
        adapter.manifest_members(directory, line + line)
    path.write_bytes(b"b")
    with pytest.raises(ValueError):
        adapter.manifest_members(directory, line)
    outside = tmp_path / "outside"
    outside.write_bytes(b"a")
    (directory / "alias").symlink_to(outside)
    with pytest.raises(ValueError):
        adapter.manifest_members(directory, f"{digest}  alias\n".encode())


def test_citation_checkout_requires_committed_revision(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    with pytest.raises(subprocess.CalledProcessError), adapter.citation_readers(tmp_path):
        pytest.fail("An empty checkout cannot supply the citation writers")
