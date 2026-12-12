"""Regression checks for cited-record witnesses and compulsory-record bounds."""

import hashlib
import importlib
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest


@pytest.fixture
def select_records(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("cover_bacdive_citation_records_20261212").select_records


def test_existing_record_gets_credit_for_shared_doi_before_selecting_more(select_records):
    links = {
        "already": {1, 2},
        "singleton": {3},
        "on_required": {3, 4},
        "left": {4, 5},
        "right": {5, 6},
    }
    required, greedy, summary, packed = select_records(links, {1})
    assert required == [3]
    assert greedy == [5]
    assert packed == ["left"]
    assert summary == {
        "keys_already_represented": 1,
        "keys_without_existing_record": 4,
        "single_record_keys_still_outside": 1,
        "required_additional_records": 1,
        "remaining_keys_after_required_records": 2,
        "additional_greedy_records_beyond_required": 1,
        "disjoint_residual_keys": 1,
        "additional_record_lower_bound": 2,
        "constructive_additional_record_upper_bound": 2,
    }


def test_ties_use_numeric_record_and_remove_all_shared_keys(select_records):
    required, greedy, counts, packing = select_records(
        {"a": {31, 7}, "b": {7, 31}, "c": {8, 42}}, set()
    )
    assert required == []
    assert greedy == [7, 8]
    assert counts["constructive_additional_record_upper_bound"] == 2
    assert set(packing) == {"a", "c"}
    assert select_records({"a": {31, 7}}, {31})[:2] == ([], [])


def test_bridge_replacement_cannot_change_verified_witnesses(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    reader = importlib.import_module("cover_bacdive_citation_records_20261212")
    path = tmp_path / "bridge.parquet"

    def write(occurrence):
        data = {"row_number": [21], "bacdive_id": [7], "occurrence_id": [occurrence]}
        pq.write_table(pa.table(data), path)

    write("original")
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    bridge = reader.verified_bridge(path, expected)
    with duckdb.connect() as db:
        assert reader.bridge_rows(db, bridge, [21]) == {21: (7, "original")}
        write("replacement")
        assert reader.bridge_rows(db, bridge, [21]) == {21: (7, "original")}
    with pytest.raises(ValueError):
        reader.verified_bridge(path, expected)
