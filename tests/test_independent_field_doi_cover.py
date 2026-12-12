"""Regression checks for the independent cover verifier, issue #1556 (2026-12-12)."""

import csv
import gzip
import runpy
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

CHECK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
                           / "audit_field_doi_cover_20261212.py"))


def test_positive_control_requires_physical_witness(tmp_path):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("CREATE TABLE selected(n,urn,sha); CREATE TABLE witnesses(n);")
        with pytest.raises(ValueError, match="physical pilot needs"):
            CHECK["physical"](db, tmp_path, tmp_path, pilot=True)


def test_unmatched_key_rejects_stray_witness_metadata(tmp_path):
    fields = ("scope doi fixed_field_coverage indexed_pairs sole_or_all_pairs already_enrolled_pairs "
              "witness_ordinal occurrence_id row_sha256 selected_family selected_qualification "
              "witness_in_census").split()
    with gzip.open(tmp_path / "work-witnesses.tsv.gz", "wt") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(fields)
        writer.writerow(["all_keys", "a", "other", 0, 0, 0, "", "dangling", "", "", "", ""])
    (tmp_path / "summary.json").write_text("{}")
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE census(n,urn,sha);
            CREATE TABLE count_cache(k,pair_count,strong,enrolled);
            INSERT INTO count_cache VALUES ('a',0,0,0);
            CREATE TABLE roster(k,fixed,either_body,m5_body);
            INSERT INTO roster VALUES ('a','other',0,0);
        """)
        with pytest.raises(ValueError, match="Partial witness"):
            CHECK["compare"](db, tmp_path, None)
