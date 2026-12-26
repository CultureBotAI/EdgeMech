"""Private receipt inputs and publication in the normal October membership CLI."""

import errno
import importlib
import os
import stat
from pathlib import Path

import pytest


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("verify_october_bacdive_parent_membership_20261209")


def arguments(tmp_path):
    return [
        "--phase",
        "canary",
        "--kg",
        str(tmp_path / "kg"),
        "--proofs",
        str(tmp_path),
        "--output",
        str(tmp_path / "verified.json"),
    ]


@pytest.mark.parametrize("explicit", [False, True])
def test_cli_checks_hash_of_selected_writer_before_expensive_sources(verifier, tmp_path, explicit):
    legacy = tmp_path / "taxonomy-cache-review" / "named-canary.json"
    legacy.parent.mkdir()
    legacy.write_bytes(b"unrecognized legacy result")
    args = arguments(tmp_path)
    selected = legacy
    if explicit:
        selected = tmp_path / "different-name.json"
        selected.write_bytes(b"unrecognized explicit result")
        args.extend(["--writer", str(selected)])
    with pytest.raises(ValueError, match=f"unrecognized {selected.name}"):
        verifier.main(args)
    assert not (tmp_path / "verified.json").exists()


def test_cli_preserves_private_output_across_failure_and_retries(verifier, tmp_path, monkeypatch):
    writer = tmp_path / "chosen.json"
    output = tmp_path / "verified.json"
    args = [*arguments(tmp_path), "--writer", str(writer)]

    def fixture_result(kg, proofs, phase, writer_path):
        assert (kg, proofs, phase, writer_path) == (tmp_path / "kg", tmp_path, "canary", writer)
        return {"verified": True}

    monkeypatch.setattr(verifier, "verify", fixture_result)

    def out_of_space(_):
        raise OSError(errno.ENOSPC, "fixture out of space")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", out_of_space)
        with pytest.raises(OSError, match="out of space"):
            verifier.main(args)
    assert not list(tmp_path.iterdir())

    verifier.main(args)
    expected = b'{\n  "verified": true\n}\n'
    assert output.read_bytes() == expected
    actual = output.stat()
    assert stat.S_IMODE(actual.st_mode) == 0o600
    verifier.main(args)
    assert output.stat().st_ino == actual.st_ino
    assert output.read_bytes() == expected

    output.chmod(0o640)
    with pytest.raises(ValueError, match="private"):
        verifier.main(args)
    assert output.read_bytes() == expected
    output.chmod(0o600)
    output.write_bytes(b"other receipt")
    with pytest.raises(ValueError, match="differs"):
        verifier.main(args)
    assert output.read_bytes() == b"other receipt"
