"""Exercise mention multiplicity and record-local resolution for the #321 DOI audit."""

import importlib
import sqlite3
from contextlib import closing
from pathlib import Path


def test_record_local_links_and_distinct_doi_counts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    catalog = importlib.import_module("catalog_bacdive_dois_20261209")
    audit = importlib.import_module("measure_bacdive_doi_field_attribution_20261210")
    key = "10.1234/shared"
    records = [
        {"General": {"BacDive-ID": 1, "doi": "10.1234/version"},
         "Reference": [{"@id": "01", "doi/url": f"{key} {key}"},
                       {"@id": 2, "doi/url": "10.1234/ambiguous"},
                       {"@id": "002", "doi/url": "catalogue entry"}],
         "links": [{"@ref": [1, 2]}, {"@ref": 1}], "bibliography": {"DOI": key}},
        {"General": {"BacDive-ID": 2}, "Reference": {"@id": 1, "doi/url": key},
         "bibliography": {"DOI": "10.1234/biblio"}, "note": "10.1234/free-text"},
    ]
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(catalog.SCHEMA)
        for index, record in enumerate(records):
            catalog.insert_record(db, index, record)
        keys = audit.classify(db)
        assert audit.classify(db, key) == {key: keys[key]}
    assert keys == {
        key: {"unique_field_link": 2, "unlinked_reference": 1, "bibliography": 1},
        "10.1234/ambiguous": {"ambiguous_field_link": 1},
        "10.1234/biblio": {"bibliography": 1},
    }
    summary = audit.summarize(keys)
    assert summary["typed_mentions"] == 6
    assert summary["typed_doi_keys"] == 3
    assert summary["keys_with_each_class"] == {
        "unique_field_link": 1, "unlinked_reference": 1, "ambiguous_field_link": 1, "bibliography": 2
    }
    assert summary["keys_by_strongest_link_class"] == {
        "unique_field_link": 1, "unlinked_reference": 0, "ambiguous_field_link": 1, "bibliography": 1
    }
