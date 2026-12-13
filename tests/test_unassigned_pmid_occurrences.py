"""Regression tests for counting physical originals behind unresolved source items."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest
from kg_microbe_curation.identity import occurrence_id

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/index_unassigned_pmid_occurrences_20261213.py"
)
MANIFEST_DIGEST = "1" * 64
MEMBER_DIGEST = "2" * 64


def urn(ordinal, digest_character):
    return occurrence_id(
        manifest_sha256=MANIFEST_DIGEST,
        member="merged-kg_edges.tsv",
        member_sha256=MEMBER_DIGEST,
        row_number=ordinal,
        row_sha256=digest_character * 64,
    )


@pytest.fixture
def inputs(tmp_path):
    positions = tmp_path / "positions.tsv"
    positions.write_text(
        "bacdive_id\tpointer\tpmid\tseries\tdoi\tsource_role\n"
        "11\t/0/a\t20\tpmid_item\t\tbibliography\n"
        "11\t/0/b\t20\tpmid_item\t\treference\n"
        "22\t/1/a\t20\tpmid_item\t\tbibliography\n"
        "11\t/0/c\t30\tpmid_item\t\tbibliography\n"
        "33\t/2/a\t40\tpmid_item\t\tbibliography\n"
        "22\t/1/b\t50\tpmid_item\t10.1234/existing\tbibliography\n"
    )
    bridge = tmp_path / "bridge.parquet"
    with duckdb.connect() as db:
        db.execute(
            "CREATE TABLE bridge (bacdive_id BIGINT, row_number BIGINT, occurrence_id VARCHAR)"
        )
        db.executemany(
            "INSERT INTO bridge VALUES (?, ?, ?)",
            [
                (11, 1, urn(1, "a")),
                (11, 1, urn(1, "a")),
                (11, 2, urn(2, "b")),
                (22, 3, urn(3, "c")),
            ],
        )
        db.table("bridge").write_parquet(str(bridge))
    eligibility = tmp_path / "eligibility.json"
    eligibility.write_text(
        json.dumps(
            {
                "bridge_sha256": hashlib.sha256(bridge.read_bytes()).hexdigest(),
                "release_manifest_sha256": MANIFEST_DIGEST,
                "edge_member_sha256": MEMBER_DIGEST,
                "phase": "full",
                "first_row": 1,
                "last_row": 10,
                "graph_occurrences": {
                    "excluded": {"any_explicit_locator": 0},
                    "eligible": {"any_explicit_locator": 3},
                    "gross": {"input_rows": 10},
                },
            }
        )
    )
    census = tmp_path / "census.tsv"
    census.write_text(f"2\t{urn(2, 'b')}\t{'b' * 64}\tauthored\n")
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
    assert (rows[0]["bibliography_positions"], rows[0]["numbered_reference_positions"]) == (
        "2",
        "1",
    )
    assert rows[-1]["first_ordinal"] == ""
    pilot = run_index(inputs, "--pmid", "20")
    assert pilot.returncode == 0, pilot.stderr
    assert pilot.stdout.splitlines() == full.stdout.splitlines()[:2]


def test_rejects_moved_census_identity(inputs):
    inputs["census"].write_text(f"1\t{urn(1, 'b')}\t{'b' * 64}\tauthored\n")
    result = run_index(inputs)
    assert result.returncode != 0
    assert "census occurrence mismatch" in result.stderr
    assert not result.stdout


def test_rejects_substituted_row_hash(inputs):
    inputs["census"].write_text(f"2\t{urn(2, 'b')}\t{'0' * 64}\tauthored\n")
    result = run_index(inputs)
    assert result.returncode != 0
    assert "invalid census identity" in result.stderr
    assert not result.stdout


def test_rejects_partial_eligibility_certificate(inputs):
    path = inputs["eligibility"]
    certificate = json.loads(path.read_text())
    certificate.update(phase="pilot", first_row=3, last_row=4)
    path.write_text(json.dumps(certificate))
    result = run_index(inputs, "--pmid", "20")
    assert result.returncode != 0
    assert "eligibility certificate" in result.stderr
    assert not result.stdout


def test_rejects_pointer_with_both_assigned_and_unassigned_rows(inputs):
    with inputs["positions"].open("a") as stream:
        stream.write("11\t/0/a\t50\tpmid_item\t10.1234/existing\tbibliography\n")
    result = run_index(inputs, "--pmid", "20")
    assert result.returncode != 0
    assert "Invalid native position" in result.stderr
    assert not result.stdout
