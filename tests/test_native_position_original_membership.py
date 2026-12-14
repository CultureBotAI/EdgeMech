"""Exercise native position counts with synthetic sources and shared record witnesses."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")
SCRIPT = Path(__file__).parents[1] / "scripts/adhoc/report_native_position_original_membership.py"


@pytest.fixture
def inputs(tmp_path):
    database = tmp_path / "input.duckdb"
    with duckdb.connect(str(database)) as db:
        db.execute("""
            CREATE TABLE ordinal_status(ordinal INTEGER,status INTEGER);
            INSERT INTO ordinal_status VALUES (1,15),(2,3),(3,3);
            CREATE TABLE record_locators(ordinal INTEGER,bacdive_id INTEGER);
            INSERT INTO record_locators VALUES (1,7),(2,7),(2,8),(3,8);
            CREATE TABLE field_citations(ordinal INTEGER);
            INSERT INTO field_citations VALUES (1);
            CREATE TABLE native_positions(data_line INTEGER,bacdive_id INTEGER,pointer VARCHAR,
                start_char INTEGER,end_char INTEGER,series VARCHAR,native_role VARCHAR,pmid VARCHAR,
                raw_doi_spelling VARCHAR,doi VARCHAR,indexed_work VARCHAR);
            INSERT INTO native_positions VALUES
                (1,7,'/numbered',0,4,'literal','reference_doi',NULL,'work','work','work'),
                (2,8,'/external',NULL,NULL,'pmid_item','bibliography','17',NULL,NULL,NULL);
        """)
    fields = tmp_path / "fields.tsv"
    fields.write_text("ordinal\tstatus_byte\tqualified_pairs\tconditional_pairs\n1\t15\t1\t0\n3\t3\t0\t1\n")
    plan = tmp_path / "plan.tsv"
    plan.write_text("ordinal\tmixed\tpublic_m5\tregistered_m5\n2\t1\t1\t1\n")
    return database, fields, plan


def invoke(inputs, output, *args):
    digests = [hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs]
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--lookup", str(inputs[0]), "--fields", str(inputs[1]),
         "--plan", str(inputs[2]), "--out", str(output), "--sha256", *digests, *args],
        capture_output=True, text=True, check=False,
    )


def test_shared_record_and_two_record_original(inputs, tmp_path):
    out = tmp_path / "result"
    result = invoke(inputs, out)
    assert result.returncode == 0, result.stderr
    totals = json.loads((out / "totals.json").read_text())
    assert (totals["position_originals"], totals["eligible_positions"], totals["exported_originals"]) == (3, 2, 1)
    with duckdb.connect() as db:
        originals = db.execute(
            "SELECT ordinal,record_ids,numbered_literal_doi,external_unresolved_pmid FROM read_parquet(?)",
            [str(out / "original_inventory.parquet")],
        ).fetchall()
        coverage = db.execute(
            "SELECT route,witnessed_only_through_context_original FROM read_csv(?,delim='\t') "
            "WHERE cohort='mixed' ORDER BY route",
            [str(out / "position_coverage.tsv")],
        ).fetchall()
    assert originals == [(2, [7, 8], 1, 1)]
    assert coverage == [("external_unresolved_pmid", 1), ("numbered_literal_doi", 0)]


def test_wrong_field_counts(inputs, tmp_path):
    inputs[1].write_text(inputs[1].read_text().replace("15\t1\t0", "15\t2\t0"))
    out = tmp_path / "result"
    result = invoke(inputs, out)
    assert result.returncode and "physical/field-ledger counts differ" in result.stderr
    assert not out.exists()


def test_invalid_plan_flag(inputs, tmp_path):
    inputs[2].write_text(inputs[2].read_text().replace("2\t1\t1\t1", "2\t3\t0\t1"))
    out = tmp_path / "result"
    result = invoke(inputs, out)
    assert result.returncode and "plan membership must be binary" in result.stderr
    assert not out.exists()


def test_missing_original_with_blank_status(inputs, tmp_path):
    with inputs[1].open("a") as handle:
        handle.write("99\t\t0\t1\n")
    out = tmp_path / "result"
    result = invoke(inputs, out)
    assert result.returncode and "field/physical status disagreement" in result.stderr
    assert not out.exists()


def test_record_run_scope(inputs, tmp_path):
    full = tmp_path / "full"
    pilot = tmp_path / "pilot"
    assert invoke(inputs, full).returncode == 0
    assert invoke(inputs, pilot, "--ordinal", "2").returncode == 0
    assert (pilot / "input-sha256.json").read_bytes() == (full / "input-sha256.json").read_bytes()
    assert json.loads((full / "scope.json").read_text()) == {"mode": "full", "ordinal": None}
    assert json.loads((pilot / "scope.json").read_text()) == {"mode": "single_original", "ordinal": 2}
