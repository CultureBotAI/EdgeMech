"""Check token multiplicity and same-record pointer scopes in the independent DOI audit."""

import importlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("crosscheck_bacdive_field_doi_counts_20261210")


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.executescript("""
            CREATE TABLE doi_occurrences(
                normalized_doi, role, record_index INTEGER, reference_id, reference_pointer
            );
            CREATE TABLE reference_entries(record_index INTEGER, reference_id, pointer);
            CREATE TABLE field_reference_links(record_index INTEGER, reference_id);
            INSERT INTO doi_occurrences VALUES
                ('a', 'reference_doi', 1, '7', '/1/Reference/0'),
                ('a', 'reference_doi', 1, '7', '/1/Reference/0'),
                ('a', 'bibliography_doi', 1, NULL, NULL),
                ('a', 'reference_doi', 2, '7', '/2/Reference/1'),
                ('a', 'reference_doi', 3, '7', '/3/Reference/0'),
                ('a', 'record_doi', 1, NULL, NULL),
                ('b', 'reference_doi', 4, NULL, '/4/Reference/0');
            INSERT INTO reference_entries VALUES
                (1, '7', '/1/Reference/0'), (1, '7', '/1/Reference/0'),
                (2, '7', '/2/Reference/0'), (2, '7', '/2/Reference/1'),
                (3, '7', '/3/Reference/0'), (3, '7', '/3/Reference/1'),
                (4, NULL, '/4/Reference/0');
            INSERT INTO field_reference_links VALUES (1, '7'), (1, '7'), (2, '7');
        """)
        yield conn


def test_four_dispositions_partition_tokens(db, audit):
    expected = {
        "bibliography": 1,
        "unlinked_reference": 1,
        "ambiguous_reference": 1,
        "unique_linked_reference": 2,
    }
    assert audit.grouped_counts(db, "a") == {"a": expected}
    full = audit.grouped_counts(db, None)
    assert list(full) == ["a", "b"]
    assert full["a"] == expected
    assert full["b"] == {**dict.fromkeys(audit.COLUMNS, 0), "unlinked_reference": 1}


def test_a_different_catalogued_pointer_with_the_same_id_cannot_substitute(db, audit):
    db.execute(
        "UPDATE doi_occurrences SET reference_pointer='/2/Reference/99' WHERE record_index=2"
    )
    with pytest.raises(ValueError, match="exact catalogued item"):
        audit.grouped_counts(db, "a")


def test_per_key_comparison_rejects_swap_that_preserves_all_class_totals(db, audit):
    comparison = importlib.import_module("compare_bacdive_field_doi_vectors_20261210")
    rows = audit.grouped_counts(db, None)
    primary = {
        "doi_mention_counts": {
            "a": {
                "unique_field_link": 2,
                "ambiguous_field_link": 1,
                "unlinked_reference": 1,
                "bibliography": 1,
            },
            "b": {"unlinked_reference": 1},
        },
        "summary": {
            "keys_by_strongest_link_class": {
                "unique_field_link": 1,
                "ambiguous_field_link": 0,
                "unlinked_reference": 1,
                "bibliography": 0,
            },
        },
    }
    assert comparison.compare(primary, {"rows": rows}) == {
        "exactly_matching_doi_vectors": 2,
        "keys_with_multiple_classes": 1,
    }
    with pytest.raises(ValueError, match="vector differs"):
        comparison.compare(primary, {"rows": {"a": rows["b"], "b": rows["a"]}})
    for invalid in (True, 1.0):
        altered = {**rows, "b": {**rows["b"], "unlinked_reference": invalid}}
        with pytest.raises(ValueError, match="nonnegative integers"):
            comparison.compare(primary, {"rows": altered})
    primary["summary"]["keys_by_strongest_link_class"]["bibliography"] = False
    with pytest.raises(ValueError, match="nonnegative integers"):
        comparison.compare(primary, {"rows": rows})
