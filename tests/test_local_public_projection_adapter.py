"""Check the dated adapter's byte-level admission and pilot-before-full guards."""

import hashlib
import subprocess
import sys
from pathlib import Path
from types import ModuleType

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


def test_citation_checkout_uses_its_committed_dependencies(tmp_path, monkeypatch):
    scripts = tmp_path / "scripts" / "adhoc"
    scripts.mkdir(parents=True)
    dependency = "fixture_citation_dependency"
    (scripts / f"{dependency}.py").write_text("value = 'archive'\n")
    (scripts / "join_task103_citation_reports_727_20261211.py").write_text(
        "from fixture_citation_dependency import value\n"
        "def raw_mentions(): return value\n"
        "def role_summary(): return value\n"
    )
    (scripts / "retrospective_citation_group_indexes_20261211.py").write_text(
        "def group_indexes():\n"
        "    from fixture_citation_dependency import value\n"
        "    return value\n"
    )
    git = ["git", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "scripts"], check=True)
    subprocess.run(
        [*git, "-c", "user.name=Test", "-c", "user.email=", "commit", "-qm", "fixture"], check=True
    )
    revision = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    monkeypatch.setattr(adapter, "CITATION_REVISION", revision)
    cached = ModuleType(dependency)
    cached.value = "physical"
    monkeypatch.setitem(sys.modules, dependency, cached)
    (scripts / f"{dependency}.py").write_text("value = 'working tree'\n")
    for _ in range(2):
        with adapter.citation_readers(tmp_path) as readers:
            assert [reader() for reader in readers] == ["archive"] * 3
        assert sys.modules[dependency] is cached
