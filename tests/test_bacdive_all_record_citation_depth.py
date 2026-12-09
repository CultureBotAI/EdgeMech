"""Regressions for role boundaries, missing owners and multiple explicit record links."""

import importlib
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("measure_bacdive_citation_depth_20261209")


def test_normalized_resource_matching_is_anchored(audit):
    assert audit.resource_mask("10.60712/si-id123.1") == 2
    for key in ("10.60712/si-id123.1x", "10.60712/si-id12", audit.LPSN + "x"):
        assert audit.resource_mask(key) == 4


def test_unions_preserve_missing_and_evidence_scope(audit):
    masks = {1: 1, 2: 2, 3: 0, 4: 4}
    assert audit.classify_linked({1, 2, 3}, masks) == ("lpsn_and_straininfo_only", "complete")
    assert audit.classify_linked({1, 4, 5}, masks) == ("at_least_one_other_key", "partially_missing")
    assert audit.classify_linked({3}, masks) == ("no_typed_key", "complete")
    assert audit.classify_linked({5}, masks) == ("no_linked_raw_record", "all_missing")


def test_dedupe_keys_within_roles_and_exclude_nonbibliographic_fields(audit):
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE records(record_index INT,bacdive_id INT);"
        "CREATE TABLE doi_occurrences(record_index INT,role TEXT,normalized_doi TEXT);"
        "INSERT INTO records VALUES(0,10),(1,20);"
    )
    db.executemany("INSERT INTO doi_occurrences VALUES(?,?,?)", [
        (0, "reference_doi", audit.LPSN), (0, "reference_doi", audit.LPSN),
        (0, "bibliography_doi", audit.LPSN), (1, "record_doi", "10.9/example"),
        (1, "text_candidate", "10.8/free"),
    ])
    masks, indices, keys = audit.records(db, {10, 20, 30})
    assert masks == {10: 1, 20: 0}
    assert audit.detail(10, masks, indices, keys)["normalized_doi_keys_by_role"] == {
        "reference_doi": [audit.LPSN], "bibliography_doi": [audit.LPSN],
    }
    assert audit.detail(30, masks, indices, keys)["record_index"] is None
    assert audit.records(db, set())[0] == {}
    db.execute("INSERT INTO records VALUES(2,10)")
    with pytest.raises(ValueError, match="Ambiguous"):
        audit.records(db)
