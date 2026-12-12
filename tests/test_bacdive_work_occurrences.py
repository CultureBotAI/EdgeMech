"""Regression checks for distinct physical originals per DOI and record, 2026-12-12."""

import sys
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import index_bacdive_work_occurrences_20261212 as index  # noqa: E402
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
    assert totals["doi_key_original_pairs"] == 4
    grouped = index.reconciled_counts(ids, links, population, {"work-b": "work-a"})
    assert grouped["work_groups_after_documented_aliases"] == 1
    assert grouped["work_group_original_pairs_after_documented_aliases"] == 3

    with duckdb.connect() as db, pytest.raises(ValueError, match="Census occurrence differs"):
        populations(db, str(bridge), [{"ordinal": 3, "occurrence_id": "wrong"}], None)


@pytest.mark.parametrize("damaged", ["pilot-work.tsv", "pilot-records.tsv"])
def test_damaged_pilot_stops_before_unrestricted_queries(tmp_path, monkeypatch, damaged):
    (tmp_path / "pilot-work.tsv").write_bytes(b"work")
    (tmp_path / "pilot-records.tsv").write_bytes(b"records")
    (tmp_path / damaged).write_bytes(b"changed")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "index",
            "--root",
            str(tmp_path),
            "--out",
            str(tmp_path),
            "--verified-pilot",
            str(tmp_path),
        ],
    )
    monkeypatch.setattr(index, "read_snapshot", lambda *args: None)
    monkeypatch.setattr(index, "data_inputs", lambda *args: ([index.CONTROL], [], [], {}, {}))
    monkeypatch.setattr(index, "sources", lambda *args: ("mentions", "witnesses", "bridge", {}))
    calls = []

    def collect(db, mentions, witnesses, bridge, entries, external, selected):
        calls.append(selected)
        return {}, {}, {}

    monkeypatch.setattr(index, "collect", collect)
    monkeypatch.setattr(index, "control_bytes", lambda *args: (b"work", b"records"))
    with pytest.raises(ValueError, match="Persisted journal pilot differs"):
        index.main()
    assert calls == [index.CONTROL]


def test_other_pilot_uses_its_own_records_and_cutoff(monkeypatch):
    seen = []
    ids = {5: 17, 7: 23}
    links = {"example": {7: {"record_pmid_only_bibliography"}}, "second": {5: {"reference_doi"}}}
    monkeypatch.setattr(index, "work_records", lambda *args: (ids, links))

    def populations(db, bridge, entries, subset):
        seen.append(subset)
        return {23: (5, 1, 12, 15)}

    monkeypatch.setattr(index, "populations", populations)
    pilot = index.collect(None, None, None, None, [], {}, "example")
    works, records = index.control_bytes(*pilot, "example", 3)
    assert seen == [[23]]
    assert b"in_census3\toutside_census3" in works.splitlines()[0]
    assert b"in_census3" in records.splitlines()[0]
    assert works.splitlines()[1].split(b"\t")[:5] == [b"example", b"1", b"5", b"1", b"4"]
    assert records.splitlines()[1].split(b"\t")[:3] == [b"example", b"7", b"23"]
    assert len(works.splitlines()) == len(records.splitlines()) == 2
    with pytest.raises(ValueError, match="Pilot DOI has no source records"):
        index.collect(None, None, None, None, [], {}, "absent")
    assert seen == [[23]]


@pytest.mark.parametrize("replace_member", [False, True])
def test_valid_alternate_pilot_does_not_mask_changed_journal_control(monkeypatch, replace_member):
    control = {i: {"record_pmid_only_bibliography"} for i in (5080, 12588, 14416, 60524)}
    if replace_member:
        control[999] = control.pop(5080)
    else:
        control[5080] = {"reference_doi"}
    links = {index.CONTROL: control, "alternate": {42: {"bibliography_doi"}}}
    ids = {i: i for i in (*control, 42)}

    def work_records(db, mentions, witnesses, external, selected):
        return ids, links if selected is None else {selected: links[selected]}

    monkeypatch.setattr(index, "work_records", work_records)
    monkeypatch.setattr(index, "populations", lambda *args: {})
    index.collect(None, None, None, None, [], {}, "alternate")
    with pytest.raises(ValueError, match="Journal control changed"):
        index.collect(None, None, None, None, [], {}, None)


def test_verified_parquet_reopen_survives_source_replacement(tmp_path):
    input_file = tmp_path / "source.parquet"
    private = tmp_path / "private"
    private.mkdir()
    input_file.write_bytes(b"original")
    snapshot = index.checked_parquet(input_file, index.fingerprint(input_file), private)
    input_file.write_bytes(b"replacement")
    assert Path(snapshot).read_bytes() == b"original"
