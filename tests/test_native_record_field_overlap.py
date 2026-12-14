import hashlib
import importlib
from pathlib import Path

import duckdb
import pytest


def test_consumed_snapshot_survives_atomic_source_replacement(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("measure_native_record_field_overlap")
    source = tmp_path / "records.tsv"
    source.write_bytes(b"first version\n")
    pin = hashlib.sha256(source.read_bytes()).hexdigest()
    monkeypatch.setattr(reader, "PINS", {"fields": (source.name, pin)})
    scratch = tmp_path / "private"
    scratch.mkdir()
    paths = reader.snapshot_inputs(tmp_path, scratch)
    replacement = tmp_path / "version2"
    replacement.write_bytes(b"next version\n")
    replacement.replace(source)
    assert paths["fields"].read_bytes() == b"first version\n"
    another = tmp_path / "second"
    another.mkdir()
    with pytest.raises(ValueError, match="Input digest mismatch"):
        reader.snapshot_inputs(tmp_path, another)


def test_numbered_and_bibliography_roles_combine_across_article_aliases():
    sql = (
        Path(__file__).resolve().parents[1]
        / "scripts/adhoc/measure_native_record_field_overlap.sql"
    )
    with duckdb.connect() as db:
        db.execute("""
            CREATE TABLE keys_in(doi VARCHAR,article VARCHAR);
            INSERT INTO keys_in VALUES ('a','article'),('b','article'),('c','c'),('d','d');
            CREATE TABLE links_in(doi VARCHAR,record INTEGER,numbered INTEGER,bib INTEGER);
            INSERT INTO links_in VALUES ('a',10,1,0),('b',10,0,1);
            CREATE TABLE retained(ordinal INTEGER,record INTEGER,status INTEGER);
            INSERT INTO retained VALUES (1,10,15),(2,10,3);
            CREATE TABLE fields(ordinal INTEGER,doi VARCHAR,status INTEGER);
            INSERT INTO fields VALUES (1,'a',15),(3,'c',3);
        """)
        db.execute(sql.read_text())
        assert db.execute("""
            SELECT numbered_only,bibliography_only,both_roles,field_and_context,context_only,field_only
            FROM result WHERE unit='indexed' AND work='article' AND scope='eligible'
        """).fetchone() == (0, 0, 2, 1, 1, 0)
        assert db.execute("""
            SELECT work,numbered_only,bibliography_only,both_roles,field_and_context
            FROM result WHERE unit='literal' AND scope='combined' AND work IN ('a','b') ORDER BY work
        """).fetchall() == [("a", 1, 0, 0, 1), ("b", 0, 1, 0, 0)]
        assert db.execute("""
            SELECT work,record_context,qualified_field,field_only FROM result
            WHERE scope='eligible' AND unit='literal' AND work IN ('c','d') ORDER BY work
        """).fetchall() == [("c", 0, 1, 1), ("d", 0, 0, 0)]
