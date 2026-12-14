"""The fixture replay consumes Git source bytes even when the caller's worktree is dirty (#386)."""

import hashlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verify_historical_fixture_20261209 as source


def test_dirty_test_and_untracked_conftest_do_not_enter_reproduction(tmp_path, monkeypatch):
    repo = tmp_path / "git"
    repo.mkdir()
    script = (f"def {source.TEST_NAME}(tmp_path):\n"
              "    (tmp_path / 'input.json').write_bytes(b'original input')\n"
              "    (tmp_path / 'packet.json').write_bytes(b'original packet')\n").encode()
    for name, content in {source.TEST: script, "pyproject.toml": b"", "scripts/adhoc/entry.py": b"",
                          "src/edgemech/__init__.py": b"", "conf/example": b""}.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@invalid", "-c",
                    "commit.gpgsign=false", "commit", "-qm", "Fixture producer"], cwd=repo, check=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    monkeypatch.setattr(source, "HISTORICAL", commit)
    monkeypatch.setattr(source, "DISCOVERY", commit)
    monkeypatch.setattr(source, "SOURCE", {source.TEST: hashlib.sha256(script).hexdigest()})
    (repo / source.TEST).write_text("raise RuntimeError('uncommitted test executed')")
    (repo / "tests/conftest.py").write_text("raise RuntimeError('untracked fixture executed')")
    source.archived_fixture(repo, {"input.json": b"original input", "packet.json": b"original packet"})
