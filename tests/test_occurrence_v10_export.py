"""Staged SQL exports protect existing reports on retries and failures."""

import hashlib
import os
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from export_occurrence_v10_items_20261212 import OUTPUT, export, install_verified

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"


@pytest.mark.parametrize("phase", ["prepare", "verify"])
def test_sql_needs_a_staging_directory(phase, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    sql = (SCRIPTS / f"{phase}_occurrence_v10_items_20261212.sql").read_text()
    with duckdb.connect(":memory:") as db:
        with pytest.raises(duckdb.InvalidInputException, match="to stage the outputs"):
            db.execute(sql)
    assert not list(tmp_path.iterdir())


def test_redirected_output_directory_is_rejected_before_staging(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "elsewhere"
    target.mkdir()
    OUTPUT.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="output directory"):
        export("prepare")
    assert OUTPUT.is_symlink() and not list(target.iterdir())


@pytest.fixture
def staged(tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    pins = {}
    for name in ("a.tsv", "b.tsv"):
        data = name.encode()
        (stage / name).write_bytes(data)
        pins[name] = hashlib.sha256(data).hexdigest()
    return stage, tmp_path, pins


def test_complete_export_and_identical_retry(staged):
    stage, out, pins = staged
    # Match a pre-existing export from the original standalone SQL helper.
    (out / "a.tsv").write_bytes(b"a.tsv")
    (out / "a.tsv").chmod(0o600)
    before = (out / "a.tsv").stat()
    install_verified(stage, out, pins)
    assert (out / "a.tsv").stat().st_ino == before.st_ino
    assert (out / "a.tsv").stat().st_mtime_ns == before.st_mtime_ns
    assert (out / "b.tsv").read_bytes() == b"b.tsv"
    assert (out / "b.tsv").stat().st_mode & 0o777 == 0o600
    observed = [(out / name).stat() for name in pins]
    install_verified(stage, out, pins)
    for name, old in zip(pins, observed, strict=True):
        current = (out / name).stat()
        assert os.path.samestat(current, old) and current.st_mtime_ns == old.st_mtime_ns


@pytest.mark.parametrize("failure", ["bad_digest", "missing_stage", "existing_conflict"])
def test_late_failure_publishes_nothing(staged, failure):
    stage, out, pins = staged
    if failure == "bad_digest":
        (stage / "b.tsv").write_bytes(b"unverified")
    elif failure == "missing_stage":
        (stage / "b.tsv").unlink()
    else:
        (out / "b.tsv").write_bytes(b"published")
        (out / "b.tsv").chmod(0o600)
    with pytest.raises(ValueError):
        install_verified(stage, out, pins)
    assert not (out / "a.tsv").exists()
    if failure == "existing_conflict":
        assert (out / "b.tsv").read_bytes() == b"published"
    else:
        assert not (out / "b.tsv").exists()


def test_identical_overly_permissive_output_stops_preflight(staged):
    stage, out, pins = staged
    existing = out / "b.tsv"
    existing.write_bytes(b"b.tsv")
    existing.chmod(0o644)
    before = existing.stat()
    with pytest.raises(ValueError, match="private mode 0600"):
        install_verified(stage, out, pins)
    assert not (out / "a.tsv").exists()
    after = existing.stat()
    assert os.path.samestat(after, before) and after.st_mtime_ns == before.st_mtime_ns
    assert after.st_mode == before.st_mode and existing.read_bytes() == b"b.tsv"


def test_partial_install_rolls_back_new_link(staged, monkeypatch):
    stage, out, pins = staged
    link = os.link

    def fail_last(source, target):
        if target.name == "b.tsv":
            raise OSError("forced second link error")
        link(source, target)

    monkeypatch.setattr(os, "link", fail_last)
    with pytest.raises(OSError, match="second link error"):
        install_verified(stage, out, pins)
    assert all(not (out / name).exists() for name in pins)
