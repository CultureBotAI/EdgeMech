"""Verify exact historical row bindings against raw release bytes."""

import hashlib
import importlib
from pathlib import Path

import pytest


def test_member_binds_row_index_and_source_bytes(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    helper = importlib.import_module("verify_historical_quote_release_20261209")
    header = b"subject\tpredicate\tobject\treference\n"
    rows = [b"a\trelated\tb\tfirst\n", b"a\trelated\tb\tsecond\n"]
    member = tmp_path / "member.tsv"
    member.write_bytes(header + b"".join(rows))
    digest = hashlib.sha256(member.read_bytes()).hexdigest()
    helper.check_member(member, {2: rows[1]}, digest, 2, header)
    with pytest.raises(ValueError, match="Different release bytes"):
        helper.check_member(member, {1: rows[1]}, digest, 2, header)
    with pytest.raises(ValueError, match="SHA or row count"):
        helper.check_member(member, {2: rows[1]}, "0" * 64, 2, header)
    with pytest.raises(ValueError, match="locator missing"):
        helper.check_member(member, {3: rows[1]}, digest, 2, header)
