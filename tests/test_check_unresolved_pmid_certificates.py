"""Independently reject incomplete or non-disjoint physical witness certificates."""

import importlib
from pathlib import Path

import duckdb
import pytest


@pytest.mark.parametrize("fault", [None, "overlap", "missing", "non-neighbor", "unused", "represented"])
def test_physical_certificate(monkeypatch, fault):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    verifier = importlib.import_module("check_unresolved_pmid_certificates")
    neighbors = {1: {10, 11}, 2: {10, 20}, 3: {20, 21}, 4: {30}, 5: set()}
    cert = {
        "represented_pmids": [4], "without_eligible_original": [5], "reachable_missing_pmids": 3,
        "lower_bound": 2, "upper_bound": 2, "minimum_for_reachable_proved": True,
        "disjoint_neighborhood_pmids": [1, 3], "selected_ordinals": [10, 20],
        "pmid_to_selected_ordinal": {"1": 10, "2": 10, "3": 20},
    }
    if fault == "overlap":
        cert["disjoint_neighborhood_pmids"] = [1, 2]
    if fault == "missing":
        del cert["pmid_to_selected_ordinal"]["2"]
    if fault == "non-neighbor":
        cert["pmid_to_selected_ordinal"]["3"] = 10
    if fault == "unused":
        cert["selected_ordinals"].append(21)
    if fault == "represented":
        cert["represented_pmids"] = [3]
    if fault:
        with pytest.raises(ValueError):
            verifier.check_cohort(cert, neighbors, {4})
    else:
        result = verifier.check_cohort(cert, neighbors, {4})
        assert result["lower_neighborhood_ordinals"] == 4
        assert result["minimum_proved"]


@pytest.mark.parametrize("pmid,role,line", [
    ("07", "reference", "2"), ("7.4", "reference", "2"), (None, "reference", "2"),
    ("7", "other", "2"), ("7", None, "2"), ("7", "bibliography", "01"), ("7", "reference", "1"),
])
def test_check_complete_observations_before_pilot(monkeypatch, pmid, role, line):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    verifier = importlib.import_module("check_unresolved_pmid_certificates")
    with duckdb.connect() as db:
        db.execute("CREATE TABLE build_info AS SELECT 1123 AS review_cutoff, NULL AS pilot_ordinal")
        db.execute("CREATE TABLE unresolved_source_reports(pmid VARCHAR,native_role VARCHAR,native_data_line VARCHAR)")
        db.executemany("INSERT INTO unresolved_source_reports VALUES (?,?,?)",
                       [("13", "bibliography", "1"), (pmid, role, line)])
        with pytest.raises(ValueError, match="invalid unresolved source"):
            verifier.verify(db, {"review_cutoff": 1123, "pilot_pmid": 13})


def test_distinct_positions_of_one_pmid(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    verifier = importlib.import_module("check_unresolved_pmid_certificates")
    cert = {
        "represented_positions": [], "without_eligible_original": [], "reachable_missing_positions": 2,
        "lower_bound": 2, "upper_bound": 2, "minimum_for_reachable_proved": True,
        "disjoint_neighborhood_positions": [41, 42], "selected_ordinals": [1, 2],
        "position_to_selected_ordinal": {"41": 1, "42": 2},
    }
    report = {"review_cutoff": 1123, "pilot_pmid": 7, "unresolved_positions": 2,
              "eligible_original_position_pairs": 2,
              "cohorts": dict.fromkeys(["combined", "public_m5", "registered_m5"], cert)}
    with duckdb.connect() as db:
        db.execute("""
            CREATE TABLE build_info AS SELECT 1123 AS review_cutoff, NULL AS pilot_ordinal;
            CREATE TABLE unresolved_source_reports AS FROM (VALUES
                ('7','41','reference',10),('7','42','bibliography',20)) t(pmid,native_data_line,native_role,bacdive_id);
            CREATE TABLE record_locators AS FROM (VALUES (10,1),(20,2)) t(bacdive_id,ordinal);
            CREATE TABLE ordinal_status AS FROM (VALUES (1,3),(2,3)) t(ordinal,status);
        """)
        result = verifier.verify(db, report, "position")
        assert result["positions"] == 2 and result["cohorts"]["combined"]["selected_ordinals"] == 2
        with pytest.raises(ValueError, match="target scope"):
            verifier.verify(db, report, "pmid")
