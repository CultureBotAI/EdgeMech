"""An identical title may point to more than one DOI in a single strain record."""
import importlib
import sqlite3
from pathlib import Path


def test_same_title_competing_dois_and_missing_title(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("compare_bacdive_shape_citation_titles_20261209")
    first, second = "10.1234/first", "10.1234/second"
    raw = {"External links": {"literature": [
        {"title": "First species. ", "DOI": first},
        {"title": "FIRST  species.", "DOI": second},
        {"title": "First species, revised."},
        {"DOI": second},
    ]}}
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE doi_occurrences(record_index,role,pointer,start_char,end_char,raw_token,normalized_doi)")
        for i, doi in ((0, first), (1, second), (3, second)):
            db.execute("INSERT INTO doi_occurrences VALUES(?,?,?,?,?,?,?)",
                       (0, "bibliography_doi", f"/0/External links/literature/{i}/DOI", 0, len(doi), doi, doi))
        titles = mod.bibliography(raw, 0, db)
    matches = titles["first species."]
    assert [entry["doi_tokens"][0]["doi"] for entry in matches] == [first, second]
    assert mod.classify("first species.", matches, first) == "matched_title_multiple_dois"
    assert mod.classify("first species.", matches[:1], first) == "matched_title_same_doi"
    assert mod.classify("first species.", matches[1:], first) == "matched_title_different_doi"
    assert mod.classify("first species, revised.", titles["first species, revised."], first) == "matched_title_without_bibliographic_doi"
    assert mod.classify("", [], first) == "field_reference_without_title"
    assert mod.classify("another title", [], first) == "no_same_record_title_match"


def test_queries_authenticated_bytes_after_catalog_path_is_replaced(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("compare_bacdive_shape_citation_titles_20261209")
    catalog = tmp_path / "catalog.sqlite"
    with sqlite3.connect(catalog) as db:
        db.execute("CREATE TABLE provenance(label TEXT)")
        db.execute("INSERT INTO provenance VALUES('verified')")
    monkeypatch.setattr(mod, "CATALOG", mod.digest(catalog.read_bytes()))
    pairs = tmp_path / "pairs.jsonl"
    pairs.write_text('{"row_number":1,"raw_record_indices":[0],"bacdive_id":12,"source_paths":[],"occurrence_id":"one"}\n')
    monkeypatch.setattr(mod, "PAIRS", mod.digest(pairs.read_bytes()))
    real_checked = mod.checked

    def read_then_replace(path, pin):
        data = real_checked(path, pin)
        if path == catalog:
            catalog.write_bytes(b"changed after verification")
        return data

    def inspect_snapshot(raw, index, db):
        assert db.execute("SELECT label FROM provenance").fetchone() == ("verified",)
        assert db.execute("PRAGMA query_only").fetchone() == (1,)
        return {}

    monkeypatch.setattr(mod, "checked", read_then_replace)
    monkeypatch.setattr(mod, "bibliography", inspect_snapshot)
    monkeypatch.setattr(mod, "iter_records", lambda path: [(0, {"General": {"BacDive-ID": 12}})])
    assert mod.compare(tmp_path / "raw", pairs, catalog, 1)["selected_pairs"] == 1
