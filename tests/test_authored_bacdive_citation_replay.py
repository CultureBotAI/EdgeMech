"""Verify the containing directory protects private enrollment and case filenames (#714)."""

import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from replay_authored_bacdive_citations_20261210 import prepare_output_directory  # noqa: E402


def test_create_and_reuse_private_directory(tmp_path):
    output = tmp_path / "new" / "reports"
    prepare_output_directory(output)
    original = output.lstat()
    prepare_output_directory(output)
    assert output.lstat().st_ino == original.st_ino
    assert stat.S_IMODE(original.st_mode) == 0o700


def test_require_private_directory(tmp_path):
    output = tmp_path / "reports"
    output.mkdir()
    output.chmod(0o755)
    with pytest.raises(ValueError, match="private mode-0700"):
        prepare_output_directory(output)
    assert not list(output.iterdir())


def test_require_direct_directory(tmp_path):
    target = tmp_path / "private"
    target.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    alias.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="private mode-0700"):
        prepare_output_directory(alias)
    assert not list(target.iterdir())
