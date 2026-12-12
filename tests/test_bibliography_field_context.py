"""A repeated record locator is one original, while two items remain two source claims."""

import runpy
from pathlib import Path

import duckdb
import pyarrow as pa
import pytest

READER = runpy.run_path(str(Path(__file__).resolve().parents[1]
                            / "scripts/adhoc/trace_bibliography_field_context_20261212.py"))


def test_record_context_is_separate_from_field_work_match():
    def item(bid, pointer, doi):
        values = dict.fromkeys(READER["ITEM_COLUMNS"], "")
        return {**values, "bid": str(bid), "item_pointer": pointer, "v10_attributed_doi": doi}

    items = [item(9, "/0/item/0", "example"), item(9, "/0/item/1", ""),
             item(10, "/1/item/0", "another")]
    locators = pa.table({"bacdive_id": [9, 9, 9, 9], "row_number": [45, 45, 45, 99],
                         "occurrence_id": ["one", "one", "one", "two"],
                         "locator_role": ["subject", "publications", "subject", "publications"]})
    read = READER["context_rows"]
    rows = list(read(items, locators, {45: ("one", "authored")}, {(45, "example")}))
    assert [r[7:] for r in rows] == [
        (45, "one", "publications|subject", "authored", "1"),
        (99, "two", "publications", "", ""),
        (45, "one", "publications|subject", "authored", ""),
        (99, "two", "publications", "", ""), ("", "", "", "", ""),
    ]
    with pytest.raises(ValueError, match="Occurrence identity differs at 45"):
        list(read(items, locators, {45: ("wrong", "authored")}, set()))


def test_summary_rejects_an_incomplete_export(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    reader = Path(READER["__file__"])
    summary = reader.with_name("summarize_bibliography_field_context_20261212.sql")
    header = "\t".join(READER["OUTPUT_COLUMNS"])
    (tmp_path / "items.tsv").write_text(header + "\n", encoding="utf-8")
    with duckdb.connect() as database:
        with pytest.raises(duckdb.Error, match="Expected the complete dated"):
            database.execute(summary.read_text()).fetchall()
