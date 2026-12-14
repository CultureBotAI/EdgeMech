"""Synthetic sign, indexed-alias and nested cohort checks for the physical EC report."""

import csv
import sqlite3
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from report_bacdive_ec_field_citations import (  # noqa: E402
    import_cohort,
    join_rows,
    validate_population,
    write_counts,
)


@pytest.fixture
def db():
    with duckdb.connect() as db:
        db.execute("""
            CREATE TABLE ec_rows AS SELECT * FROM (VALUES
              (1,'EC:a','METPO:2000302'), (2,'EC:a','METPO:2000303'),
              (3,'EC:b','METPO:2000303'), (4,'EC:b','METPO:2000303')) e(ordinal,object,predicate);
            CREATE TABLE ordinal_status AS SELECT * FROM (VALUES (1,15),(2,255),(3,3),(4,3))
              s(ordinal,status);
            CREATE TABLE cases AS SELECT * FROM (VALUES
              (1,'occ1','hash1','m1_only_six_axis','METPO:2000302','infores:bacdive',12),
              (2,'occ2','hash2','authored','METPO:2000303','infores:bacdive',252))
                c(o,occ,h,role,pred,src,expected_flags);
            CREATE TABLE field_citations AS SELECT * FROM (VALUES
              (1,'early','article','occ1','hash1'), (1,'article','article','occ1','hash1'),
              (2,'article','article','occ2','hash2'), (3,'other','other','occ3','hash3'))
                f(ordinal,literal_doi,indexed_work,occurrence_id,row_sha256);
            CREATE TABLE strict_pairs AS SELECT * FROM (VALUES
              (1,'early','article','occ1','hash1')) d(o,doi,work,occ,h)
        """)
        yield db


def report(tmp_path, db, keys):
    path = tmp_path / "out.tsv"
    write_counts(db, path, keys)
    with path.open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def test_polarity_literal_aliases_and_membership(tmp_path, db):
    join_rows(db, None)
    (row,) = report(tmp_path, db, ())
    assert [
        row[k]
        for k in (
            "physical_originals",
            "positive",
            "negative",
            "cited_originals",
            "literal_pairs",
            "literal_keys",
            "indexed_works",
            "indexed_pairs",
        )
    ] == ["4", "1", "3", "3", "4", "3", "2", "3"]
    assert [
        row[k]
        for k in (
            "mixed_literal_pairs",
            "mixed_strict_pairs",
            "m1_six_axis_literal_pairs",
            "public_m5_literal_pairs",
            "registered_m5_literal_pairs",
            "registered_m5_strict_pairs",
        )
    ] == ["3", "1", "2", "1", "1", "0"]


def test_one_original_can_have_two_literal_links_on_one_work(tmp_path, db):
    join_rows(db, 1)
    (row,) = report(tmp_path, db, ("object", "indexed_work"))
    assert (row["object"], row["literal_dois"], row["indexed_pairs"]) == (
        "EC:a",
        "article|early",
        "1",
    )
    assert (row["mixed_strict_pairs"], row["public_m5_originals"]) == ("1", "0")


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE cases SET h='other' WHERE o=1",
        "UPDATE strict_pairs SET work='other' WHERE o=1",
        "UPDATE ordinal_status SET status=3 WHERE ordinal=1",
        "UPDATE ordinal_status SET status=79 WHERE ordinal=1",
        "UPDATE ordinal_status SET status=7 WHERE ordinal=1",
        "UPDATE ordinal_status SET status=63 WHERE ordinal=2",
        "INSERT INTO field_citations SELECT * FROM field_citations WHERE ordinal=2",
        "INSERT INTO field_citations VALUES (3,'second','second','different','different')",
        "UPDATE field_citations SET indexed_work='  ' WHERE ordinal=3",
        "UPDATE field_citations SET occurrence_id='  ' WHERE ordinal=3",
    ],
)
def test_reject_inconsistent_physical_source(db, change):
    db.execute(change)
    with pytest.raises(ValueError, match="identity"):
        join_rows(db, None)


def test_cutoff_and_full_ordinal_population_before_selection(db):
    with sqlite3.connect(":memory:") as cohort:
        cohort.executescript("CREATE TABLE ph(o INTEGER); INSERT INTO ph VALUES (1),(2);")
        validate_population(db, cohort, 2, (4, 4, 1, 4, 4))
        with pytest.raises(ValueError, match="cutoff"):
            validate_population(db, cohort, 999999, (4, 4, 1, 4, 4))
        db.execute("UPDATE ordinal_status SET ordinal=3 WHERE ordinal=2")
        with pytest.raises(ValueError, match="ordinal"):
            validate_population(db, cohort, 2, (4, 4, 1, 4, 4))


def test_host_membership_requires_same_physical_identity_and_role(db):
    with sqlite3.connect(":memory:") as cohort:
        cohort.executescript("""
            CREATE TABLE ph(o,occ,h,role);
            CREATE TABLE pub(o,occ,h,role);
            CREATE TABLE reg(o,occ,h,role);
            INSERT INTO ph VALUES(1,'occ','hash','historical_only');
            INSERT INTO pub VALUES(1,'occ','different','historical_only');
        """)
        with pytest.raises(ValueError, match="nested membership"):
            import_cohort(db, cohort)
