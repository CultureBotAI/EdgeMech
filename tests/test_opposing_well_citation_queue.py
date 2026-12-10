"""Check exact panel ownership and private publication for the #569 queue."""

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import queue_opposing_well_citations_20261210 as queue  # noqa: E402


def fixture():
    record = {
        "General": {"BacDive-ID": 7},
        "Physiology and metabolism": {"API zym": {"@ref": [1, 2, 3]}},
        "Reference": [
            {"@id": 1, "doi/url": "10.1000/abc", "pubmed": 87},
            {"@id": 2, "doi/url": "https://example.org/source"},
            {"@id": 2, "doi/url": "10.1000/duplicate"},
            {"@id": 4, "doi/url": "10.1000/elsewhere"},
        ],
        "External links": {"literature": [{"DOI": "10.1000/elsewhere", "Pubmed-ID": 42}]},
    }
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE records(record_index, bacdive_id); INSERT INTO records VALUES(0,7); "
        "CREATE TABLE doi_occurrences(record_index,pointer,role,raw_token,start_char,end_char,"
        "normalized_doi,reference_pointer,reference_id);"
    )
    for i in (0, 2, 3):
        obj = record["Reference"][i]
        key = obj["doi/url"]
        ptr = f"/0/Reference/{i}"
        db.execute(
            "INSERT INTO doi_occurrences VALUES(?,?,?,?,?,?,?,?,?)",
            (0, ptr + "/doi~1url", "reference_doi", key, 0, len(key), key, ptr, str(obj["@id"])),
        )
    key = "10.1000/elsewhere"
    db.execute(
        "INSERT INTO doi_occurrences VALUES(?,?,?,?,?,?,?,?,?)",
        (
            0,
            "/0/External links/literature/0/DOI",
            "bibliography_doi",
            key,
            0,
            len(key),
            key,
            None,
            None,
        ),
    )
    return db, record


def test_panel_parent_can_be_unique_ambiguous_or_missing():
    db, record = fixture()
    result = queue.project_record(db, 0, record)
    direct, ambiguous, missing = result["panel_references"]
    assert [direct["status"], ambiguous["status"], missing["status"]] == [
        "unique",
        "ambiguous",
        "unresolved",
    ]
    assert len(ambiguous["candidates"]) == 2
    summary = queue.summarize([result])
    assert summary["acquisition_distinct_keys"] == 3
    assert summary["acquisition_mentions"] == 4
    assert summary["direct_reference_distinct_doi_keys"] == 1
    assert summary["direct_reference_distinct_pmids"] == 1
    assert summary["direct_identifier_combinations_by_record"] == {"doi+pmid": 1}
    assert result["record_doi_mentions"][0]["same_item_pmids"][0]["pmid"] == "42"


def test_raw_span_and_duplicate_record_rejected():
    db, record = fixture()
    record["Reference"][0]["doi/url"] = "different"
    with pytest.raises(ValueError, match="span"):
        queue.project_record(db, 0, record)
    db.execute("INSERT INTO records VALUES(4,7)")
    with pytest.raises(ValueError, match="unique catalog"):
        queue.project_record(db, 0, record)


def test_publication_is_private_and_never_replaces_preexisting(tmp_path):
    target = tmp_path / "queue.gz"
    queue.publish(target, b"frozen")
    assert target.read_bytes() == b"frozen" and target.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        queue.publish(target, b"other")
    assert target.read_bytes() == b"frozen"


def test_permission_change_after_content_read_rejects_same_inode(tmp_path, monkeypatch):
    target = tmp_path / "queue.gz"
    original = Path.lstat

    def loosen_at_final_check(path):
        if path == target:
            path.chmod(0o640)
        return original(path)

    monkeypatch.setattr(Path, "lstat", loosen_at_final_check)
    with pytest.raises(ValueError, match="private mode changed"):
        queue.publish(target, b"frozen")
    assert target.stat().st_mode & 0o777 == 0o640
