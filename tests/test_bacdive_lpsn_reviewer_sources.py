"""Exercise GSS route ownership, source bibliography roles and measured M5 coverage."""

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import build_bacdive_reviewer_work_index_20261212 as reviewer  # noqa: E402
import index_bacdive_lpsn_reviewer_sources_20261212 as index  # noqa: E402


def test_known_body_must_have_verified_local_bytes():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(index.SCHEMA)
        db.execute("INSERT INTO works VALUES(?,NULL,1,'native_08_utc',0)", (index.DATABASE_WORK,))
        record = (index.DATABASE_WORK, index.CONTROL_RECORD, "fulltext", index.CONTROL_OBJECT, 34642)
        db.execute("INSERT INTO m1_records VALUES(?,?,?,?,?,0)", record)
        with pytest.raises(ValueError, match="body control failed"):
            index.verify_m1_body_control(db)
        db.execute("UPDATE m1_records SET verified_bytes=1")
        index.verify_m1_body_control(db)


def original(route, target):
    parent = "/18/Name and taxonomic classification/LPSN"
    pointer = "/18/Reference/2"
    match = {"route": route, "source": "101", "resolved": target, "chain": ["101", "102", "103"]}
    raw = {
        "disposition": route,
        "gss_matches": [match],
        "name_parent": parent,
        "name_field": parent + "/species",
        "field_references": [{
            "pointer": parent + "/@ref", "raw_id": "17",
            "candidates": [{"raw_id": "17", "doi_keys": [index.DATABASE_WORK], "pointer": pointer}],
        }],
        "record_doi_occurrences": [{
            "key": index.DATABASE_WORK, "role": "reference_doi", "item": pointer,
            "pointer": pointer + "/doi~1url", "literal": index.DATABASE_WORK,
        }],
    }
    row = {
        "ordinal": 48, "row_sha256": "a" * 64, "producer_row_sha256": "b" * 64,
        "bacdive_id": 19, "source_disposition": route, "target": target,
        "unique_field_owner_doi_keys": [index.DATABASE_WORK], "raw_records": [raw],
    }
    row["occurrence_id"] = index.identity(row["ordinal"], row)
    return row


@pytest.mark.parametrize(("route", "target"), [
    ("retained_noncurrent", "101"), ("redirected_correct", "103"),
])
def test_name_resolution_preserves_the_route_specific_target(route, target):
    row = original(route, target)
    witness, = index.field_witnesses(row)
    assert witness["gss_matches"] == [{
        "route": route, "source": "101", "resolved": target, "chain": ["101", "102", "103"],
    }]


@pytest.mark.parametrize(("route", "wrong_target"), [
    ("retained_noncurrent", "103"), ("redirected_correct", "101"),
])
def test_the_other_end_of_the_chain_cannot_supply_the_selected_target(route, wrong_target):
    with pytest.raises(ValueError):
        index.field_witnesses(original(route, wrong_target))


def test_original_keeps_distinct_lpsn_roles_pointers_and_source_digests():
    row = original("retained_noncurrent", "101")
    same = "10.1000/Same"
    source = {
        "raw_digest": "c" * 64,
        "lpsn": {
            "sha256": "d" * 64, "publication_doi": same, "ijsem_list_doi": "10.1000/MainList",
            "emendations": [
                {"index": 0},
                {"index": 1, "publication_doi": same, "ijsem_list_doi": "10.1000/EmendList"},
            ],
        },
    }
    with closing(sqlite3.connect(":memory:")) as db, closing(sqlite3.connect(":memory:")) as parent:
        db.executescript(index.SCHEMA)
        parent.executescript(reviewer.SCHEMA)
        index.add_original(db, parent, {}, row, source)
        rows = db.execute("""
            SELECT role,item,doi,spelling,source_pointer,source_sha256
            FROM roles WHERE ordinal=? ORDER BY role,item
        """, (row["ordinal"],)).fetchall()
    assert rows == [
        ("bacdive_name_field", 0, index.DATABASE_WORK, index.DATABASE_WORK,
         "/18/Reference/2/doi~1url", "c" * 64),
        ("emendation", 1, same.lower(), same, "/emendations/1/publication_doi", "d" * 64),
        ("emendation_list", 1, "10.1000/emendlist", "10.1000/EmendList",
         "/emendations/1/ijsem_list_doi", "d" * 64),
        ("nomenclatural_list", 0, "10.1000/mainlist", "10.1000/MainList",
         "/ijsem_list_doi", "d" * 64),
        ("taxon_publication", 0, same.lower(), same, "/publication_doi", "d" * 64),
    ]


def test_m5_requires_a_native_or_m5_external_measurement_to_report_absence(tmp_path):
    keys = ["10.1000/" + name for name in ("native", "external", "m1-only", "outside")]
    native, external, m1_only, outside = keys
    row = original("redirected_correct", "103")
    source = {
        "raw_digest": "c" * 64,
        "lpsn": {
            "sha256": "d" * 64, "publication_doi": native, "ijsem_list_doi": external,
            "emendations": [{"index": 0, "publication_doi": m1_only, "ijsem_list_doi": outside}],
        },
    }
    with closing(sqlite3.connect(":memory:")) as db, closing(sqlite3.connect(":memory:")) as parent:
        db.executescript(index.SCHEMA)
        parent.executescript(reviewer.SCHEMA)
        index.add_original(db, parent, {}, row, source)
        for n, doi in enumerate((native, external, m1_only, index.DATABASE_WORK), start=1):
            parent.execute("INSERT INTO works VALUES(?,?,?,?,?,?,?,?,?)",
                           (doi, n, int(doi == index.DATABASE_WORK), int(doi == native),
                            "test", 0, 0, 0, "{}"))
        parent.executemany("INSERT INTO holdings VALUES(?,?,?,?,?,?,?,?)", [
            ("m5", index.DATABASE_WORK, "verified_local_bytes", "pdf", "1" * 64, "2" * 64,
             50, "2026-12-12T08:00:00Z"),
            ("m1", native, "verified_local_bytes", "fulltext", "3" * 64, "4" * 64,
             70, "2026-12-12T08:00:00Z"),
        ])
        parent.executemany("INSERT INTO external_lookup VALUES(?,?,?,?,?,?)", [
            ("m5", external, "1001", 0, 0, "2026-12-12T05:00:00Z"),
            ("m1", m1_only, "1002", 0, 0, "2026-12-12T03:00:00Z"),
        ])
        index.add_works(db, parent, {}, tmp_path)
        measured = {doi: (scope, body) for doi, scope, body in db.execute(
            "SELECT doi,m5_lookup_scope,m5_verified_body FROM works"
        )}
    assert measured == {
        index.DATABASE_WORK: ("native_08_utc", 1),
        native: ("native_08_utc", 0), external: ("external_05_utc", 0),
        m1_only: ("unmeasured", None), outside: ("unmeasured", None),
    }
