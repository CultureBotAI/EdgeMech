"""BacDive morphology source-pointer and bibliographic-scope regressions."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from bacdive_shape_references_20261209 import has_linked_literal, shape_bindings


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE records(record_index INTEGER PRIMARY KEY, bacdive_id INTEGER);
        INSERT INTO records VALUES(3,91);
        CREATE TABLE doi_occurrences(record_index INTEGER, reference_pointer TEXT,
            reference_id TEXT, pointer TEXT, role TEXT, raw_token TEXT, normalized_doi TEXT,
            start_char INTEGER, end_char INTEGER);
    """)
    try:
        yield conn
    finally:
        conn.close()


def record(cell, references):
    return {"General": {"BacDive-ID": 91}, "Morphology": {"cell morphology": cell}, "Reference": references}


def add_doi(db, root, key, token="10.1000/Example", role="reference_doi", leaf="doi~1url", start=0):
    db.execute("INSERT INTO doi_occurrences VALUES(3,?,?,?,?,?,?,?,?)",
               (root, key, root + "/" + leaf, role, token, token.lower(), start, start + len(token)))


def lookup(raw, db, malformed=None):
    return shape_bindings(raw, 3, db, {} if malformed is None else malformed, {"A": "TERM:1", "B": "TERM:2"})


def test_nested_leaf_and_reference_keep_their_exact_owner(db):
    raw = record([[{"cell shape": [[{"cell shape": ["A"], "@ref": 5}]], "@ref": 6}]],
                 [[{"@id": 5, "doi/url": "10.1000/Example"}]])
    add_doi(db, "/3/Reference/0/0", "5")
    [obs] = lookup(raw, db)["TERM:1"]
    assert obs["field_pointer"] == "/3/Morphology/cell morphology/0/0/cell shape/0/0/cell shape/0"
    assert obs["reference_links"][0]["reference_id"] == "5"
    assert has_linked_literal(obs)


def test_no_shape_still_checks_record_identity(db):
    raw = record({}, [])
    db.execute("DELETE FROM records")
    with pytest.raises(ValueError, match="strain"):
        lookup(raw, db)
    db.execute("INSERT INTO records VALUES(3,1)")
    raw["General"]["BacDive-ID"] = True
    with pytest.raises(ValueError, match="strain"):
        lookup(raw, db)


def test_exact_owner_fields_keep_original_types_all_pointers_and_literal_roles(db):
    ref = {"@id": "007", "doi/url": "ä10.1000/Example", "sub": [{"DOI": "10.1000/Other"}]}
    raw = record([{"cell shape": " A ", "@ref": [7, "007"]},
                  [{"cell shape": "A", "@ref": 9}], {"cell shape": "B", "@ref": 12}],
                 [ref, {"@id": 9}, {"@id": 12, "notes": "10.1000/Loose"}])
    add_doi(db, "/3/Reference/0", "7", start=1)
    add_doi(db, "/3/Reference/0", "7", "10.1000/Other", "bibliography_doi", "sub/0/DOI")
    add_doi(db, "/3/Reference/2", "12", "10.1000/Loose", "text_candidate", "notes")
    result = lookup(raw, db)
    first, second = result["TERM:1"]
    assert first["raw_shape"] == " A "
    assert first["field_pointer"] == "/3/Morphology/cell morphology/0/cell shape"
    a, b = first["reference_links"]
    assert [a["raw_reference_id"], b["raw_reference_id"]] == [7, "007"]
    assert [a["ref_pointer"], b["ref_pointer"]] == [first["owner_pointer"] + "/@ref/0", first["owner_pointer"] + "/@ref/1"]
    assert a["reference_id"] == b["reference_id"] == "7"
    assert a["entries"][0]["raw_reference_id"] == "007"
    assert a["entries"][0]["doi_occurrences"][0] == {
        "pointer": "/3/Reference/0/doi~1url", "role": "reference_doi", "raw_token": "10.1000/Example",
        "normalized_doi": "10.1000/example", "start_char": 1, "end_char": 16}
    assert len(a["entries"][0]["doi_occurrences"]) == 2
    assert second["field_pointer"] == "/3/Morphology/cell morphology/1/0/cell shape"
    assert second["reference_links"][0]["resolution"] == "unique"
    assert second["reference_links"][0]["entries"][0]["doi_occurrences"] == []
    assert has_linked_literal(first) and not has_linked_literal(second)
    assert not has_linked_literal(result["TERM:2"][0])


def test_duplicate_missing_invalid_record_context_and_external_are_not_exact(db):
    raw = record({"cell shape": "A", "@ref": [2, 5, False, None]},
                 [{"@id": 2, "doi/url": "10.1000/Example"}, {"@id": "02"},
                  {"@id": "9", "doi/url": "10.1000/Unrelated"}])
    add_doi(db, "/3/Reference/0", "2")
    add_doi(db, "/3/Reference/2", "9", "10.1000/Unrelated")
    leads = [{"source_reference_pointer": "/3/Reference/1", "attributed_doi": "10.1000/Attributed",
              "same_id_reference_pointers": ["/3/Reference/0", "/3/Reference/1"]},
             {"source_reference_pointer": "/3/Reference/2", "attributed_doi": "10.1000/Unrelated"}]
    obs = lookup(raw, db, {(3, 91): leads})["TERM:1"][0]
    assert [ref["resolution"] for ref in obs["reference_links"]] == ["duplicate", "missing", "invalid", "invalid"]
    assert [entry["reference_pointer"] for entry in obs["reference_links"][0]["entries"]] == [
        "/3/Reference/0", "/3/Reference/1"]
    assert obs["external_malformed_leads"] == leads[:1] and not has_linked_literal(obs)
    obs["external_malformed_leads"][0]["same_id_reference_pointers"].clear()
    assert len(leads[0]["same_id_reference_pointers"]) == 2


def test_leaf_shape_never_inherits_broader_reference_or_splits_or_case_folds(db):
    raw = record({"cell shape": [{"cell shape": "B", "@ref": 7}, {"cell shape": "A"},
                                 "A", "a", "A, B", "A shaped"], "@ref": 9}, {"@id": 7})
    raw["Morphology"]["@ref"] = 100
    result = lookup(raw, db)
    a1, a2 = result["TERM:1"]
    assert a1["field_pointer"] == "/3/Morphology/cell morphology/cell shape/1/cell shape"
    assert a1["reference_links"] == []
    assert a2["reference_links"][0]["raw_reference_id"] == 9
    b = result["TERM:2"][0]
    assert b["reference_links"][0]["entries"][0]["reference_pointer"] == "/3/Reference"
    assert b["reference_links"][0]["ref_pointer"].endswith("/cell shape/0/@ref")


def test_raw_id_and_literal_must_agree_with_catalog(db):
    raw = record({"cell shape": "A", "@ref": 7}, {"@id": 7, "doi/url": "10.1000/Different"})
    add_doi(db, "/3/Reference", "7")
    with pytest.raises(ValueError, match="literal"):
        lookup(raw, db)
    raw["General"]["BacDive-ID"] = 92
    with pytest.raises(ValueError, match="strain"):
        lookup(raw, db)


def test_malformed_only_provenance_does_not_create_typed_literature(db):
    raw = record([{"cell shape": "A", "@ref": 7}, {"cell shape": "A"}], {"@id": 7, "doi/url": "10.1000/"})
    leads = {3: [{"source_reference_pointer": "/3/Reference", "source_pmid": "1234",
                  "pointer": "/3/Reference/doi~1url", "attributed_doi": "10.1000/Attributed"}]}
    direct, unlinked = lookup(raw, db, leads)["TERM:1"]
    assert direct["external_malformed_leads"] == leads[3] and not has_linked_literal(direct)
    assert unlinked["external_malformed_leads"] == [] and unlinked["reference_links"] == []
