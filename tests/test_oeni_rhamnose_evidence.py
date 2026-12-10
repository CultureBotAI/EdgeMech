"""Keep the source field, citation owner and assay scope distinct for occurrence 295096."""

import hashlib
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_oeni_rhamnose_evidence_20261210 as evidence  # noqa: E402


def test_xylose_preserves_named_and_unspecified_well_labels():
    record = {
        "Physiology and metabolism": {
            "API 50CHac": {"DXYL": "-", "LXYL": "+", "@ref": 2},
            "API other": {"XYL": "+/-", "@ref": 3},
        },
        "Reference": [{"@id": 2}, {"@id": 3}],
    }
    items = list(evidence.observations(7, record, evidence.XYLOSE))
    assert [(item["assay"], item["analyte"], item["value"]) for item in items] == [
        ("API 50CHac", "DXYL", "-"), ("API other", "XYL", "+/-")
    ]
    assert [item["refs"][0]["id"] for item in items] == [2, 3]


def test_only_same_record_reference_owns_the_named_metabolite_observation():
    record = {
        "General": {"BacDive-ID": 7},
        "Name and taxonomic classification": {"strain designation": "Example"},
        "Physiology and metabolism": {
            "metabolite utilization": [
                {"metabolite": "L-rhamnose", "Chebi-ID": "62345", "utilization activity": "-",
                 "kind of utilization tested": "builds acid from", "@ref": 4},
                {"metabolite": "D-rhamnose", "utilization activity": "+"},
                {"metabolite": "lactose", "Chebi-ID": 17716, "utilization activity": "+",
                 "kind of utilization tested": "builds acid from", "@ref": 12},
            ],
            "API 50CHac": {"RHA": "-", "LAC": "+/-", "@ref": 12},
        },
        "Reference": [{"@id": 4}, {"@id": 12}],
    }
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            CREATE TABLE records(record_index, bacdive_id);
            INSERT INTO records VALUES (0,7);
            CREATE TABLE doi_occurrences(record_index, role, pointer, raw_token, normalized_doi,
                                         reference_pointer, reference_id, start_char);
            INSERT INTO doi_occurrences VALUES
              (0,'reference_doi','/0/Reference/0/doi~1url','a','a','/0/Reference/0','4',0),
              (0,'bibliography_doi','/0/External links/literature/0/DOI','b','b',NULL,NULL,0),
              (1,'reference_doi','/1/Reference/0/doi~1url','c','c','/1/Reference/0','4',0);
        """)
        result = evidence.project(0, record, db)
        lactose = evidence.project(0, record, db, evidence.LACTOSE)
    finally:
        db.close()
    metabolite, well = result["fields"]
    assert (metabolite["value"], metabolite["activity"]) == ("-", "builds acid from")
    assert [entry["normalized_doi"] for entry in metabolite["owner_doi_mentions"]] == ["a"]
    assert well["assay"] == "API 50CHac" and well["owner_doi_mentions"] == []
    assert len(result["all_record_doi_mentions"]) == 2
    lactose_field, lactose_well = lactose["fields"]
    assert (lactose_field["value"], lactose_well["value"]) == ("+", "+/-")
    assert lactose_field["owner_doi_mentions"] == []
    assert lactose_field["pointer"].endswith("/2/utilization activity")
    assert lactose_well["pointer"].endswith("/API 50CHac/LAC")
    assert lactose["all_record_doi_mentions"] == result["all_record_doi_mentions"]


def test_queries_keep_using_the_authenticated_image(tmp_path, monkeypatch):
    catalog = tmp_path / "catalog.sqlite"
    writer = sqlite3.connect(catalog)
    reader = sqlite3.connect(":memory:")
    try:
        writer.executescript("CREATE TABLE records(id); INSERT INTO records VALUES (7);")
        monkeypatch.setattr(evidence, "CATALOG", hashlib.sha256(catalog.read_bytes()).hexdigest())
        evidence.load_catalog(reader, catalog)
        writer.execute("UPDATE records SET id=9")
        writer.commit()
        assert reader.execute("SELECT id FROM records").fetchone() == (7,)
        assert reader.execute("PRAGMA query_only").fetchone() == (1,)
    finally:
        reader.close()
        writer.close()
