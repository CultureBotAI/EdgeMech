"""Exercise release, field, alternate and case-local evidence on physical originals."""

import csv
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/compare_bacdive_field_release_20261213.py"


def database(path, table, columns, rows):
    with sqlite3.connect(path) as db:
        db.execute(f"CREATE TABLE {table}({columns})")
        placeholders = ",".join("?" for _ in rows[0])
        db.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)


def inputs(directory):
    field = directory / "field.sqlite"
    release = directory / "release.sqlite"
    database(
        field,
        "lookup", "ordinal INTEGER, occurrence_id, row_sha256, doi, qualification, sole_or_all",
        [(1, "a", "A", "d1", "single_matching_field", 1),
         (2, "b", "B", "d1", "possible_owner_only", 0),
         (3, "c", "C", "d2", "all_matching_fields", 1)],
    )
    database(
        release,
        "originals", "ordinal INTEGER, occurrence_id, row_sha256, doi",
        [(1, "a", "A", "d1"), (2, "b", "B", "d2"), (3, "c", "C", "d2")],
    )
    args = ["--field-db", str(field), "--release-db", str(release)]
    files = {
        "catalogue": "ordinal\toccurrence_id\trow_sha256\tdoi\tattribution\n"
                     "2\tb\tB\td1\tunique_source_field\n",
        "context": "doi\tretained_records\tretained_originals\nd1\t1\t3\nd2\t1\t2\nd3\t0\t0\n",
        "subclasses": "3\n",
        "census": "1\ta\tA\tauthored\n4\td\tD\tauthored\n",
        "direct": "1\td1\td1\ta\tA\tfamily\tmatched_unique_position\t1\n"
                  "4\td4\td4\td\tD\tfamily\tsingle_matching_field\t1\n"
                  "1\td5\td5\ta\tA\tfamily\tsome_matching_fields\t0\n",
    }
    for name, data in files.items():
        path = directory / name
        path.write_text(data)
        args += ["--" + name, str(path)]
    return args


def test_role_intersections_and_zero_keys(tmp_path):
    output = tmp_path / "result"
    subprocess.run([sys.executable, SCRIPT, *inputs(tmp_path), "--output", output], check=True)
    with (output / "by-doi.tsv").open() as stream:
        by_key = {r["doi"]: r for r in csv.DictReader(stream, delimiter="\t")}
    assert set(by_key) == {"d1", "d2", "d3", "d4"}
    assert by_key["d3"]["context_originals"] == "0"
    assert by_key["d4"]["in_roster"] == "0"
    assert by_key["d2"]["release_without_same_qualified_field"] == "1"
    assert by_key["d1"]["candidate_without_qualified_field"] == "0"
    measures = json.loads((output / "summary.json").read_text())["measures"]
    assert measures["qualified_field"] == {"pairs": 2, "originals": 2, "keys": 1}
    assert measures["qualified_field_outside_census"]["originals"] == 1
    assert measures["same_field_and_release"]["pairs"] == 1
    assert measures["qualified_field_with_reviewed_pair"]["pairs"] == 1
    assert measures["strict_reviewed_pair"]["pairs"] == 2


def test_roster_with_zero_surviving_originals(tmp_path):
    args = inputs(tmp_path)
    (tmp_path / "context").write_text(
        "doi\tretained_records\tretained_originals\nd1\t0\t0\nd2\t0\t0\nd3\t0\t0\n"
    )
    (tmp_path / "subclasses").write_text("1\n2\n3\n4\n")
    output = tmp_path / "result"
    subprocess.run([sys.executable, SCRIPT, *args, "--output", output], check=True)
    assert json.loads((output / "summary.json").read_text())["record_context"] == {
        "keys_with_retained_originals": 0,
        "keys_without_any_qualified_field_in_frozen_maps": 0,
        "distinct_doi_original_pairs": 0,
    }


@pytest.mark.parametrize("record", ["1\ta\tWRONG", "5\ta\tA"])
def test_mismatched_physical_identity_leaves_no_result(tmp_path, record):
    args = inputs(tmp_path)
    (tmp_path / "catalogue").write_text(
        "ordinal\toccurrence_id\trow_sha256\tdoi\tattribution\n"
        + record + "\td1\tunique_source_field\n"
    )
    output = tmp_path / "result"
    run = subprocess.run([sys.executable, SCRIPT, *args, "--output", output], capture_output=True)
    assert run.returncode != 0
    assert not output.exists()


def assert_rejected(tmp_path, args, message):
    output = tmp_path / "result"
    run = subprocess.run(
        [sys.executable, SCRIPT, *args, "--output", output], capture_output=True, text=True
    )
    assert run.returncode != 0
    assert message in run.stderr
    assert not output.exists()


@pytest.mark.parametrize(
    ("source", "table", "column", "value"),
    [
        ("field", "lookup", "occurrence_id", None),
        ("field", "lookup", "row_sha256", None),
        ("field", "lookup", "ordinal", None),
        ("release", "originals", "occurrence_id", " "),
        ("release", "originals", "row_sha256", ""),
    ],
)
def test_incomplete_identity_even_with_agreeing_other_sources(tmp_path, source, table, column, value):
    args = inputs(tmp_path)
    with sqlite3.connect(tmp_path / f"{source}.sqlite") as db:
        db.execute(f"UPDATE {table} SET {column}=? WHERE ordinal=1", (value,))
    assert_rejected(tmp_path, args, "incomplete physical identity")


@pytest.mark.parametrize("entry", ["5\t\tE\tauthored", "5\te\t \tauthored"])
def test_census_only_entry_requires_identity(tmp_path, entry):
    args = inputs(tmp_path)
    with (tmp_path / "census").open("a") as census:
        census.write(entry + "\n")
    assert_rejected(tmp_path, args, "incomplete physical identity")


def test_non_strict_direct_row_requires_identity(tmp_path):
    args = inputs(tmp_path)
    with (tmp_path / "direct").open("a") as direct:
        direct.write("1\td1\td1\t \tA\tfamily\tcandidate\t0\n")
    assert_rejected(tmp_path, args, "Incomplete direct physical identity")


@pytest.mark.parametrize("reason, flag", [
    ("matched_some_alternative_positions", "1"), ("qualified_owner", "0"), ("unknown", "0"),
])
def test_direct_qualification_disagrees_with_flag(tmp_path, reason, flag):
    args = inputs(tmp_path)
    with (tmp_path / "direct").open("a") as direct:
        direct.write(f"1\td1\td1\ta\tA\tfamily\t{reason}\t{flag}\n")
    assert_rejected(tmp_path, args, "Invalid direct qualification")


@pytest.mark.parametrize("flag", ["", "2", "true", " 1"])
def test_invalid_direct_strict_flag(tmp_path, flag):
    args = inputs(tmp_path)
    with (tmp_path / "direct").open("a") as direct:
        direct.write(f"1\td1\td1\ta\tA\tfamily\tunique\t{flag}\n")
    assert_rejected(tmp_path, args, "Invalid direct strict marker")


@pytest.mark.parametrize(
    ("label", "flag"),
    [("possible_owner_only", 1), ("single_matching_field", 0),
     ("single_matching_field", None), ("possible_owner_only", 2), ("unknown_label", 0)],
)
def test_field_qualification_and_flag_must_agree(tmp_path, label, flag):
    args = inputs(tmp_path)
    with sqlite3.connect(tmp_path / "field.sqlite") as db:
        db.execute("UPDATE lookup SET qualification=?, sole_or_all=? WHERE ordinal=1", (label, flag))
    assert_rejected(tmp_path, args, "Invalid field qualification")
