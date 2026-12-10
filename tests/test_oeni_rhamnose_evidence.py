"""Keep the source field, citation owner and assay scope distinct for occurrence 295096."""

import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_oeni_rhamnose_evidence_20261210 as evidence  # noqa: E402
import verify_bacdive_citation_sidecars_20261208 as raw_reader  # noqa: E402


@pytest.mark.parametrize(("ordinal", "expected"), [
    (None, evidence.RHAMNOSE), (evidence.RHAMNOSE.ordinal, evidence.RHAMNOSE),
    (evidence.LACTOSE.ordinal, evidence.LACTOSE), (evidence.XYLOSE.ordinal, evidence.XYLOSE),
])
def test_preset_cli_preserves_original_report(ordinal, expected, monkeypatch, capsys):
    def report(raw, catalog, one, substrate):
        assert (raw, catalog, one, substrate) == (Path("raw"), Path("catalog"), None, expected)
        return {"ordinal": substrate.ordinal}

    monkeypatch.setattr(evidence, "report", report)
    args = ["raw", "catalog"]
    if ordinal is not None:
        args += ["--ordinal", str(ordinal)]
    evidence.main(args)
    assert json.loads(capsys.readouterr().out) == {"ordinal": expected.ordinal}


@pytest.mark.parametrize("options", [
    ["--ordinal", "8"],
    ["--substrate", "example", "1", "W"],
    ["--ordinal", str(evidence.LACTOSE.ordinal), "--substrate", "example", "1", "W"],
    ["--ordinal", "0", "--substrate", "example", "1", "W"],
    ["--ordinal", "-3", "--substrate", "example", "1", "W"],
    ["--ordinal", "8", "--substrate", "example", "1"],
    ["--ordinal", "8", "--substrate", " ", "1", "W"],
    ["--ordinal", "8", "--substrate", "example", "1", " "],
    ["--ordinal", "8", "--substrate", "example", "1", "@ref"],
    *[["--ordinal", "8", "--substrate", "example", bad, "W"]
      for bad in ("0", "01", "CHEBI:1", "1.5", "+2", "٢")],
])
def test_invalid_cli_queries_stop_before_opening_inputs(options, capsys):
    with pytest.raises(SystemExit) as error:
        evidence.main(["missing-raw", "missing-catalog", *options])
    assert error.value.code == 2
    assert capsys.readouterr().out == ""


def test_explicit_cli_reports_query_and_matching_observations(tmp_path, monkeypatch, capsys):
    raw = tmp_path / "raw.json"
    record = {
        "General": {"BacDive-ID": 5},
        "Name and taxonomic classification": {"species": evidence.SPECIES},
        "Physiology and metabolism": {
            "metabolite utilization": [
                {"metabolite": "Example", "utilization activity": "+", "@ref": 2},
                {"metabolite": "Alias", "Chebi-ID": 3, "utilization activity": "-"},
                {"metabolite": "Unrelated", "Chebi-ID": 7, "utilization activity": "+"},
            ],
            "API panel": {"W/~1": "+/-", "other": "-", "@ref": 2},
        },
        "Reference": {"@id": 2},
    }
    raw.write_text(json.dumps([record]))
    raw_sha = hashlib.sha256(raw.read_bytes()).hexdigest()
    monkeypatch.setattr(raw_reader, "RAW_SHA", raw_sha)
    monkeypatch.setattr(evidence, "RAW_SHA", raw_sha)
    catalog = tmp_path / "catalog.sqlite"
    with closing(sqlite3.connect(catalog)) as db:
        db.executescript("""
            CREATE TABLE records(record_index, bacdive_id);
            INSERT INTO records VALUES (0,5);
            CREATE TABLE doi_occurrences(record_index, role, pointer, raw_token, normalized_doi,
                                         reference_pointer, reference_id, start_char);
        """)
    monkeypatch.setattr(evidence, "CATALOG", hashlib.sha256(catalog.read_bytes()).hexdigest())

    evidence.main([str(raw), str(catalog), "--only-bacdive-id", "5", "--ordinal", "8",
                   "--substrate", " example ", "3", "W/~1"])
    result = json.loads(capsys.readouterr().out)
    assert (result["ordinal"], result["only_bacdive_id"], result["scientific_reviews_added"]) == (8, 5, 0)
    assert result["caller_supplied_substrate"] == {"name": "example", "chebi_number": "3", "well": "W/~1"}
    assert [(f["analyte"], f["value"], f["ref_ids"]) for f in result["records"][0]["fields"]] == [
        ("Example", "+", [2]), ("Alias", "-", []), ("W/~1", "+/-", [2]),
    ]
    assert result["records"][0]["fields"][2]["pointer"].endswith("/API panel/W~1~01")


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


def test_missing_analyte_and_activity_cannot_generate_a_synthetic_observation():
    record = {"Physiology and metabolism": {"metabolite utilization": [
        {"metabolite": None, "Chebi-ID": "2", "utilization activity": "-"},
        {"Chebi-ID": "2", "utilization activity": "+"},
        {"metabolite": "None"},
        {"Chebi-ID": "7", "utilization activity": "-"},
        {"metabolite": "None", "utilization activity": None},
    ]}}
    fields = list(evidence.observations(0, record, evidence.Substrate(8, "none", "7", "W")))
    assert [(f["pointer"].split("/")[-2], f["value"]) for f in fields] == [("3", "-"), ("4", None)]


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
