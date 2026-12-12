"""Regression checks for distinct physical originals per DOI and record, 2026-12-12."""

import sys
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from index_bacdive_work_occurrences_20261212 import (  # noqa: E402
    WORK_COLUMNS,
    populations,
    tabulate,
)


def test_overlapping_roles_repeated_locators_and_census_cursors(tmp_path):
    bridge = tmp_path / "locators.parquet"
    pq.write_table(
        pa.table(
            {
                "bacdive_id": [19, 19, 19, 23],
                "row_number": [10, 10, 12, 3],
                "occurrence_id": ["occ10", "occ10", "occ12", "occ3"],
            }
        ),
        bridge,
    )
    entries = [{"ordinal": 10, "occurrence_id": "occ10"}, {"ordinal": 3, "occurrence_id": "occ3"}]
    with duckdb.connect() as db:
        population = populations(db, str(bridge), entries, None)
    with duckdb.connect() as db:
        assert populations(db, str(bridge), entries, [23]) == {23: (1, 1, 3, None)}
    ids = {0: 19, 1: 23}
    links = {
        "work-a": {0: {"bibliography_doi", "reference_doi"}, 1: {"record_numbered_title"}},
        "work-b": {1: {"record_numbered_title"}},
    }
    works, records, totals = tabulate(list(links), ids, links, population)
    a, b = [dict(zip(WORK_COLUMNS, row, strict=True)) for row in works]
    assert (a["eligible_originals"], a["in_census766"], a["outside_census766"]) == (3, 2, 1)
    assert (a["first_ordinal"], a["first_outside_ordinal"], a["first_outside_bacdive_id"]) == (
        3,
        12,
        19,
    )
    assert (a["reference_doi"], a["bibliography_doi"], a["record_numbered_title"]) == (2, 2, 1)
    assert b["first_outside_ordinal"] is None and b["first_outside_bacdive_id"] is None
    assert len(records) == 3
    assert totals["eligible_originals_with_any_work"] == 3
    assert totals["originals_newly_reachable_through_external_work"] == 1
    assert totals["work_original_pairs"] == 4

    with duckdb.connect() as db, pytest.raises(ValueError, match="Census occurrence differs"):
        populations(db, str(bridge), [{"ordinal": 3, "occurrence_id": "wrong"}], None)
