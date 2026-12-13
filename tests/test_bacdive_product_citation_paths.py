"""Check signed source matching, alternative owners and frozen identity before counting DOIs."""

import hashlib
import importlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_product_citation_paths")


@pytest.mark.parametrize("predicate_first", [False, True])
def test_sign_object_and_source_on_physical_rows(reader, tmp_path, predicate_first):
    edge = "METPO:2000202\tCHEBI:30089\tinfores:bacdive"
    data = (
        "\n".join(
            [
                "predicate\tobject\tprimary_knowledge_source\tdescription",
                edge + "\t",
                "METPO:2000222\tCHEBI:16236\tinfores:bacdive\t",
                edge.replace("infores:bacdive", "infores:metatraits") + "\t",
                edge.replace("CHEBI:30089", "CHEBI:99999") + "\t",
            ]
        )
        + "\n"
    )
    if not predicate_first:
        data = "".join(
            ("subject" if i == 0 else "strain") + "\t" + row
            for i, row in enumerate(data.splitlines(keepends=True))
        )
    payload = data.encode()
    path = tmp_path / "edges.tsv"
    path.write_bytes(payload)
    _, rows = reader.product_rows(path, hashlib.sha256(payload).hexdigest())
    assert [row[0] for row in rows] == [2, 3]
    with pytest.raises(ValueError, match="Wrong edge stream"):
        reader.product_rows(path, "incorrect")


def test_resolve_all_alternatives_even_if_one_is_unlinked(reader):
    record = {
        "Physiology and metabolism": [
            {
                "@ref": 77,
                "metabolite utilization": {"Chebi-ID": 30089, "production": "yes"},
                "metabolite production": [
                    {"@ref": [1, 2], "Chebi-ID": 30089, "production": "yes"},
                    {"@ref": 3, "Chebi-ID": "30089", "production": "yes"},
                    {"@ref": 77, "Chebi-ID": 30089, "production": "no"},
                    {"@ref": 77, "Chebi-ID": 16236, "production": "yes"},
                ],
            },
            {"@ref": 77, "metabolite production": {"Chebi-ID": 30089, "production": "yes"}},
        ],
        "Reference": [{"@id": 1}, {"@id": 1}, {"@id": 2}, {"@id": 3}],
    }
    fields = list(reader.matched_positions(record, 5, "CHEBI:30089", "yes"))
    assert len(fields) == 3
    assert fields[0][0] == "/5/Physiology and metabolism/0/metabolite production/0"
    assert fields[-1][0] == "/5/Physiology and metabolism/1/metabolite production"
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE doi_occurrences(record_index,role,reference_pointer,normalized_doi)"
        )
        db.executemany(
            "INSERT INTO doi_occurrences VALUES (5,?,?,?)",
            [
                ("reference_doi", "/5/Reference/0", "first-only"),
                ("reference_doi", "/5/Reference/0", "in-both"),
                ("reference_doi", "/5/Reference/1", "in-both"),
                ("reference_doi", "/5/Reference/2", "co-cited"),
                ("reference_doi", "/5/Reference/3", "co-cited"),
                ("bibliography_doi", "/5/Reference/0", "unrelated"),
            ],
        )
        positions = reader.resolve_position_references(
            db, record, 5, [("production", path, item.get("@ref")) for path, item in fields]
        )
    assert positions[-1]["references"] == [{"native_ref": None, "numbered_items": []}]
    assert reader.work_sets([{"positions": positions[:1]}]) == (
        ["co-cited", "first-only", "in-both"],
        ["co-cited", "in-both"],
    )
    assert reader.work_sets([{"positions": positions[:2]}])[1] == ["co-cited"]
    assert reader.work_sets([{"positions": positions}])[1] == []
    assert reader.work_sets([{"positions": positions[:1]}, {"positions": []}])[1] == []
    assert reader.work_sets([]) == ([], [])


def test_field_map_keeps_nonqualifying_row_and_rejects_wrong_identity(reader):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE lookup(ordinal,occurrence_id,row_sha256,doi,family,"
            "qualification,sole_or_all)"
        )
        db.execute("INSERT INTO lookup VALUES(9,'one','digest','work','family','ambiguous',0)")
        assert reader.earlier_rows(db, 9, "one", "digest")[0]["sole_or_all"] == 0
        with pytest.raises(ValueError, match="physical identity"):
            reader.earlier_rows(db, 9, "two", "digest")
