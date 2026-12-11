"""Distinguish source identifiers, rejected links, external DOI roles and release citations."""

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from index_microbedecoder_attribute_citations_20261211 import (  # noqa: E402
    CSV_SHA,
    classify_record,
    digest,
    encoded,
    external_roles,
    verify_pilot,
)


def test_source_id_resolution_keeps_missing_ambiguous_and_held_distinct():
    locator = f"sha256:{CSV_SHA}#record=2"

    def state(cell, matches=(), holds=()):
        return classify_record(locator, "lpsn:7", {2: (cell, "7")}, holds, {20: matches}, {})[2]

    assert state("NA") == "empty_bacdive_id"
    assert state("20,21") == "non_single_decimal_bacdive_id"
    assert state("20", []) == "external_record_missing"
    assert state("20", [12, 13]) == "ambiguous_external_record"
    assert state("20", [12], {(2, "20")}) == "contradicted_id_held"
    assert state("20", [12]) == "unique_external_record"
    assert classify_record(locator, "lpsn:8", {2: ("20", "7")}, {(2, "20")}, {20: [12]}, {"7": "8"}) == (
        2, "", "contradicted_id_held", "accepted_lpsn_subject_match")
    assert classify_record(locator, "lpsn:8", {2: ("20", "7")}, set(), {20: [12]}, {"7": "8"}) == (
        2, "20", "unique_external_record", "accepted_lpsn_subject_match")


def test_full_gate_requires_exact_previous_summary_and_both_files(tmp_path):
    result = {"phase": "pilot", "control": {"source_record": 17}}
    data = encoded(result)
    path = tmp_path / "summary.json"
    path.write_bytes(data)
    outputs = {"originals.tsv.gz": b"physical", "external-record-dois.tsv.gz": b"catalog"}
    for name, value in outputs.items():
        (tmp_path / name).write_bytes(value)
    verify_pilot(tmp_path, digest(data), result, outputs)
    with pytest.raises(ValueError):
        verify_pilot(tmp_path, digest(data), result, {})
    (tmp_path / "originals.tsv.gz").write_bytes(b"changed")
    with pytest.raises(ValueError, match="member differs"):
        verify_pilot(tmp_path, digest(data), result, outputs)
    other = encoded({"phase": "full", "control": result["control"]})
    path.write_bytes(other)
    with pytest.raises(ValueError, match="pilot or output set differs"):
        verify_pilot(tmp_path, digest(other), result, outputs)


def test_typed_external_dois_keep_distinct_work_record_and_role_counts():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE records (record_index INTEGER, bacdive_id INTEGER);
            INSERT INTO records VALUES (1, 20);
            CREATE TABLE doi_occurrences (record_index INTEGER, role TEXT, normalized_doi TEXT);
            INSERT INTO doi_occurrences VALUES (1, 'reference_doi', '10.9999/paper'),
                (1, 'reference_doi','10.9999/paper'), (1,'bibliography_doi','10.9999/paper'),
                (1,'record_doi','10.13145/bacdive20.20240510.9'),
                (1,'record_doi','10.13145/bacdive21.20240510.9');
        """)
        summary, _, _ = external_roles(db, {20: 4})
    assert summary["reference_doi"] == {
        "catalog_mentions": 2, "distinct_dois": 1, "distinct_bacdive_ids": 1, "physical_originals": 4}
    assert summary["bibliography_doi"]["catalog_mentions"] == 1
    assert summary["same_id_record_version_doi"]["distinct_dois"] == 1
    assert summary["record_doi"]["distinct_dois"] == 1
