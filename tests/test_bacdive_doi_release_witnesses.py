"""Multiplicity, locator ordering, token positioning and source checks for DOI witnesses, 2026-12-09."""

import importlib
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pyarrow as pa
import pytest
from kg_microbe_curation.identity import occurrence_id


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_doi_release_witnesses_20261209")


def test_witness_priority_is_role_then_ordinal(audit):
    with duckdb.connect() as con:
        con.execute("""CREATE TABLE locators(row_number INTEGER, occurrence_id VARCHAR, locator_role VARCHAR,bacdive_id INTEGER);
                    INSERT INTO locators VALUES (1,'a','object',7),(2,'b','publications',7),(19,'c','subject',7),
                    (9,'d','subject',7),(4,'e','object',9),(8,'f','publications',9),(3,'g','object',10),
                    (5,'h','subject',12),(8,'f','publications',9);
                    CREATE TABLE targets AS SELECT unnest([7,9,10]) bacdive_id""")
        by_id = dict(con.execute(audit.BEST).fetchall())
    assert {key: (val["n"], val["role"]) for key, val in by_id.items()} == {
        7: (9, "subject"),
        9: (8, "publications"),
        10: (3, "object"),
    }


def test_token_index_and_offsets_keep_whitespace_and_duplicate_positions(audit):
    header = ["subject", "object", "publications"]
    token = "https://bacdive.dsmz.de/strain/17"
    line = ("a\tb\tPMID:4|  " + token + " |" + token + "\r\n").encode()
    assert audit.witness_token(line, header, 17, "publications") == (1, token, 9, 9 + len(token))
    with pytest.raises(ValueError):
        audit.witness_token(line, header, 18, "publications")


def test_positive_eligibility_and_occurrence_binding(audit):
    row = b"kgmicrobe.strain:bacdive_17\tA\t\n"
    sha = audit.digest(row)
    oid = occurrence_id(
        manifest_sha256=audit.RELEASE,
        member="merged-kg_edges.tsv",
        member_sha256=audit.MEMBER,
        row_number=1,
        row_sha256=sha,
    )
    table = pa.Table.from_pylist(
        [dict(source_row=row, row_sha256=sha, row_number=1, occurrence_id=oid)]
    )

    def reader(bits):
        return SimpleNamespace(
            ends=[1],
            census={
                "partitions": [{"first_row": 1}],
                "source": {"header": ["subject", "object", "publications"]},
            },
            shard=lambda _: (table, bytes([bits])),
        )

    assert audit.rebind(reader(1), 1, oid, 17, "subject")[-4:] == (
        0,
        "kgmicrobe.strain:bacdive_17",
        0,
        len("kgmicrobe.strain:bacdive_17"),
    )
    with pytest.raises(ValueError):
        audit.rebind(reader(0), 1, oid, 17, "subject")
    with pytest.raises(ValueError):
        audit.rebind(reader(1), 1, "invented", 17, "subject")
    with pytest.raises(ValueError):
        audit.rebind(reader(1), 1, oid, 18, "subject")


def test_typed_mentions_retain_multiplicity_and_owner_id_kind(audit, tmp_path):
    with sqlite3.connect(":memory:") as db:
        db.executescript("""CREATE TABLE records(record_index,bacdive_id);
          CREATE TABLE doi_occurrences(record_index,pointer,role,raw_token,start_char,end_char,normalized_doi,reference_pointer,reference_id);
          CREATE TABLE reference_entries(record_index,pointer,reference_id,raw_reference_id);
          INSERT INTO records VALUES(0,4),(1,5);
          INSERT INTO reference_entries VALUES(0,'/0/Reference/0','77','"77"'),(0,'/0/Reference/1','77','77');
          INSERT INTO doi_occurrences VALUES
          (0,'/0/a','reference_doi','10.1234/ABC',0,11,'10.1234/abc','/0/Reference/0','77'),
          (0,'/0/a','reference_doi','10.1234/ABC',13,24,'10.1234/abc','/0/Reference/0','77'),
          (0,'/0/b','bibliography_doi','10.1234/abc',0,11,'10.1234/abc',NULL,NULL),
          (1,'/1/a','record_doi','10.1234/abc',0,11,'10.1234/abc',NULL,NULL),
          (1,'/1/c','text_candidate','10.1234/abc',0,11,'10.1234/abc',NULL,NULL);""")
        assert audit.record_selection(db, None) == [(0, 4), (1, 5)]
        assert audit.record_selection(db, "10.1234/abc") == [(0, 4)]
        rows = list(audit.source_rows(db, "10.1234/abc"))
        assert [r[6] for r in rows] == [0, 13, 0]
        assert [r[10] for r in rows] == ['"77"', '"77"', None]
        assert rows == list(audit.source_rows(db, None))
        with pytest.raises(ValueError):
            list(audit.rows_with_witness(rows, {}))
        targets = {4: (11, "oid", "sha", "subject", 0, "token", 0, 5)}
        actual = list(audit.rows_with_witness(rows, targets))
        target = tmp_path / "mentions.parquet"
        assert audit.write_parquet(target, audit.MENTIONS, actual) == 3
        assert audit.verify_saved(target, audit.MENTIONS, iter(actual))["role_counts"] == {
            "reference_doi": 2,
            "bibliography_doi": 1,
        }
        with pytest.raises(ValueError):
            audit.verify_saved(target, audit.MENTIONS, iter(actual[:2]))
        replaced = [actual[1], actual[0], actual[2]]
        with pytest.raises(ValueError):
            audit.verify_saved(target, audit.MENTIONS, iter(replaced))
