"""Reject incomplete alias-report scopes for EdgeMech #1493."""

import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

REPORT = Path(__file__).resolve().parents[1] / "scripts/adhoc/report_bacdive_citation_work_groups_20261212.sql"


@pytest.mark.parametrize("ordinal", [None, 160220])
def test_partial_lookup_cannot_be_reported_as_full_or_missing_original(tmp_path, ordinal):
    shell = shutil.which("sqlite3")
    if shell is None:
        pytest.skip("the SQLite CLI is required to run the report")
    db = tmp_path / "one-original.sqlite"
    with sqlite3.connect(db) as conn:
        conn.executescript(
            "CREATE TABLE originals(ordinal INTEGER PRIMARY KEY);"
            "CREATE TABLE pairs(ordinal INTEGER, doi TEXT);"
            "CREATE VIEW lookup AS SELECT ordinal, doi FROM pairs;"
            "INSERT INTO originals VALUES(160219);"
            "INSERT INTO pairs VALUES(160219, '10.1099/00207713-45-2-297');"
        )
    args = [shell, "-batch", "-bail", "-readonly"]
    if ordinal is not None:
        args.extend(["-cmd", f".parameter set :ordinal {ordinal}"])
    with REPORT.open() as query:
        result = subprocess.run([*args, str(db)], stdin=query, capture_output=True, text=True, check=False)
    assert result.returncode != 0
    assert "expected_population_or_present_ordinal" in result.stderr
    assert result.stdout == ""
