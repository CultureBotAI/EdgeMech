"""Synthetic fixtures for the physical/source joins in the L88 comparison."""

import csv
import hashlib
import importlib
import json
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_liou_l88_abstract_evidence")


@pytest.fixture
def operands(tmp_path, monkeypatch, reader):
    kg = tmp_path / "kg"
    evidence = tmp_path / "source"
    paths = {name: (kg if name.startswith("data/") else evidence) / name for name in reader.PINS}
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    release, producer, raw = [path for name, path in paths.items() if name.startswith("data/")]
    header = "subject\tpredicate\tobject\tprimary_knowledge_source\n"
    rows = [
        (reader.HAS, "METPO:1000703"),
        ("METPO:2000003", "CHEBI:123"),
        (reader.HAS, "METPO:1000605"),
        ("biolink:subclass_of", "NCBITaxon:12"),
    ]
    lines = [f"{reader.SUBJECT}\t{p}\t{o}\tinfores:bacdive\n" for p, o in rows]
    producer.write_text(header + "".join(reversed(lines)))
    release.write_text(header + "".join(lines))
    record = {
        "General": {"BacDive-ID": 164731},
        "Reference": [None, None, None, {"@id": 67914, "doi/url": reader.DOI}],
        "Morphology": {"cell morphology": {"@ref": 67914, "motility": "no"}},
        "Physiology and metabolism": {
            "metabolite utilization": [
                {
                    "@ref": 67914,
                    "Chebi-ID": 123,
                    "kind of utilization tested": "builds acid from",
                    "utilization activity": "+",
                }
            ]
        },
    }
    raw.write_text("[\n{},\n" + json.dumps(record) + ",\n{}\n]\n")
    monkeypatch.setattr(reader, "NATIVE_FIRST_LINE", 3)
    monkeypatch.setattr(reader, "NATIVE_LAST_LINE", 3)
    monkeypatch.setattr(reader, "PILOT_ORDINAL", 1)
    monkeypatch.setattr(reader, "MENTIONS", {rows[0]: "example A", rows[2]: "example B"})
    metadata = {
        "source": "MED",
        "pmid": "30888315",
        "doi": reader.DOI,
        "abstractText": "Synthetic example A and example B",
    }
    paths[reader.CORE].write_text(json.dumps({"resultList": {"result": [metadata]}}))
    zero, one = [hashlib.sha256(line.encode()).hexdigest() for line in lines[:2]]
    with sqlite3.connect(paths[reader.UNION]) as db:
        db.execute(
            "create table lookup(ordinal,occurrence_id,row_sha256,family,"
            "qualification,doi,sole_or_all)"
        )
        db.executemany(
            "insert into lookup values(?,?,?,?,?,?,1)",
            [
                (1, "occ-a", zero, "nonliteral DOI", "single_matching_field", reader.DOI),
                (2, "occ-b", one, "released DOI", "matched_unique_position", reader.DOI),
            ],
        )
    pos = "/87789/Morphology/cell morphology/motility"
    route = {
        "item": reader.REF,
        "reference_id": "67914",
        "doi_field": reader.REF + "/doi~1url",
        "position": pos,
    }
    with sqlite3.connect(paths[reader.NONLITERAL]) as db:
        db.execute("create table originals(ordinal,occurrence_id,row_sha256)")
        db.execute("insert into originals values(1,'occ-a',?)", (zero,))
        db.execute("create table works(ordinal,doi,support,witnesses)")
        db.execute(
            "insert into works values(1,?,'direct_field',?)",
            (
                reader.DOI,
                json.dumps(
                    {
                        "bindings": [route],
                        "candidate_positions": [pos],
                        "position_extent": "single_matching_field",
                    }
                ),
            ),
        )
    with sqlite3.connect(paths[reader.RELEASED]) as db:
        db.execute(
            "create table originals(ordinal,occurrence_id,row_sha256,doi,record_pointer,"
            "map_status,candidates)"
        )
        candidate = {
            "position": [3, 0, 3],
            "bindings": [
                {
                    "candidate_items": [reader.REF],
                    "reference_id": "67914",
                    "matching_doi_fields": [reader.REF + "/doi~1url"],
                }
            ],
        }
        db.execute(
            "insert into originals values(2,'occ-b',?,?,'/87789','matched_unique_position',?)",
            (one, reader.DOI, json.dumps([candidate])),
        )
    monkeypatch.setattr(
        reader,
        "PINS",
        {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()},
    )
    return kg, evidence, paths


def test_full_and_one_original(reader, operands, tmp_path):
    kg, evidence, _ = operands
    pilot, full = tmp_path / "pilot.tsv", tmp_path / "full.tsv"
    reader.main(kg, evidence, pilot, True)
    reader.main(kg, evidence, full, False)
    with full.open() as stream, pilot.open() as pilot_stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
        assert list(csv.DictReader(pilot_stream, delimiter="\t")) == [rows[0]]
    assert [row["ordinal"] for row in rows] == ["1", "2", "3"]
    assert [row["producer_line"] for row in rows] == ["5", "4", "3"]
    assert [row["explicit_abstract_finding"] for row in rows] == ["example A", "", "example B"]
    assert [row["qualified_native_field"] for row in rows] == [
        "/87789/Morphology/cell morphology/motility",
        "/87789/Physiology and metabolism/metabolite utilization/0",
        "",
    ]


@pytest.mark.parametrize(
    ("family", "mutation"),
    [
        ("released DOI", "reference_id"),
        ("released DOI", "candidate_items"),
        ("nonliteral DOI", "reference_id"),
        ("nonliteral DOI", "item"),
        ("nonliteral DOI", "candidate_positions"),
        ("nonliteral DOI", "position_extent"),
    ],
)
def test_correct_doi_does_not_excuse_other_route(reader, operands, family, mutation):
    _, _, paths = operands
    literal = family == "released DOI"
    table, column = ("originals", "candidates") if literal else ("works", "witnesses")
    path = paths[reader.RELEASED if literal else reader.NONLITERAL]
    with sqlite3.connect(path) as db:
        blob = json.loads(db.execute(f"select {column} from {table}").fetchone()[0])
        candidate = blob[0] if literal else blob
        target = (
            candidate
            if mutation in {"candidate_positions", "position_extent"}
            else candidate["bindings"][0]
        )
        target[mutation] = ["other"] if isinstance(target[mutation], list) else "other"
        db.execute(f"update {table} set {column}=?", (json.dumps(blob),))
        ordinal = 2 if literal else 1
        occurrence, digest = db.execute("select occurrence_id,row_sha256 from originals").fetchone()
        with pytest.raises(ValueError, match="DOI witness differs"):
            reader.bound_position(
                db,
                ordinal,
                family,
                "matched_unique_position" if literal else "single_matching_field",
                occurrence,
                digest,
            )


def test_source_original_and_native_assay_must_match(reader, operands):
    _, _, paths = operands
    with (
        sqlite3.connect(paths[reader.RELEASED]) as db,
        pytest.raises(ValueError, match="source original"),
    ):
        reader.bound_position(db, 2, "released DOI", "matched_unique_position", "wrong", "wrong")
    record = json.loads(paths["data/raw/bacdive_strains.json"].read_text())[1]
    edge = {"predicate": "METPO:2000028", "object": "CHEBI:123"}
    with pytest.raises(ValueError, match="predicate differs"):
        reader.position_from_bound_item("released DOI", 2, [3, 0, 3], record, edge)
    with pytest.raises(ValueError, match="Invalid native field position"):
        reader.position_from_bound_item("released DOI", 2, [3, -1, 3], record, edge)


def test_input_hash_check_precedes_output(reader, operands, tmp_path):
    kg, evidence, paths = operands
    paths[reader.CORE].write_text("{}")
    out = tmp_path / "result.tsv"
    with pytest.raises(ValueError, match="Input hash differs"):
        reader.main(kg, evidence, out, False)
    assert not out.exists()
