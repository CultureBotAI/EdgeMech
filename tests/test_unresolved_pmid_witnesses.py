"""Physical witness proofs for unresolved BacDive article identifiers."""

import importlib
from pathlib import Path

import duckdb
import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("unresolved_pmid_witnesses")


def test_physical_neighbors_and_cohort_membership(reader):
    with duckdb.connect(":memory:") as db:
        db.execute("""
            CREATE TABLE native_positions AS SELECT * FROM
                (VALUES ('7',10,NULL),('7',11,NULL),('8',11,NULL),('9',12,NULL),
                        ('10',13,'10.1/x')) p(pmid,bacdive_id,doi);
            CREATE TABLE record_locators AS SELECT * FROM
                (VALUES (10,1),(11,1),(10,2),(12,3)) l(bacdive_id,ordinal);
            CREATE TABLE ordinal_status AS SELECT * FROM
                (VALUES (1,3),(2,15),(3,1)) s(ordinal,status);
        """)
        choices, status = reader.incidence(db, None)
        assert choices == {7: {1, 2}, 8: {1}, 9: set()}
        assert reader.incidence(db, 7)[0] == {7: {1, 2}}
        with pytest.raises(ValueError, match="outside"):
            reader.incidence(db, 10)
    combined = reader.coverage(choices, status, 4)
    assert combined["represented_pmids"] == [7]
    assert combined["without_eligible_original"] == [9]
    assert combined["pmid_to_selected_ordinal"] == {8: 1}
    public = reader.coverage(choices, status, 16)
    assert public["disjoint_neighborhood_pmids"] == [8]
    assert public["pmid_to_selected_ordinal"] == {7: 1, 8: 1}
    assert public["minimum_for_reachable_proved"]


def test_overlapping_neighborhoods_keep_unproved_bounds(reader):
    options = {10: {1, 2}, 11: {2, 3}, 12: {1, 3}}
    result = reader.coverage(options, {1: 3, 2: 3, 3: 3}, 4)
    assert result["lower_bound"] == 1
    assert result["upper_bound"] == 2
    assert not result["minimum_for_reachable_proved"]
    assert all(o in options[p] for p, o in result["pmid_to_selected_ordinal"].items())
