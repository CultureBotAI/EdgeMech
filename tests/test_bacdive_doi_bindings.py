"""Check record and field specificity when attaching BacDive DOI locators."""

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
