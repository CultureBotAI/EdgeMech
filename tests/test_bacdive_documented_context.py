"""Check the non-subclass DOI context join with native DuckDB CSV and Parquet readers."""

import csv
import gzip
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

SQL = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/join_bacdive_documented_context_20261213.sql"
).read_text()
FIRST = "10.1234/first"
SECOND = "10.1234/second"
EMPTY = "10.1234/empty"
SUBCLASS = "10.1234/subclass"
OFF_ROSTER = "10.1234/off-roster"


def identity(ordinal):
    return ordinal, f"urn:kg-microbe:occurrence:v1:{ordinal:064x}", f"{100 + ordinal:064x}"


def write_tsv(path, rows):
    with path.open("w", newline="") as stream:
        csv.writer(stream, delimiter="\t", lineterminator="\n").writerows(rows)


@pytest.fixture
def db(tmp_path):
    predicate = "biolink:has_phenotype"
    roles = ["historical_only", "authored", "m1_only_six_axis", "authored", "m1_only_six_axis"]
    cases = [(*identity(i), role) for i, role in enumerate(roles, 1)]
    populations = [(11, 2), (22, 2), (33, 0)]
    files = {
        "physical_census": [
            (*row, "biolink:subclass_of" if row[0] == 4 else predicate, "infores:bacdive")
            for row in cases
        ],
        "public_census": cases[:2],
        "registered_census": cases[:1],
        "field_release": [
            ("doi", "in_roster", "context_records", "context_originals", "qualified_field"),
            (FIRST, 1, 2, 4, 0), (SECOND, 1, 1, 2, 0), (EMPTY, 1, 0, 0, 0),
            (SUBCLASS, 1, 0, 0, 0), (OFF_ROSTER, 0, None, None, 1),
        ],
        "record_dois": [
            ("doi", "bacdive_id"), (FIRST, 11), (FIRST, 22), (FIRST, 33),
            (SECOND, 22), (SUBCLASS, 33),
        ],
        "record_populations": [("bacdive_id", "retained_count"), *populations],
    }
    with duckdb.connect() as conn:
        for variable, rows in files.items():
            path = tmp_path / f"{variable}.tsv"
            write_tsv(path, rows)
            conn.execute(f"SET VARIABLE {variable} = ?", [str(path)])
        conn.execute("CREATE TABLE locator(row_number BIGINT, occurrence_id VARCHAR, bacdive_id BIGINT)")
        # The fifth enrolled original has no BacDive record. Record 33 only has a subclass.
        conn.executemany("INSERT INTO locator VALUES (?, ?, ?)", [
            (i, identity(i)[1], record) for i, record in [(1, 11), (2, 11), (3, 22), (4, 33)]
        ])
        bridge = tmp_path / "locator.parquet"
        conn.execute("COPY locator TO ? (FORMAT PARQUET)", [str(bridge)])
        conn.execute("SET VARIABLE locator_bridge = ?", [str(bridge)])
        yield conn


def test_full_cohorts_and_zero_keys(db):
    db.execute(SQL)
    assert db.execute("""
        SELECT doi, in_roster, context_records, context_originals, qualified_field,
               context_mixed_documented, context_public_m5_documented,
               context_registered_m5_documented FROM coverage ORDER BY doi
    """).fetchall() == [
        (EMPTY, 1, 0, 0, 0, 0, 0, 0),
        (FIRST, 1, 2, 4, 0, 3, 2, 1),
        (OFF_ROSTER, 0, None, None, 1, 0, 0, 0),
        (SECOND, 1, 1, 2, 0, 1, 0, 0),
        (SUBCLASS, 1, 0, 0, 0, 0, 0, 0),
    ]


def test_pilot_agrees_with_full_counts_and_deduplicates_routes(db, tmp_path):
    with (tmp_path / "record_dois.tsv").open("a") as stream:
        stream.write(f"{FIRST}\t11\n")
    db.execute("SET VARIABLE pilot_doi = ?", [FIRST])
    db.execute(SQL)
    assert db.execute("SELECT doi, context_mixed_documented, context_public_m5_documented, "
                      "context_registered_m5_documented FROM coverage").fetchall() == [(FIRST, 3, 2, 1)]


def test_pilot_requires_an_existing_key(db):
    db.execute("SET VARIABLE pilot_doi = '10.1234/absent'")
    with pytest.raises(duckdb.Error):
        db.execute(SQL)


@pytest.mark.parametrize(("cohort", "index"), [("registered_census", 1), ("public_census", 2)])
def test_nesting_checks_both_occurrence_and_row_digest(db, tmp_path, cohort, index):
    path = tmp_path / f"{cohort}.tsv"
    rows = [line.split("\t") for line in path.read_text().splitlines()]
    # In the public case change original 2, so the registered-to-public check still succeeds.
    row = rows[-1]
    row[index] = identity(99)[index]
    write_tsv(path, rows)
    with pytest.raises(duckdb.Error):
        db.execute(SQL)


@pytest.mark.parametrize("fault", [
    "wrong_occurrence", "missing_occurrence", "multiple_records", "moved_ordinal", "null_record",
])
def test_bridge_rejects_a_changed_or_ambiguous_original(db, tmp_path, fault):
    if fault == "wrong_occurrence":
        db.execute("UPDATE locator SET occurrence_id=? WHERE row_number=1", [identity(9)[1]])
    elif fault == "missing_occurrence":
        db.execute("UPDATE locator SET occurrence_id=NULL WHERE row_number=1")
    elif fault == "moved_ordinal":
        db.execute("UPDATE locator SET row_number=91 WHERE row_number=1")
    elif fault == "null_record":
        db.execute("UPDATE locator SET bacdive_id=NULL WHERE row_number=1")
    else:
        db.execute("INSERT INTO locator VALUES (1, ?, 22)", [identity(1)[1]])
    changed = tmp_path / "changed.parquet"
    db.execute("COPY locator TO ? (FORMAT PARQUET)", [str(changed)])
    db.execute("SET VARIABLE locator_bridge = ?", [str(changed)])
    with pytest.raises(duckdb.Error):
        db.execute(SQL)


def test_rejects_stale_enriched_input(db, tmp_path):
    evidence = tmp_path / "field_release.tsv"
    header, *rows = evidence.read_text().splitlines()
    evidence.write_text("\n".join([header + "\tcontext_mixed_documented",
                                   *(row + "\t0" for row in rows)]) + "\n")
    with pytest.raises(duckdb.Error, match="reserved"):
        db.execute(SQL)


def test_cli_writes_requested_gzip(db, tmp_path):
    repo = Path(__file__).resolve().parents[1]
    script = repo / "scripts/adhoc/export_bacdive_documented_context_20261213.py"
    args = []
    for name in ("physical_census", "public_census", "registered_census", "field_release",
                 "record_dois", "record_populations", "locator_bridge"):
        path = db.execute(f"SELECT getvariable('{name}')").fetchone()[0]
        args.extend(["--" + name.replace("_", "-"), path])
    output = tmp_path / "result.tsv.gz"
    subprocess.run([sys.executable, script, *args, "--output", output], check=True)
    with gzip.open(output, "rt") as stream:
        counts = {row["doi"]: row["context_mixed_documented"]
                  for row in csv.DictReader(stream, delimiter="\t")}
    assert counts[FIRST] == "3"


def test_rejects_wrong_record_population_rollup(db, tmp_path):
    path = tmp_path / "record_populations.tsv"
    path.write_text(path.read_text().replace("22\t2\n", "22\t5\n"))
    with pytest.raises(duckdb.Error):
        db.execute(SQL)


def test_rejects_more_documented_originals_than_a_key_can_reach(db, tmp_path):
    sizes = tmp_path / "record_populations.tsv"
    sizes.write_text(sizes.read_text().replace("11\t2\n", "11\t1\n").replace("22\t2\n", "22\t1\n"))
    evidence = tmp_path / "field_release.tsv"
    evidence.write_text(evidence.read_text().replace(f"{FIRST}\t1\t2\t4", f"{FIRST}\t1\t2\t2")
                        .replace(f"{SECOND}\t1\t1\t2", f"{SECOND}\t1\t1\t1"))
    with pytest.raises(duckdb.Error):
        db.execute(SQL)


def test_a_second_record_cannot_mask_an_overfull_record(db, tmp_path):
    # The total stays four, but record 11 has two documented originals and room for one.
    path = tmp_path / "record_populations.tsv"
    path.write_text(path.read_text().replace("11\t2\n", "11\t1\n").replace("22\t2\n", "22\t3\n"))
    evidence = tmp_path / "field_release.tsv"
    evidence.write_text(evidence.read_text().replace(f"{SECOND}\t1\t1\t2", f"{SECOND}\t1\t1\t3"))
    with pytest.raises(duckdb.Error):
        db.execute(SQL)


def test_conflicting_census_rows_cannot_inflate_one_original(db, tmp_path):
    path = tmp_path / "physical_census.tsv"
    rows = [line.split("\t") for line in path.read_text().splitlines()]
    conflict = rows[0].copy()
    conflict[2] = identity(99)[2]
    write_tsv(path, [*rows, conflict])
    with pytest.raises(duckdb.Error):
        db.execute(SQL)
