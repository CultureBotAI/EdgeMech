"""Check physical witness counting and conflicting native routes for the 2026-12-13 audit."""

import gzip
import hashlib
import importlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import duckdb
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("count_compulsory_field_record_cover_20261213")


def test_multiple_compulsory_witnesses_cover_one_record_once(audit):
    needed = {10: (3, "occ3", "sha3"), 20: (5, "occ5", "sha5")}
    routes = {1: (10, {"numbered"}), 2: (10, {"bridge"}), 5: (20, {"bridge"})}
    choices, extras = audit.plan_records(needed, {1, 2, 4}, routes)
    assert choices == [(10, "compulsory", 1), (20, "additional", 5)]
    assert extras == {5}


def test_unproven_fallback_and_conflicting_sources(audit):
    with pytest.raises(ValueError, match="Fallback"):
        audit.plan_records({10: (5, "occ5", "sha5")}, {1}, {})
    routes = {}
    audit.put(routes, 1, 10, "ranked")
    audit.put(routes, 1, 10, "bridge")
    assert routes[1] == (10, {"ranked", "bridge"})
    with pytest.raises(ValueError, match="Conflicting"):
        audit.put(routes, 1, 11, "numbered")


def make_deposit_sources(tmp_path, pairs):
    deposit = tmp_path / "deposit.sqlite"
    with closing(sqlite3.connect(deposit)) as conn:
        conn.executescript("""
            CREATE TABLE originals(ordinal,occurrence_id,row_sha256);
            INSERT INTO originals VALUES(7,'occ7','hash7');
            CREATE TABLE deposit_fields(ordinal,doi,witnesses,qualified);
        """)
        conn.executemany(
            "INSERT INTO deposit_fields VALUES(7,?,?,1)",
            [(doi, json.dumps(fields)) for doi, fields in pairs],
        )
        conn.commit()
    traits = tmp_path / "traits.json.gz"
    with gzip.open(traits, "wt") as stream:
        json.dump({"field_originals": [], "field_links": []}, stream)
    db = tmp_path / "maps.sqlite"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE sources(family,path_under_evidence_root,sha256)")
        for family, path in (("collection field", deposit), ("BactoTraits field", traits)):
            conn.execute(
                "INSERT INTO sources VALUES(?,?,?)",
                (family, path.name, hashlib.sha256(path.read_bytes()).hexdigest()),
            )
        conn.execute("CREATE TABLE lookup(ordinal,doi,family,sole_or_all)")
        conn.executemany(
            "INSERT INTO lookup VALUES(7,?,'collection field',1)", [(doi,) for doi, _ in pairs]
        )
        conn.commit()
    return db


def test_multiple_deposit_record_candidates_are_retained(audit, tmp_path):
    fields = [
        {"bacdive_id": 10, "doi_pointer": "/1/Reference/1/doi", "qualified": True},
        {"bacdive_id": 11, "doi_pointer": "/2/Reference/1/doi", "qualified": True},
    ]
    db = make_deposit_sources(tmp_path, [("article", fields)])
    numbered = {("/1/Reference/1/doi", "article"): 10, ("/2/Reference/1/doi", "article"): 11}
    ids = {7: ("occ7", "hash7")}
    assert audit.extra_field_routes(db, tmp_path, {7: {"article"}}, ids, numbered) == {7: {10, 11}}
    numbered["/1/Reference/1/doi", "article"] = 99
    with pytest.raises(ValueError, match="numbered record mismatch"):
        audit.extra_field_routes(db, tmp_path, {7: {"article"}}, ids, numbered)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("malformed", [[], [{"qualified": "false"}]])
def test_qualification_checked_for_each_pair_in_either_order(audit, tmp_path, reverse, malformed):
    good = [{"bacdive_id": 10, "doi_pointer": "/1/Reference/1/doi", "qualified": True}]
    pairs = [("articleA", good), ("articleB", malformed)]
    db = make_deposit_sources(tmp_path, list(reversed(pairs)) if reverse else pairs)
    with pytest.raises(ValueError, match="deposit (source )?witness"):
        audit.extra_field_routes(
            db,
            tmp_path,
            {7: {"articleA", "articleB"}},
            {7: ("occ7", "hash7")},
            {("/1/Reference/1/doi", "articleA"): 10},
        )


@pytest.mark.parametrize(
    ("second_digest", "second_doi", "valid"),
    [
        ("sha2", "B", True),
        ("wrong", "B", False),
        ("sha2", "wrong", False),
    ],
)
def test_reloaded_field_set_includes_unselected_physical_identity(
    tmp_path, monkeypatch, second_digest, second_doi, valid
):
    script = Path(__file__).parents[1] / "scripts/adhoc/verify_compulsory_record_plan_20261213.sql"
    monkeypatch.chdir(tmp_path)
    with gzip.open("compulsory.tsv.gz", "wt") as stream:
        stream.write("ordinal\toccurrence_id\trow_sha256\tstrict_dois\tbacdive_id\n")
        stream.write(f"1\tocc1\tsha1\tA\t10\n2\tocc2\t{second_digest}\t{second_doi}\t10\n")
    Path("records.tsv").write_text(
        "bacdive_id\trole\tordinal\toccurrence_id\trow_sha256\n10\tcompulsory\t1\tocc1\tsha1\n"
    )
    Path("summary.json").write_text(
        json.dumps(
            {
                "only_ordinal": None,
                "selected_compulsory_originals": 2,
                "extra_originals_for_unreached_records": 0,
                "missing_records_with_compulsory_witness": 1,
                "constructive_originals": 2,
            }
        )
    )
    with duckdb.connect() as conn:
        conn.execute(
            "CREATE VIEW qualified(ordinal,occurrence_id,row_sha256,doi) AS "
            "VALUES(1,'occ1','sha1','A'),(2,'occ2','sha2','B')"
        )
        conn.execute(
            "CREATE VIEW ledger(ordinal,occurrence_id,row_sha256) AS VALUES(3,'occ3','sha3')"
        )
        conn.execute(
            "CREATE VIEW native(bacdive_id,route,representative_ordinal,occurrence_id,row_sha256) "
            "AS VALUES(10,'planned_field_record',1,'occ1','sha1')"
        )
        if valid:
            assert conn.execute(script.read_text()).fetchone()[-1] == "verified"
        else:
            with pytest.raises(duckdb.Error, match="readback"):
                conn.execute(script.read_text()).fetchall()
