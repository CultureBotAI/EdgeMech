"""Synthetic evidence-copy regressions for EdgeMech issue 1894, 2026-12-28."""

import hashlib
import importlib
import json
import os
import subprocess
from pathlib import Path

import pytest

PAYLOAD = b"private review fixture"
SHA = hashlib.sha256(PAYLOAD).hexdigest()


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    helper = importlib.import_module("copy_literature_evidence")
    base = tmp_path.resolve()
    source = base / "library/objects/sha256" / SHA[:2] / SHA
    source.parent.mkdir(parents=True)
    source.write_bytes(PAYLOAD)
    out = base / "review.xml"
    response = dict(status="ok", operation="get", local_path=str(source), object_sha256=SHA)
    calls = []

    def client(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(
            argv, 0, stdout=json.dumps(response).encode(), stderr=b""
        )

    monkeypatch.setattr(helper.subprocess, "run", client)

    def copy():
        return helper.export("pmid:123", "fulltext", SHA, out)

    return copy, source, out, response, calls


def test_verified_offline_copy_has_its_own_inode(evidence):
    copy, source, out, _, calls = evidence
    original = source.stat()
    receipt = copy()
    assert calls == [
        [
            str(Path.home() / ".local/bin/literature"),
            "get",
            "--local-only",
            "--id",
            "pmid:123",
            "--kind",
            "fulltext",
            "--sha256",
            SHA,
        ]
    ]
    assert receipt["object_sha256"] == SHA
    assert receipt["size_bytes"] == len(PAYLOAD)
    assert os.path.samestat(original, source.stat())
    assert source.stat().st_nlink == out.stat().st_nlink == 1
    assert not out.samefile(source)
    assert out.stat().st_mode & 0o777 == 0o600
    assert out.read_bytes() == source.read_bytes() == PAYLOAD
    out.write_bytes(b"review annotation")
    assert source.read_bytes() == PAYLOAD


@pytest.mark.parametrize("case", ["file", "symlink", "dangling", "hardlink"])
def test_never_replace_a_destination(evidence, case):
    copy, source, out, _, _ = evidence
    target = out.with_name("existing")
    target.write_bytes(b"keep")
    if case == "file":
        out.write_bytes(b"keep")
    elif case == "hardlink":
        os.link(target, out)
    else:
        out.symlink_to(source if case == "symlink" else out.with_name("absent"))
    original = out.lstat()
    with pytest.raises((FileExistsError, ValueError)):
        copy()
    assert os.path.samestat(original, out.lstat())
    assert target.read_bytes() == b"keep"
    assert source.read_bytes() == PAYLOAD


@pytest.mark.parametrize("case", ["digest", "status", "corrupt", "linked", "symlink", "lookup"])
def test_bad_source_or_lookup_does_not_publish(evidence, case, monkeypatch):
    copy, source, out, response, _ = evidence
    if case == "digest":
        response["object_sha256"] = "c" * 64
    elif case == "status":
        response["status"] = "pending"
    elif case == "corrupt":
        source.write_bytes(b"x" * len(PAYLOAD))
    elif case == "linked":
        os.link(source, source.with_name("link"))
    elif case == "symlink":
        alias = source.with_name("link")
        alias.symlink_to(source)
        response["local_path"] = str(alias)
    else:
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 3))
    with pytest.raises((OSError, ValueError)):
        copy()
    assert not os.path.lexists(out)


def test_corruption_in_staging_does_not_publish(evidence, monkeypatch):
    copy, source, out, _, _ = evidence
    monkeypatch.setattr("shutil.copyfileobj", lambda src, dst: dst.write(b"x" * len(PAYLOAD)))
    with pytest.raises(ValueError):
        copy()
    assert source.read_bytes() == PAYLOAD
    assert not out.exists()


def test_writer_creating_destination_during_copy_wins(evidence, monkeypatch):
    copy, source, out, _, _ = evidence

    def simultaneous_write(src, dst):
        dst.write(src.read())
        out.write_bytes(b"other reviewer")

    monkeypatch.setattr("shutil.copyfileobj", simultaneous_write)
    with pytest.raises(FileExistsError):
        copy()
    assert out.read_bytes() == b"other reviewer"
    assert source.stat().st_nlink == 1
    assert source.read_bytes() == PAYLOAD


def test_refuse_destination_in_library(evidence):
    _, source, _, _, _ = evidence
    helper = importlib.import_module("copy_literature_evidence")
    out = source.parents[3] / "review.xml"
    with pytest.raises(ValueError, match="outside the library"):
        helper.export("pmid:123", "fulltext", SHA, out)
    assert not out.exists()
