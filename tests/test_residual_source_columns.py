"""Check membership, selected column projection and identity verification."""

import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize("wrong_row_digest", [False, True])
def test_only_included_provenance_cells_count(tmp_path, monkeypatch, wrong_row_digest):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    checker = importlib.import_module("check_residual_source_columns_20261211")
    header = "subject\tpredicate\tprimary_knowledge_source\t" + "\t".join(checker.COLUMNS) + "\n"
    included = b"private\texample\tinfores:bacdive\t\t\t \t\tnative-source-value\n"
    excluded = b"private\tbiolink:has_attribute\tinfores:bacdive\tX\tX\tX\tX\tX\n"
    release = header.encode() + included + excluded
    path = tmp_path / "edges.tsv"
    path.write_bytes(release)
    test_hash = "0" * 64 if wrong_row_digest else hashlib.sha256(included).hexdigest()
    selected = {1: ("id1", test_hash), 2: ("id2", hashlib.sha256(excluded).hexdigest())}
    monkeypatch.setattr(checker, "EDGES", hashlib.sha256(release).hexdigest())
    monkeypatch.setattr(checker, "CONTROL", 1)
    monkeypatch.setattr(checker, "inputs", lambda root, pilot: ({"example": 1}, 1, selected))
    if wrong_row_digest:
        with pytest.raises(ValueError, match="Physical identity"):
            checker.check(tmp_path, path, False)
        return
    result = checker.check(tmp_path, path, False)
    assert result["observed_originals"] == result["any_provenance_column_populated"] == 1
    assert result["populated_by_column"] == {k: int(k == "source_record") for k in checker.COLUMNS}
    assert b"native-source-value" not in checker.encoded(result)
