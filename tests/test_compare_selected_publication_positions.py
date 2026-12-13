"""Exercise the native-pointer overlap CLI using synthetic source tables."""

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOL = (
    Path(__file__).parents[1] / "scripts/adhoc/compare_selected_publication_positions_20261213.py"
)
FIRST = "/0/References/0"
SECOND = "/0/References/1"
PRIOR = "item_pointer bacdive_id pmid native_role position_table_doi record_route representative_ordinal"
ADDED = "pointer bacdive_id pmid role typed_doi scope representative"
NATIVE = "pointer bacdive_id pmid source_role doi record_route representative_ordinal series"


def write(path, header, rows):
    with path.open("w", newline="") as dest:
        out = csv.writer(dest, delimiter="\t")
        out.writerow(header.split())
        out.writerows(rows)


def execute(root, *extra):
    return subprocess.run(
        [
            sys.executable,
            str(TOOL),
            "--previous",
            str(root / "prior"),
            "--additions",
            str(root / "added"),
            "--native",
            str(root / "native"),
            *extra,
        ],
        capture_output=True,
        text=True,
    )


@pytest.fixture
def tables(tmp_path):
    one = [FIRST, "7", "101", "reference", "10.123/example", "documented_record", "19"]
    two = [SECOND, "7", "202", "bibliography", "", "additional_record_witness", "20"]
    write(tmp_path / "prior", PRIOR + " registration_doi_as_reported", [one + ["10.987/other"]])
    write(tmp_path / "added", ADDED, [one, two])
    write(tmp_path / "native", NATIVE, [row + ["pmid_item"] for row in (one, two)])
    return tmp_path, one, two


def test_repeated_pointer_and_distinct_item_on_same_record(tables):
    path, one, _ = tables
    pilot = execute(path, "--pointer", one[0])
    pilot.check_returncode()
    assert len(json.loads(pilot.stdout)["positions"]) == 1
    full = execute(path)
    full.check_returncode()
    result = json.loads(full.stdout)
    assert result["counts"] == {
        "positions": 2,
        "pmids": 2,
        "records": 1,
        "assigned_positions": 1,
        "assigned_works": 1,
        "unassigned_positions": 1,
        "existing_pointers_reused": 1,
        "conflicts": 0,
    }
    assert [row["previous"] for row in result["positions"]] == [True, False]
    assert [row["effective_doi"] for row in result["positions"]] == ["10.123/example", ""]


def test_external_assignment_with_no_native_doi_spelling(tables):
    path, one, two = tables
    write(
        path / "native",
        NATIVE + " raw_doi_spelling",
        [row + ["pmid_item", ""] for row in (one, two)],
    )
    lookup = execute(path, "--pointer", one[0])
    lookup.check_returncode()
    selected = json.loads(lookup.stdout)["positions"][0]
    assert selected["effective_doi"] == one[4]
    assert "typed_doi" not in selected


@pytest.mark.parametrize(
    "change", ["conflict", "duplicate", "missing", "wrong_series", "bad_header"]
)
def test_refuses_unverifiable_rows(tables, change):
    path, one, two = tables
    if change == "conflict":
        write(path / "added", ADDED, [[*one[:4], "10.987/other", *one[5:]], two])
    elif change == "duplicate":
        write(path / "native", NATIVE, [row + ["pmid_item"] for row in (one, two, two)])
    elif change == "bad_header":
        write(path / "added", ADDED.replace("typed_doi", "registry_doi"), [one, two])
    else:
        rows = [one + ["pmid_item"]]
        if change == "wrong_series":
            rows.append(two + ["title_item"])
        write(path / "native", NATIVE, rows)
    result = execute(path)
    assert result.returncode == 1 and not result.stdout and result.stderr
