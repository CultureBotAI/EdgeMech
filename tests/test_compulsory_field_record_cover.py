"""Check physical witness counting and conflicting native routes for the 2026-12-13 audit."""

import gzip
import hashlib
import importlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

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


def test_multiple_deposit_record_candidates_are_retained(audit, tmp_path):
    deposit = tmp_path / "deposit.sqlite"
    with closing(sqlite3.connect(deposit)) as conn:
        conn.executescript("""
            CREATE TABLE originals(ordinal,occurrence_id,row_sha256);
            INSERT INTO originals VALUES(7,'occ7','hash7');
            CREATE TABLE deposit_fields(ordinal,doi,witnesses,qualified);
        """)
        fields = [
            {"bacdive_id": 10, "doi_pointer": "/1/Reference/1/doi", "qualified": True},
            {"bacdive_id": 11, "doi_pointer": "/2/Reference/1/doi", "qualified": True},
        ]
        conn.execute("INSERT INTO deposit_fields VALUES(7,'article',?,1)", (json.dumps(fields),))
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
        conn.executescript("""
            CREATE TABLE lookup(ordinal,doi,family,sole_or_all);
            INSERT INTO lookup VALUES(7,'article','collection field',1);
        """)
    numbered = {("/1/Reference/1/doi", "article"): 10, ("/2/Reference/1/doi", "article"): 11}
    ids = {7: ("occ7", "hash7")}
    assert audit.extra_field_routes(db, tmp_path, {7: {"article"}}, ids, numbered) == {7: {10, 11}}
    numbered["/1/Reference/1/doi", "article"] = 99
    with pytest.raises(ValueError, match="numbered record mismatch"):
        audit.extra_field_routes(db, tmp_path, {7: {"article"}}, ids, numbered)
