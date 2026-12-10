"""Regression tests for the roster-only, locally read-only Zotero metadata check."""

import hashlib
import importlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_bacdive_zotero_holdings_20261210")


@pytest.fixture
def zotero(tmp_path):
    database = tmp_path / "zotero.sqlite"
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
            CREATE TABLE items(itemID INTEGER PRIMARY KEY);
            CREATE TABLE fields(fieldID INTEGER PRIMARY KEY, fieldName TEXT);
            CREATE TABLE itemData(itemID INTEGER, fieldID INTEGER, valueID INTEGER);
            CREATE TABLE itemDataValues(valueID INTEGER PRIMARY KEY, value TEXT);
            CREATE TABLE deletedItems(itemID INTEGER PRIMARY KEY);
            CREATE TABLE itemAttachments(
                itemID INTEGER PRIMARY KEY, parentItemID INTEGER, linkMode INTEGER, path TEXT, contentType TEXT
            );
            INSERT INTO fields VALUES (1,'DOI'),(2,'title'),(3,'abstractNote');
            INSERT INTO items VALUES (1),(2),(3),(4),(5),(6),(7),(8),(9);
            INSERT INTO itemDataValues VALUES
                (1,' HTTPS://DOI.ORG/10.5555/EXACT '),(2,'doi: 10.5555/exact'),
                (3,'10.5555/other'),(4,'10.5555/exact extra'),(5,'10.5555/exact'),
                (6,'10.5555/shorter.'),(7,'10.5555/doi-in-title'),
                (8,'10.5555/doi-in-abstract'), (9,'10.5555/exact-and-longer');
            INSERT INTO itemData VALUES
                (1,1,1),(2,1,2),(3,1,3),(4,1,4),(5,1,5),(6,1,6),(7,2,7),(8,3,8),(9,1,9);
            INSERT INTO itemAttachments VALUES
                (10,1,0,'storage:one.pdf','application/pdf'),
                (11,2,1,'storage:two.PDF',NULL),
                (12,1,2,'/outside/three.pdf','application/pdf'),
                (13,1,0,'storage:deleted.pdf','application/pdf'),
                (14,5,0,'storage:deleted-parent.pdf','application/pdf'),
                (15,3,0,'storage:other.pdf','application/pdf'),
                (16,1,0,'storage:page.html','text/html');
            INSERT INTO deletedItems VALUES (5),(13);
        """)
    return database


def test_matches_only_complete_doi_fields_and_active_stored_pdf_metadata(zotero, audit):
    before = zotero.read_bytes()
    captured, _ = audit.lookup(
        zotero,
        ["10.5555/exact", "10.5555/shorter", "10.5555/doi-in-title", "10.5555/doi-in-abstract"],
    )
    assert captured == {"10.5555/exact": {"active_items": 2, "stored_pdf_attachment_candidates": 2}}
    assert zotero.read_bytes() == before
    assert list(zotero.parent.iterdir()) == [zotero]


@pytest.mark.parametrize("suffix", ["-wal", "-journal"])
def test_refuses_unsettled_sqlite_source_before_reading(zotero, audit, suffix):
    zotero.with_name(zotero.name + suffix).touch()
    with pytest.raises(ValueError, match="quiescent"):
        audit.lookup(zotero, ["10.5555/exact"])


def test_rejects_substituted_roster(tmp_path, audit):
    roster = tmp_path / "other.gz"
    roster.write_bytes(b"other input")
    assert hashlib.sha256(roster.read_bytes()).hexdigest() != audit.ROSTER_GZIP
    with pytest.raises(ValueError, match="roster gzip"):
        audit.roster_keys(roster)
