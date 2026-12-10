"""Exercise sign-specific ownership independently of record or bibliography membership."""

import hashlib
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from join_opposed_gram_references_20261210 import bind_pair, load_catalog, summary  # noqa: E402


def test_opposite_signs_and_same_record_bibliography_are_not_interchangeable():
    member = {"bacdive_id": 42, "occurrences": {"positive": [1, 2], "negative": [3]}}
    record = {"Morphology": {"cell morphology": [{"gram stain": "positive", "@ref": [1, "002"]},
                                                  {"gram stain": "negative", "@ref": 3},
                                                  {"gram stain": "variable"}]},
              "Reference": [{"@id": 1, "pubmed": 99}, {"@id": 2, "catalogue": "A"},
                            {"@id": "3"}, {"@id": 3}]}
    field_doi = {"role": "reference_doi", "reference_pointer": "/0/Reference/0", "normalized_doi": "a"}
    ambiguous = {"role": "reference_doi", "reference_pointer": "/0/Reference/2", "normalized_doi": "b"}
    bibliography = {"role": "bibliography_doi", "reference_pointer": None, "normalized_doi": "c"}
    result = bind_pair(record, 0, member, [field_doi, ambiguous, bibliography])
    assert result["record_doi_mentions"] == [field_doi, ambiguous, bibliography]
    positive, catalogue = result["observations"]["positive"][0]["bindings"]
    assert positive["items"][0]["doi_mentions"] == [field_doi]
    assert positive["items"][0]["pubmed"] == 99
    assert catalogue["items"][0]["catalogue"] == "A"
    assert result["other_gram_values"] == [{"pointer": "/0/Morphology/cell morphology/2/gram stain",
                                           "raw_value": "variable"}]
    negative = result["observations"]["negative"][0]["bindings"][0]
    assert negative["resolution"] == "ambiguous" and len(negative["items"]) == 2
    counts = summary([result])
    assert counts["negative"]["occurrences_with_field_doi"] == 0
    assert counts["negative"]["occurrences_with_unresolved_or_ambiguous_reference"] == 1
    assert counts["positive"]["occurrences_with_field_doi"] == 2
    assert counts["positive"]["distinct_field_doi_keys"] == 1


def test_missing_field_or_reference_is_preserved():
    member = {"bacdive_id": 5, "occurrences": {"positive": [11], "negative": [12]}}
    record = {"Morphology": [{"cell morphology": {"gram stain": "negative"}}]}
    result = bind_pair(record, 7, member, [])
    assert result["observations"]["positive"] == []
    [field] = result["observations"]["negative"]
    assert field["field_pointer"] == "/7/Morphology/0/cell morphology/gram stain"
    assert field["reference_field"] is None
    assert field["bindings"] == [{"raw_id": None, "resolution": "unresolved", "items": []}]
    counts = summary([result])
    assert counts["positive"]["occurrences_with_matching_field"] == 0
    assert counts["negative"]["occurrences_with_matching_field"] == 1


def test_query_uses_authenticated_bytes_when_catalog_path_is_replaced(tmp_path, monkeypatch):
    original = tmp_path / "catalog.sqlite"
    replacement = tmp_path / "replacement.sqlite"
    for path, token in [(original, "original"), (replacement, "different")]:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE refs(strain INTEGER, token TEXT)")
            db.execute("INSERT INTO refs VALUES (42, ?)", (token,))
    expected_digest = hashlib.sha256(original.read_bytes()).hexdigest()
    read_bytes = Path.read_bytes

    def replace_after_read(path):
        content = read_bytes(path)
        replacement.replace(original)
        return content

    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    with closing(sqlite3.connect(":memory:")) as queried:
        load_catalog(queried, original, expected_digest)
        assert queried.execute("SELECT token FROM refs WHERE strain=42").fetchone() == ("original",)
    with closing(sqlite3.connect(original)) as changed:
        assert changed.execute("SELECT token FROM refs WHERE strain=42").fetchone() == ("different",)
