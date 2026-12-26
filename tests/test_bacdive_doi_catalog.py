"""Test the frozen BacDive DOI catalogue and its publication boundary, 2026-12-09."""

import hashlib
import importlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def source(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    catalog = importlib.import_module("catalog_bacdive_dois_20261209")
    reader = importlib.import_module("verify_bacdive_citation_sidecars_20261208")
    records = [
        {"General": {"BacDive-ID": 8, "doi": "10.1234/record-A"}},
        {
            "General": {"BacDive-ID": 9045, "doi": "10.1234/record-B"},
            "Reference": [
                {"@id": "007", "doi/url": "https://doi.org/10.9876/(SICI)<AA>"},
                {"@id": 7, "doi/url": "https://example.org/catalog"},
                {"@id": 9, "doi/url": "10.1234/OTHER"},
                {"@id": 10, "doi/url": "10.1094/ MPMI -19-0181", "pubmed": 16529380},
            ],
            "External links": {"literature": [{"DOI": "10.1234/other"},
                                              {"DOI": "10.1042/", "Pubmed-ID": "12630905"}]},
            "nested": [
                {"@ref": [7, "09", 10]},
                {"~field/value": {"@ref": "007", "literal": "private field contents"}},
            ],
            "note": "Å 10.4321/X. and 10.4321/x",
        },
    ]
    raw = tmp_path / "raw.json"
    data = json.dumps(records, ensure_ascii=False).encode("utf-8")
    raw.write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(catalog, "RAW_SHA", sha)
    monkeypatch.setattr(reader, "RAW_SHA", sha)
    return catalog, raw, records, sha


def test_canary_pointers_context_and_scope(source, tmp_path):
    catalog, raw, records, sha = source
    out = tmp_path / "catalog.sqlite"
    catalog.publish(raw, out, "canary")
    assert out.stat().st_mode & 0o777 == 0o600
    assert b"private field contents" not in out.read_bytes()
    with closing(sqlite3.connect(out)) as db:
        meta = dict(db.execute("SELECT key,value FROM metadata"))
        assert (meta["raw_sha256"], meta["phase"], meta["record_count"],
                meta["input_record_count"], meta["scientific_review_credit"]) == (sha, "canary", "1", "2", "0")
        assert list(db.execute("SELECT * FROM records")) == [(1, 9045)]
        rows = list(db.execute("SELECT pointer,role,raw_token,start_char,end_char,normalized_doi,"
                               "reference_pointer,reference_id FROM doi_occurrences ORDER BY rowid"))
        assert len(rows) == 6
        for pointer, role, token, start, end, key, ref_pointer, ref_id in rows:
            value = records
            for part in pointer[1:].split("/"):
                value = value[int(part)] if isinstance(value, list) else value[part.replace("~1", "/").replace("~0", "~")]
            assert value[start:end] == token
            assert key == token.lower()
            if role == "reference_doi":
                assert pointer == ref_pointer + "/doi~1url"
                assert ref_id in {"7", "9"}
            else:
                assert (ref_pointer, ref_id) == (None, None)
        assert [row[1] for row in rows] == [
            "record_doi", "reference_doi", "reference_doi", "bibliography_doi", "text_candidate", "text_candidate"
        ]
        assert rows[1][2] == "10.9876/(SICI)<AA>"
        assert rows[2][5] == rows[3][5]
        assert rows[4][5] != rows[5][5]
        assert list(db.execute("SELECT reference_id,raw_reference_id,has_doi FROM reference_entries "
                               "ORDER BY pointer")) == [("7", '"007"', 1), ("7", "7", 0), ("9", "9", 1)]
        assert list(db.execute("SELECT owner_pointer,ref_pointer,reference_id FROM field_reference_links "
                               "ORDER BY ref_pointer")) == [
            ("/1/nested/0", "/1/nested/0/@ref/0", "7"),
            ("/1/nested/0", "/1/nested/0/@ref/1", "9"),
            ("/1/nested/1/~0field~1value", "/1/nested/1/~0field~1value/@ref", "7"),
        ]


def test_atomic_publication_and_complete_pin(source, tmp_path):
    catalog, raw, _, _ = source
    out = tmp_path / "catalog.sqlite"
    catalog.publish(raw, out, "full")
    original = out.read_bytes()
    assert catalog.publish(raw, out, "full")["record_count"] == 2
    with pytest.raises(ValueError, match="Existing catalogue differs"):
        catalog.publish(raw, out, "canary")
    assert out.read_bytes() == original
    raw.write_bytes(raw.read_bytes() + b" ")
    with pytest.raises(ValueError, match="differs from the pinned"):
        catalog.publish(raw, tmp_path / "failed.sqlite", "canary")
    assert not (tmp_path / "failed.sqlite").exists()
    assert not list(tmp_path.glob(".bacdive-dois-*"))


@pytest.mark.parametrize("phase", ["full", "canary"])
def test_independent_raw_readback(source, tmp_path, monkeypatch, phase):
    catalog, raw, _, sha = source
    verifier = importlib.import_module("verify_bacdive_doi_catalog_20261209")
    monkeypatch.setattr(verifier, "RAW_SHA", sha)
    out = tmp_path / "catalog.sqlite"
    catalog.publish(raw, out, phase)
    receipt = verifier.verify(raw, out, phase)
    assert receipt["roles"]["record_doi"] == (2 if phase == "full" else 1)
    assert receipt["roles"]["text_candidate"] == 2
    assert receipt["counts"]["field_reference_links"] == 3
    assert receipt["catalog_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    assert receipt["lexical_doi_start_count"] == receipt["counts"]["doi_occurrences"] + 2
    empty, split = receipt["malformed_doi_fields"]
    assert (empty["raw_value"], empty["source_pmid"], empty["attributed_doi"]) == (
        "10.1042/", "12630905", "10.1042/ba20020077",
    )
    assert empty["disposition"] == "empty_suffix"
    assert empty["field_reference_links"] == []
    assert split["pointer"] == "/1/Reference/3/doi~1url"
    assert split["source_reference_id"] == "10"
    assert split["field_reference_links"] == [
        {"owner_pointer": "/1/nested/0", "ref_pointer": "/1/nested/0/@ref/2", "raw_reference_id": 10}
    ]
    assert split["same_id_reference_pointers"] == ["/1/Reference/3"]
    assert split["attribution_status"] == "external_bibliographic_lead"


def test_receipt_rejects_replacement_during_audit(source, tmp_path, monkeypatch):
    catalog, raw, _, sha = source
    verifier = importlib.import_module("verify_bacdive_doi_catalog_20261209")
    monkeypatch.setattr(verifier, "RAW_SHA", sha)
    out = tmp_path / "catalog.sqlite"
    catalog.publish(raw, out, "canary")
    audit = verifier.audit

    def replace_after_read(db, raw, phase):
        result = audit(db, raw, phase)
        replacement = tmp_path / "replacement.sqlite"
        replacement.write_bytes(b"never audited")
        replacement.chmod(0o600)
        replacement.replace(out)
        return result

    monkeypatch.setattr(verifier, "audit", replace_after_read)
    with pytest.raises(ValueError, match="changed during"):
        verifier.verify(raw, out, "canary")


def test_receipt_rejects_live_wal(source, tmp_path, monkeypatch):
    catalog, raw, _, sha = source
    verifier = importlib.import_module("verify_bacdive_doi_catalog_20261209")
    monkeypatch.setattr(verifier, "RAW_SHA", sha)
    out = tmp_path / "catalog.sqlite"
    catalog.publish(raw, out, "canary")
    with closing(sqlite3.connect(out)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        db.execute("CREATE TABLE extra(value)")
        db.commit()
        assert (tmp_path / "catalog.sqlite-wal").stat().st_size > 0
        with pytest.raises(ValueError, match="sidecar"):
            verifier.verify(raw, out, "canary")


def test_unmatched_pmid_cannot_inherit_a_resolution(source):
    _, _, records, _ = source
    verifier = importlib.import_module("verify_bacdive_doi_catalog_20261209")
    record = records[1]
    record["Reference"][3]["pubmed"] = 1
    malformed = []
    verifier.source_rows(1, record, malformed)
    split = next(row for row in malformed if row["raw_value"].startswith("10.1094/"))
    assert split["attribution_status"] == "unresolved"
    assert split["attributed_doi"] is None


@pytest.mark.parametrize("mutation", [
    "UPDATE doi_occurrences SET start_char=start_char+1 WHERE role='text_candidate'",
    "UPDATE doi_occurrences SET reference_id='9' WHERE reference_id='7'",
    "UPDATE reference_entries SET has_doi=1 WHERE has_doi=0",
    "UPDATE field_reference_links SET owner_pointer='/1' WHERE reference_id='7'",
    "DELETE FROM doi_occurrences WHERE role='bibliography_doi'",
    "UPDATE metadata SET value='3' WHERE key='input_record_count'",
])
def test_independent_readback_rejects_mismatches(source, tmp_path, monkeypatch, mutation):
    catalog, raw, _, sha = source
    verifier = importlib.import_module("verify_bacdive_doi_catalog_20261209")
    monkeypatch.setattr(verifier, "RAW_SHA", sha)
    out = tmp_path / "catalog.sqlite"
    catalog.publish(raw, out, "canary")
    with closing(sqlite3.connect(out)) as db:
        db.execute(mutation)
        db.commit()
    with pytest.raises(ValueError, match="differ from raw|count mismatch"):
        verifier.verify(raw, out, "canary")
