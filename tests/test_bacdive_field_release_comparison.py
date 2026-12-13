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
        "lookup", "ordinal INTEGER, occurrence_id, row_sha256, doi, sole_or_all",
        [(1, "a", "A", "d1", 1), (2, "b", "B", "d1", 0), (3, "c", "C", "d2", 1)],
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
        "direct": "1\td1\td1\ta\tA\tfamily\tunique\t1\n4\td4\td4\td\tD\tfamily\tunique\t1\n",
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
