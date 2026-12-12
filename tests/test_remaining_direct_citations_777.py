"""Check citation-owner and saved-pilot boundaries for the frozen 777-case comparison."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))

from check_remaining_direct_citations_777 import numbered, run


def test_numbered_owner_is_separate_from_work_spelling():
    record = {
        "field": {"@ref": 9, "value": "archived"},
        "Reference": [{"@id": 9, "doi/url": "10.1000/Mixed", "pubmed": 123}],
    }
    assert numbered(record, "/11/field/value", "/11/Reference/0", "9", "10.1000/mixed") == (
        "10.1000/Mixed",
        "123",
    )
    with pytest.raises(ValueError, match="owner differs"):
        numbered(record, "/11/field/value", "/11/Reference/0", 7, "10.1000/mixed")
    with pytest.raises(ValueError, match="Owner and item"):
        numbered(record, "/11/field/value", "/12/Reference/0", 9, "10.1000/mixed")


def test_pilot_hash_checked_before_full_sources(tmp_path):
    (tmp_path / "pilot.tsv").write_bytes(b"forged unrelated control")
    with pytest.raises(ValueError, match="Changed evidence: pilot.tsv"):
        run(tmp_path / "unused", tmp_path / "unused_raw", tmp_path, True)
