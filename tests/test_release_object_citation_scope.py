"""Check original/DOI counting and release identity for the citation scope report."""

import hashlib
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from count_bacdive_release_object_citations import compare, release_rows  # noqa: E402


def test_exact_source_and_object_with_repeated_works_and_unsigned_original(tmp_path):
    release = tmp_path / "release.tsv"
    header = b"subject\tpredicate\tobject\tprimary_knowledge_source\n"
    rows = [
        b"a\tp\tEC:X\tinfores:bacdive\n",
        b"b\tq\tEC:X\tinfores:bacdive\n",
        b"c\tp\tEC:X\tinfores:other\n",
        b"EC:X\tp\tEC:Y\tinfores:bacdive\n",
    ]
    raw = header + b"".join(rows)
    release.write_bytes(raw)
    physical, selected = release_rows(release, hashlib.sha256(raw).hexdigest(), "EC:X", None)
    assert physical == 4
    assert [row[0] for row in selected] == [1, 2]
    pin = selected[0][2]
    with duckdb.connect(":memory:") as db:
        db.execute(
            "CREATE TABLE ordinal_status AS SELECT * FROM (VALUES (1,15),(2,3),(3,1),(4,3)) s(ordinal,status)"
        )
        db.execute(
            "CREATE TABLE field_citations(ordinal INTEGER,row_sha256 VARCHAR,literal_doi VARCHAR,indexed_work VARCHAR,evidence VARCHAR)"
        )
        db.executemany(
            "INSERT INTO field_citations VALUES(1,?,?,?,?)",
            [(pin, "doi-a", "work-a", "field"), (pin, "doi-b", "work-a", "field")],
        )
        result = compare(db, selected, physical)
        assert result["eligible"]["originals"] == 2
        assert result["eligible"]["originals_with_field_doi"] == 1
        assert result["eligible"]["combined_authored"] == 1
        assert result["literal_doi_keys"] == 2
        assert result["indexed_works"] == 1
        db.execute("UPDATE ordinal_status SET status=1 WHERE ordinal IN (1,2)")
        excluded = compare(db, selected, physical)
        assert excluded["selected_physical"] == 2
        assert excluded["eligible"] == dict.fromkeys(result["eligible"], 0)
        assert len(excluded["eligible"]) == 7
        assert excluded["rows"] == []
        db.execute("UPDATE field_citations SET row_sha256='other' WHERE literal_doi='doi-b'")
        with pytest.raises(ValueError, match="signed field citation"):
            compare(db, selected, physical)
