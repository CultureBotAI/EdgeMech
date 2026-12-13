"""Regression tests for counting physical originals behind unresolved source items."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/index_unassigned_pmid_occurrences_20261213.py"
)
URN = "urn:kg-microbe:occurrence:v1:"


@pytest.fixture
def inputs(tmp_path):
    positions = tmp_path / "positions.tsv"
    positions.write_text(
        "bacdive_id\tpointer\tpmid\tseries\tdoi\n"
        "11\t/0/a\t20\tpmid_item\t\n"
        "11\t/0/b\t20\tpmid_item\t\n"
        "22\t/1/a\t20\tpmid_item\t\n"
        "11\t/0/c\t30\tpmid_item\t\n"
        "33\t/2/a\t40\tpmid_item\t\n"
        "22\t/1/b\t50\tpmid_item\t10.1234/existing\n"
    )
    bridge = tmp_path / "bridge.parquet"
    with duckdb.connect() as db:
        db.execute(
            "CREATE TABLE bridge (bacdive_id BIGINT, row_number BIGINT, occurrence_id VARCHAR)"
        )
        db.executemany(
            "INSERT INTO bridge VALUES (?, ?, ?)",
            [
                (11, 1, URN + "a" * 64),
                (11, 1, URN + "a" * 64),
                (11, 2, URN + "b" * 64),
                (22, 3, URN + "c" * 64),
            ],
        )
        db.table("bridge").write_parquet(str(bridge))
    eligibility = tmp_path / "eligibility.json"
    eligibility.write_text(
        json.dumps(
            {
                "bridge_sha256": hashlib.sha256(bridge.read_bytes()).hexdigest(),
                "graph_occurrences": {"excluded": {"any_explicit_locator": 0}},
            }
        )
    )
    census = tmp_path / "census.tsv"
    census.write_text(f"2\t{URN}{'b' * 64}\t{'f' * 64}\tauthored\n")
    return dict(positions=positions, bridge=bridge, eligibility=eligibility, census=census)


def run_index(inputs, *options):
    args = [arg for key, path in inputs.items() for arg in (f"--{key}", str(path))]
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, *options], text=True, capture_output=True
    )


def test_repeated_positions_and_locators_count_one_original(inputs):
    full = run_index(inputs)
    assert full.returncode == 0, full.stderr
    rows = list(csv.DictReader(full.stdout.splitlines(), delimiter="\t"))
    assert [row["pmid"] for row in rows] == ["20", "30", "40"]
    assert [
        (
            row["native_positions"],
            row["eligible_originals"],
            row["documented_originals"],
            row["records_without_locator"],
        )
        for row in rows
    ] == [
        ("3", "3", "1", "0"),
        ("1", "2", "1", "0"),
        ("1", "0", "0", "1"),
    ]
    assert rows[0]["first_outside_ordinal"] == "1"
    assert rows[-1]["first_ordinal"] == ""
    pilot = run_index(inputs, "--pmid", "20")
    assert pilot.returncode == 0, pilot.stderr
    assert pilot.stdout.splitlines() == full.stdout.splitlines()[:2]


def test_rejects_moved_census_identity(inputs):
    inputs["census"].write_text(f"99\t{URN}{'b' * 64}\t{'f' * 64}\tauthored\n")
    result = run_index(inputs)
    assert result.returncode != 0
    assert "census occurrence mismatch" in result.stderr
    assert not result.stdout
