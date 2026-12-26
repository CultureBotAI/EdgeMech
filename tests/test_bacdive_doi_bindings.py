"""Check record and field specificity when attaching BacDive DOI locators."""

import hashlib
import importlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


def test_binding_distinguishes_field_name_and_record_context(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    writer = importlib.import_module("catalog_bacdive_dois_20261209")
    binder = importlib.import_module("bind_bacdive_doi_leads_20261209")
    source = {"General": {"BacDive-ID": 8, "doi": "10.1000/record"},
              "Reference": [{"@id": n, "doi/url": "10.1000/paper"} for n in (1, 2, 3)]}
    sidecar = {"records": [{"pointer": "/7", "bacdive_id": 8, "doi": "10.1000/record"}],
               "fields": [{"pointer": "/7/field", "refs": [{"pointer": "/7/Reference/1"}]}],
               "leads": [{"pointer": "/7/name", "refs": [{"pointer": "/7/Reference/2"}]}]}
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(writer.SCHEMA)
        writer.insert_record(db, 7, source)
        result = binder.attach(db, sidecar)
        assert [r["association"] for r in result] == [
            "record_version_identifier", "record_context_only", "field_linked_reference", "name_lead_reference"]
        assert result[2]["field_pointers"] == ["/7/field"]
        assert result[3]["name_lead_pointers"] == ["/7/name"]
        sidecar["records"][0]["bacdive_id"] = 9
        with pytest.raises(ValueError, match="raw record position"):
            binder.attach(db, sidecar)


def test_stale_catalogue_with_genuine_metadata_fails(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    writer = importlib.import_module("catalog_bacdive_dois_20261209")
    binder = importlib.import_module("bind_bacdive_doi_leads_20261209")
    path = tmp_path / "catalog.sqlite"
    row = {"General": {"BacDive-ID": 9045, "doi": "10.1000/record"},
           "Reference": [{"@id": 1, "doi/url": "10.1000/paper"}]}
    with closing(sqlite3.connect(path)) as db:
        writer.populate(db, [(1, row)], "canary", binder.RAW_SHA)
    accepted = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setitem(binder.CATALOG_SHA256, "canary", accepted)
    with binder.verified_catalog(path, "canary") as (_, digest, phase):
        assert (digest, phase) == (accepted, "canary")
    with pytest.raises(ValueError, match="digest"):
        with binder.verified_catalog(path, "full"):
            pytest.fail("Canary accepted for full binding")
    with closing(sqlite3.connect(path)) as db:
        db.execute("DELETE FROM doi_occurrences WHERE role='reference_doi'")
        db.commit()
    with pytest.raises(ValueError, match="digest"):
        with binder.verified_catalog(path, "canary"):
            pytest.fail("Incomplete catalogue passed verification")


def test_pubmed_revision_with_same_identifiers_and_quote_requires_new_pin(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    replay = importlib.import_module("replay_kacc16954_paper_20261209")
    path = tmp_path / "pubmed.xml"
    original = f"<doc><PMID>{replay.PMID}</PMID><doi>{replay.DOI}</doi><p>{replay.QUOTE}</p></doc>".encode()
    path.write_bytes(original)
    monkeypatch.setattr(replay, "PUBMED_XML_SHA256", hashlib.sha256(original).hexdigest())
    assert replay.read_accepted_xml(path) == original
    path.write_bytes(original.replace(b"</doc>", b"<p>Additional text.</p></doc>"))
    with pytest.raises(ValueError, match="independently acquired"):
        replay.read_accepted_xml(path)
