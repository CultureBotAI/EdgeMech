"""Accession boundary regressions for the 2026-12-09 nomenclature trace."""

import hashlib
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from check_bacdive140893_name_candidate_20261209 import (  # noqa: E402
    checked_candidate,
    persist_or_verify,
)
from trace_kacc16954_designations_20261209 import find_names  # noqa: E402


def test_designations_and_accessions_remain_distinct():
    sample = b"5GH218-14; 5GH18-14T; 5gh22-11; kgmicrobe.strain:KACC-16954; JCM 30862"
    assert find_names(sample) == {"suspect", "type_sentence", "abstract_opening", "kacc", "jcm"}


def test_names_have_identifier_boundaries():
    assert find_names(b"KACC169540 15GH218-14 5GH18-14TTY JCM308629") == set()


def test_candidate_preserves_other_field_bytes_and_line_ending():
    cols = ["id", "name", "description"]
    old = b"kgmicrobe.strain:bacdive_140893\t5GH218-14\tverbatim 5GH218-14\r\n"
    new = b"kgmicrobe.strain:bacdive_140893\t5GH18-14\tverbatim 5GH218-14\r\n"
    spec = {"field": "name", "old_value": "5GH218-14", "candidate_value": "5GH18-14",
            "source_row_sha256_including_lf": hashlib.sha256(old).hexdigest(),
            "candidate_row_sha256_including_lf": hashlib.sha256(new).hexdigest()}
    assert checked_candidate(old, cols, spec) == new
    with pytest.raises(ValueError, match="source row bytes"):
        checked_candidate(old.replace(b"verbatim", b"stale"), cols, spec)


def test_interrupted_staging_and_identical_retry(tmp_path, monkeypatch):
    output = tmp_path / "row.tsv"
    expected = b"complete row\n"

    def no_space(fd):
        raise OSError("simulated failure flushing staged row")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", no_space)
        with pytest.raises(OSError, match="failure flushing"):
            persist_or_verify("write", output, expected)
    assert list(tmp_path.iterdir()) == []
    assert persist_or_verify("write", output, expected) == expected
    inode = output.stat().st_ino
    assert persist_or_verify("write", output, expected) == expected
    assert output.stat().st_ino == inode
    assert (output.stat().st_mode & 0o777) == 0o600


def test_competing_conflicting_writer_is_preserved(tmp_path, monkeypatch):
    output = tmp_path / "row.tsv"
    real_link = os.link

    def competing_link(source, target):
        output.write_bytes(b"other complete row\n")
        return real_link(source, target)

    monkeypatch.setattr(os, "link", competing_link)
    with pytest.raises(ValueError, match="Existing output differs"):
        persist_or_verify("write", output, b"candidate\n")
    assert output.read_bytes() == b"other complete row\n"
    assert list(tmp_path.iterdir()) == [output]


def test_identical_symlink_is_rejected(tmp_path):
    target = tmp_path / "target"
    target.write_bytes(b"candidate\n")
    output = tmp_path / "link"
    output.symlink_to(target)
    for mode in ("write", "verify"):
        with pytest.raises(ValueError):
            persist_or_verify(mode, output, b"candidate\n")
    assert output.is_symlink() and target.read_bytes() == b"candidate\n"
