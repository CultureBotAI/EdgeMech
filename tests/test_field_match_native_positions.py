"""Synthetic regression cases for the full native-position reconciliation, #1616, 2026-12-13."""

import csv
import gzip
import importlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


def write_table(path, columns, rows):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", encoding="utf-8", newline="") as stream:
        table = csv.writer(stream, delimiter="\t", lineterminator="\n")
        table.writerow(columns.split())
        table.writerows(rows)


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("field_match_native_positions")
    paths = {
        k: tmp_path / name
        for k, name in [
            ("mentions", "mentions.parquet"),
            ("witnesses", "witnesses.parquet"),
            ("pmid_items", "sidecar.tsv.gz"),
            ("pmid_inventory", "inventory.json.gz"),
            ("roster", "work.tsv.gz"),
        ]
    }
    pq.write_table(pa.table({"record_index": [0, 1], "bacdive_id": [27, 34]}), paths["witnesses"])
    fields = [
        "record_index",
        "bacdive_id",
        "pointer",
        "start_char",
        "end_char",
        "role",
        "normalized_doi",
        "raw_token",
    ]
    a, b, c = "10.1234/a", "10.1234/b", "10.1234/c"
    literal = [
        [0, 27, "/0/Reference/2/doi~1url", 0, 9, "reference_doi", a, "10.1234/A"],
        [0, 27, "/0/Reference/2/doi~1url", 23, 32, "reference_doi", a, a],
        [1, 34, "/1/Reference/3/doi~1url", 0, 9, "reference_doi", b, b],
        [1, 34, "/1/External links/literature/4/DOI", 0, 9, "bibliography_doi", b, b],
    ]
    pq.write_table(
        pa.Table.from_pylist([dict(zip(fields, row)) for row in literal]), paths["mentions"]
    )
    sidecar = [
        ["/0/External links/literature/1", 27, "bibliography", "123", a],
        ["/1/Reference/7", 34, "reference", "456", ""],
    ]
    side_cols = "item_pointer v11_bacdive_id native_role pmid v11_effective_doi"
    write_table(paths["pmid_items"], side_cols, sidecar)
    native = [
        {"item": ptr, "bacdive_id": rid, "source_role": role, "pmids": [pmid]}
        for ptr, rid, role, pmid, _ in sidecar
    ]
    with gzip.open(paths["pmid_inventory"], "wt", encoding="utf-8") as stream:
        json.dump({"rows": native}, stream)
    roster_cols = (
        "doi literal_numbered_reference_mentions literal_bibliography_mentions "
        "v11_pmid_only_numbered_reference_items v11_pmid_only_bibliography_items "
        "numbered_title_items numbered_title_pointer numbered_title_attributed_pmid"
    )
    roster = [
        [a, 2, 0, 0, 1, 0, "", ""],
        [b, 1, 1, 0, 0, 0, "", ""],
        [c, 0, 0, 0, 0, 1, "/1/Reference/9", "789"],
    ]
    write_table(paths["roster"], roster_cols, roster)
    positions = [
        [idx, rid, "literal", ptr, start, end, role, doi, token, ""]
        for idx, rid, ptr, start, end, role, doi, token in literal
    ]
    positions.extend(
        [int(ptr.split("/")[1]), rid, "pmid_item", ptr, "", "", role, doi, "", pmid]
        for ptr, rid, role, pmid, doi in sidecar
    )
    positions.append([1, 34, "title_item", "/1/Reference/9", "", "", "reference", c, "", "789"])

    def verify():
        result = tmp_path / "positions.tsv"
        write_table(
            result,
            "raw_index bacdive_id series pointer start_char end_char source_role "
            "doi raw_doi_spelling pmid",
            positions,
        )
        mod.verify_position_sources(result, paths)

    return verify, positions, paths, native, roster, roster_cols, sidecar, side_cols


def test_complete_positions_with_distinct_spans(sample):
    sample[0]()


@pytest.mark.parametrize(
    "change", ["duplicate", "missing", "doi_swap", "raw_token", "pmid", "title_id"]
)
def test_invalid_export(sample, change):
    verify, positions, *_ = sample
    if change == "duplicate":
        positions[1] = positions[0].copy()
    elif change == "missing":
        positions.pop(5)
    elif change == "doi_swap":
        positions[0][7], positions[2][7] = positions[2][7], positions[0][7]
    elif change == "raw_token":
        positions[0][8] = positions[0][7]
    elif change == "pmid":
        positions[5][-1] = "457"
    else:
        positions[-1][1] = 27
    with pytest.raises(ValueError, match="exported position"):
        verify()


@pytest.mark.parametrize(
    "change", ["raw_duplicate", "raw_missing", "sidecar_duplicate", "sidecar_missing"]
)
def test_native_items_and_sidecar_are_complete_and_unique(sample, change):
    verify, _, paths, native, _, _, sidecar, cols = sample
    if change.startswith("raw"):
        native[:] = [native[0], native[0]] if change == "raw_duplicate" else native[:1]
        with gzip.open(paths["pmid_inventory"], "wt", encoding="utf-8") as stream:
            json.dump({"rows": native}, stream)
    else:
        write_table(
            paths["pmid_items"], cols, sidecar[:1] * (2 if change == "sidecar_duplicate" else 1)
        )
    with pytest.raises(ValueError, match="native|sidecar"):
        verify()


def test_count_preserving_role_swap_between_dois(sample):
    verify, _, paths, _, roster, cols, *_ = sample
    roster[0][2], roster[1][2] = roster[1][2], roster[0][2]
    write_table(paths["roster"], cols, roster)
    with pytest.raises(ValueError, match="Roster role frequency"):
        verify()


def test_numbered_title_overlapping_native_literal(sample):
    verify, _, paths, _, roster, cols, *_ = sample
    roster[2][-2] = "/1/Reference/3"
    write_table(paths["roster"], cols, roster)
    with pytest.raises(ValueError, match="overlapping attributed item"):
        verify()
