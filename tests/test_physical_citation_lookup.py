"""Cover unresolved references, excluded originals and later review flags. 2026-12-14."""

import hashlib
import csv
import importlib
import json
import sqlite3
from pathlib import Path

import duckdb
import pytest


def load_helpers(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("build_physical_citation_lookup")


def test_record_context_retains_unresolved_and_does_not_create_field_links(monkeypatch):
    module = load_helpers(monkeypatch)
    with duckdb.connect() as db:
        db.execute("""
            CREATE TABLE ordinal_status AS FROM (VALUES (1,3),(2,3),(3,1),(4,3)) s(ordinal,status);
            CREATE TABLE record_locators AS FROM (VALUES (1,'id1',20,['subject','publications']),
                (2,'id2',21,['subject'])) b(ordinal,occurrence_id,bacdive_id,locator_roles);
            CREATE TABLE native_positions AS FROM (VALUES (10,20,'/0','reference',NULL,'a','A'),
                (11,20,'/1','bibliography','42',NULL,NULL), (12,21,'/2','bibliography','42',NULL,NULL))
                p(data_line,bacdive_id,pointer,native_role,pmid,doi,indexed_work);
            ALTER TABLE native_positions ADD COLUMN raw_doi_spelling VARCHAR;
            CREATE TABLE field_citations AS FROM (VALUES (4,'id4','z')) f(ordinal,occurrence_id,literal_doi);
            CREATE TABLE unresolved_source_reports AS FROM (VALUES ('11','20','/1','bibliography','42'),
                ('12','21','/2','bibliography','42'))
                t(native_data_line,bacdive_id,item_pointer,native_role,pmid);
        """)
        db.execute(Path(module.__file__).with_suffix(".sql").read_text())
        assert db.execute(
            "SELECT ordinal,data_line FROM unresolved_context ORDER BY ordinal"
        ).fetchall() == [(1, 11), (2, 12)]
        assert db.execute("""
            SELECT physical_ordinals,eligible_non_subclass,qualified_field_pairs,
                   originals_with_unresolved_positions,originals_with_only_unresolved_positions,
                   assigned_position_original_pairs,unresolved_position_original_pairs
            FROM coverage_summary
        """).fetchone() == (4, 3, 1, 2, 1, 1, 2)
        assert db.execute(
            "SELECT native_literal_doi_keys,effective_doi_keys FROM coverage_summary"
        ).fetchone() == (0, 1)
        db.execute("DELETE FROM record_locators")
        assert db.execute("""
            SELECT originals_with_assigned_positions,originals_with_unresolved_positions,
                   originals_with_only_unresolved_positions FROM coverage_summary
        """).fetchone() == (0, 0, 0)


def test_successor_must_preserve_physical_eligibility(tmp_path, monkeypatch):
    mod = load_helpers(monkeypatch)
    baseline = bytes([3, 1])
    manifest = tmp_path / "manifest.json"
    cohort_path = tmp_path / "cohort.sqlite"
    cohort = sqlite3.connect(cohort_path)
    try:
        cohort.execute("CREATE TABLE cohort(co,o,role)")
        cohort.executemany(
            "INSERT INTO cohort VALUES ('combined',?,?)", [(1, "authored"), (2, "historical_only")]
        )
        cohort.commit()
    finally:
        cohort.close()

    def status_input(values):
        payload = bytes(values)
        (tmp_path / "coverage.bin").write_bytes(payload)
        info = {
            "format": "edgemech-non-subclass-review-index/v1",
            "bits": mod.BITS,
            "first_ordinal": 1,
            "release_sha256": mod.RELEASE_SHA,
            "source_eligibility_sha256": mod.SCOPE_SHA,
            "status_bytes": len(values),
            "verified_cohort_originals": 2,
            "cohort_sha256": hashlib.sha256(cohort_path.read_bytes()).hexdigest(),
            "status_sha256": hashlib.sha256(payload).hexdigest(),
        }
        manifest.write_text(json.dumps(info))
        return hashlib.sha256(manifest.read_bytes()).hexdigest()

    assert mod.review_status(baseline, manifest, status_input([15, 1]))[:2] == (bytes([15, 1]), 2)
    with pytest.raises(ValueError, match="withdraws"):
        mod.review_status(bytes([63, 1]), manifest, status_input([15, 1]))
    with pytest.raises(ValueError, match="eligibility"):
        mod.review_status(baseline, manifest, status_input([15, 3]))
    with pytest.raises(ValueError, match="digest"):
        mod.review_status(baseline, manifest, "0" * 64)
    cohort = sqlite3.connect(cohort_path)
    try:
        cohort.execute("INSERT INTO cohort VALUES ('registered',1,'authored')")
        cohort.commit()
    finally:
        cohort.close()
    with pytest.raises(ValueError, match="nesting"):
        mod.review_status(baseline, manifest, status_input([207, 1]))


@pytest.mark.parametrize("fault", [
    None, "worksheet digest", "duplicated", "occurrence", "bibliography", "wrong record",
    "other article", "out of scope", "manifest digest",
])
def test_trusted_numbered_field_binding(tmp_path, monkeypatch, fault):
    mod = load_helpers(monkeypatch)
    digest = "a" * 64
    physical = mod.occurrence_id(
        manifest_sha256=mod.MANIFEST_SHA, member="merged-kg_edges.tsv", member_sha256=mod.RELEASE_SHA,
        row_number=1, row_sha256=digest,
    )
    row = {
        "ordinal": 1, "occurrence_id": physical, "row_sha256": digest, "bacdive_id": 42,
        "field_pointer": "/10/Morphology/field", "field_reference": "7",
        "numbered_doi_pointer": "/10/Reference/1/doi~1url",
        "literal_doi": "10.1234/early", "indexed_work": "10.1234/article",
    }
    sheet = tmp_path / "field-pairs.tsv"
    if fault == "occurrence":
        row["row_sha256"] = "b" * 64
    with sheet.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(row), delimiter="\t")
        writer.writeheader()
        writer.writerow(row)
        if fault == "duplicated":
            writer.writerow(row)
    sha = hashlib.sha256(sheet.read_bytes()).hexdigest()
    manifest = tmp_path / "HANDOFF.sha256"
    manifest.write_text(f"{sha}  ./field-pairs.tsv\n")
    pin = hashlib.sha256(manifest.read_bytes()).hexdigest()
    if fault == "worksheet digest":
        sheet.write_bytes(sheet.read_bytes() + b"\n")
    if fault == "manifest digest":
        pin = "0" * 64
    with duckdb.connect() as db:
        db.execute("CREATE TABLE ordinal_status AS SELECT 1 AS ordinal, ? AS status",
                   [1 if fault == "out of scope" else 3])
        db.execute("CREATE TABLE record_locators AS SELECT 1 AS ordinal, ? AS occurrence_id, 42 AS bacdive_id",
                   [physical])
        db.execute("""
            CREATE TABLE native_positions AS SELECT ? AS bacdive_id,10 AS raw_index,
                ? AS pointer, ? AS native_role, ? AS doi, ? AS indexed_work
        """, [43 if fault == "wrong record" else 42, row["numbered_doi_pointer"],
              "bibliography_doi" if fault == "bibliography" else "reference_doi",
              row["literal_doi"], "10.1234/other" if fault == "other article" else row["indexed_work"]])
        db.execute("""
            CREATE TABLE field_citations(ordinal INTEGER,occurrence_id VARCHAR,row_sha256 VARCHAR,
                literal_doi VARCHAR,indexed_work VARCHAR,evidence VARCHAR)
        """)
        if fault is not None:
            with pytest.raises(ValueError):
                mod.add_numbered_fields(db, manifest, pin, None)
        else:
            assert mod.add_numbered_fields(db, manifest, pin, 1) == [
                ("numbered_field_manifest", manifest.name, pin),
                ("numbered_field_pairs", sheet.name, sha),
            ]
            assert db.execute("SELECT ordinal,literal_doi,indexed_work,evidence FROM field_citations").fetchall() == [
                (1, row["literal_doi"], row["indexed_work"], "numbered_native_field")
            ]
