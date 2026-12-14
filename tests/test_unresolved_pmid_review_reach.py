"""Controls for unresolved positions, overlapping records and distinct original counts."""

import csv
import importlib
import io
import json
from pathlib import Path

import duckdb
import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("unresolved_pmid_review_reach")


@pytest.fixture
def db():
    with duckdb.connect(":memory:") as connection:
        connection.execute("""
            CREATE TABLE build_info AS SELECT 1120 AS review_cutoff, NULL::INTEGER AS pilot_ordinal;
            CREATE TABLE native_positions
                (pmid VARCHAR,data_line INT,bacdive_id INT,pointer VARCHAR,
                 native_role VARCHAR,doi VARCHAR,series VARCHAR);
            INSERT INTO native_positions VALUES
                ('31',2,10,'/10/1','bibliography',NULL,'pmid_item'),
                ('31',3,10,'/10/2','bibliography',NULL,'pmid_item'),
                ('31',1,11,'/11/1','reference',NULL,'pmid_item'),
                ('31',4,12,'/12/7','bibliography','10.1/other','pmid_item'),
                ('41',5,12,'/12/8','bibliography',NULL,'pmid_item');
            CREATE TABLE record_locators AS SELECT * FROM
                (VALUES (2,10),(2,11),(3,10),(4,10)) t(ordinal,bacdive_id);
            CREATE TABLE ordinal_status AS SELECT * FROM
                (VALUES (2,255),(3,3),(4,1)) t(ordinal,status);
        """)
        yield connection


def report(reader, db, pmid=None):
    out = io.StringIO()
    witness = {"bacdive_id": 77, "doi_pointer": "/abc/DOI", "pmid_pointer": "/abc/PMID"}
    archive = {
        "doi_keys": {"10.1/literal": {"same_item_pmids": {"31": {"reference_doi": witness}}}}
    }
    reader.write_report(db, archive, pmid, out, 1120)
    return list(csv.DictReader(io.StringIO(out.getvalue()), delimiter="\t"))


def test_duplicate_items_and_shared_originals(reader, db):
    full = report(reader, db)
    a, empty = full
    assert a == report(reader, db, "31")[0]
    assert [
        a[k]
        for k in (
            "pmid",
            "unresolved_positions",
            "numbered_positions",
            "citing_records",
            "first_native_pointer",
        )
    ] == ["31", "3", "1", "2", "/11/1"]
    assert [
        a[k]
        for k in (
            "original_position_pairs",
            "eligible_originals",
            "documented",
            "authored",
            "public_m5",
            "registered_m5",
            "outside_documented",
        )
    ] == ["5", "2", "1", "1", "1", "1", "1"]
    assert a["first_documented"] == "2" and a["first_outside_documented"] == "3"
    assert a["assigned_item_keys"] == "10.1/other"
    (witness,) = json.loads(a["same_item_literal_witnesses_json"])
    assert witness["doi"] == "10.1/literal" and witness["pmid_pointer"] == "/abc/PMID"
    assert empty["pmid"] == "41" and empty["eligible_originals"] == "0"
    assert empty["original_position_pairs"] == "0" and empty["first_documented"] == ""
    assert empty["assigned_item_keys"] == "" and empty["same_item_literal_witnesses_json"] == "[]"


def test_reject_partial_database_or_missing_target(reader, db):
    with pytest.raises(ValueError, match="no unresolved item"):
        report(reader, db, "97")
    with pytest.raises(ValueError, match="Incomplete September physical"):
        reader.validate_september_lookup(db)
    db.execute("UPDATE build_info SET pilot_ordinal=3")
    with pytest.raises(ValueError, match="complete physical"):
        reader.validate_september_lookup(db)
