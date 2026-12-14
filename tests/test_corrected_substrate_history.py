"""Synthetic boundaries for the #224 finite, release-bound historical correction audit."""

import importlib
import os
from pathlib import Path

import pytest


@pytest.fixture
def trace(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("trace_bacdive_corrected_enzyme_substrates_20261209")


def test_record_digest_authenticates_unselected_tail_and_preserves_row_bytes(tmp_path, trace):
    path = tmp_path / "member.tsv"
    raw = b"x\ty\r\none\t\r\ntwo\tnext\r\n"
    path.write_bytes(raw)
    member = trace.Pinned(path, trace.digest(raw))
    first, second = member.rows_at(2, 1)
    assert first == ({"x": "two", "y": "next"}, trace.digest(b"two\tnext\r\n"))
    assert second == ({"x": "one", "y": ""}, trace.digest(b"one\t\r\n"))
    path.write_bytes(raw.replace(b"next", b"else"))
    with pytest.raises(ValueError):
        member.rows_at(1)


def test_parent_paths_are_absent_from_receipt_roles(tmp_path, trace):
    kg = tmp_path / "checkout"
    archive = kg / "saved"
    private = tmp_path / "private"
    source = private / "papers"
    inputs = trace.Inputs(kg, archive, private, source)
    roles = {}
    for root in (kg, archive, private, source):
        inputs.asset(root / "member.json", "a" * 64, roles)
    assert set(roles) == {
        "kg/member.json",
        "archive/member.json",
        "evidence/member.json",
        "science/member.json",
    }


def test_correction_must_have_one_complete_owned_row(trace):
    assert trace.one([{"record": 5}]) == {"record": 5}
    for candidates in ([], [{"record": 5}, {"record": 5}]):
        with pytest.raises(ValueError, match="exactly one"):
            trace.one(candidates)


def test_private_publication_checks_bytes_permissions_and_symlinks(tmp_path, trace):
    path = tmp_path / "receipt.json"
    trace.save(path, {"example": 1})
    assert path.stat().st_mode & 0o777 == 0o600
    trace.save(path, {"example": 1})
    with pytest.raises(ValueError):
        trace.save(path, {"example": 2})
    os.chmod(path, 0o644)
    with pytest.raises(ValueError):
        trace.save(path, {"example": 1})
    assert path.stat().st_mode & 0o777 == 0o644
    link = tmp_path / "symlink"
    link.symlink_to(path)
    with pytest.raises(OSError):
        trace.save(link, {"example": 1})


def test_output_failure_cannot_leave_a_partial_destination(tmp_path, trace, monkeypatch):
    def failure(*args):
        raise OSError("unavailable")

    monkeypatch.setattr(trace.os, "link", failure)
    with pytest.raises(OSError, match="unavailable"):
        trace.save(tmp_path / "receipt.json", {"example": 1})
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["original", "portable", "historical"])
def test_both_generations_reject_unpinned_case_bytes(tmp_path, trace, kind):
    summary = importlib.import_module("summarize_bacdive_corrected_enzyme_history_20261209")
    path = tmp_path / "case.json"
    path.write_bytes(b'{"sample":"dummy"}')
    with pytest.raises(ValueError):
        summary.summarize([path, path], kind)


def test_normal_cli_historical_control_needs_no_scientific_input(trace, tmp_path, monkeypatch):
    def history(ordinal, inputs):
        assert ordinal == 7526
        assert inputs.scientific is None
        sources = {}
        inputs.asset(inputs.evidence / "past.json", "a" * 64, sources)
        return {"ordinal": ordinal, "sources": list(sources)}

    monkeypatch.setattr(trace, "historical", history)
    monkeypatch.setattr(trace, "scientific", lambda *_: pytest.fail("post-cutoff source opened"))
    output = tmp_path / "history.json"
    trace.main(
        [
            "7526",
            str(output),
            "--kg",
            str(tmp_path / "kg"),
            "--archive",
            str(tmp_path / "archive"),
            "--evidence",
            str(tmp_path / "evidence"),
        ]
    )
    assert trace.json.loads(output.read_bytes()) == {
        "ordinal": 7526,
        "sources": ["evidence/past.json"],
    }
