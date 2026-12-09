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
