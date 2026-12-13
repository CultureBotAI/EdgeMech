"""Verify residual-position multiplicity, filtered bridge scope and distinct reviewer cohorts."""

import csv
import hashlib
import importlib.util
import json
from pathlib import Path

import duckdb
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/remaining_pmid_record_coverage.py"
SPEC = importlib.util.spec_from_file_location("remaining_pmid_record_coverage", SCRIPT)
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def sources(tmp_path):
    inputs = {
        "native": "/1/lit/1\t8\t101\tbibliography\t0\n/2/lit/1\t9\t101\tbibliography\t0\n"
                  "/2/lit/2\t9\t103\tbibliography\t0\n/3/lit/1\t10\t104\tbibliography\t0\n",
        "effective": "pmid\tnative_role\titem_pointer\trecord_pointer\tv11_bacdive_id\tassigned\n"
                     "101\tbibliography\t/1/lit/1\t/1\t8\t\n101\tbibliography\t/2/lit/1\t/2\t9\t\n"
                     "103\tbibliography\t/2/lit/2\t/2\t9\t\n104\tbibliography\t/3/lit/1\t/3\t10\tresolved\n",
        "registered": "1\tu1\th1\told\n",
        "public": "1\tu1\th1\told\n2\tu2\th2\tauthored\n",
        "mixed": "1\tu1\th1\told\n2\tu2\th2\tauthored\n3\tu3\th3\tauthored\n",
        "predicates": "1\tu1\th1\told\tother\tsrc\n2\tu2\th2\tauthored\tbiolink:subclass_of\tsrc\n"
                      "3\tu3\th3\tauthored\tother\tsrc\n",
        "case_records": "ordinal\toccurrence_id\trow_sha256\tbacdive_id\n1\tu1\th1\t8\n"
                        "2\tu2\th2\t8\n3\tu3\th3\t9\n",
        "excluded": "2\n",
        "record_dois": "bacdive_id\tdoi\n8\tdoi1\n",
        "doi_record_counts": "bacdive_id\toriginal_count\tretained_count\tretained_documented\n8\t2\t1\t1\n",
    }
    paths = {name: tmp_path / name for name in inputs}
    for name, data in inputs.items():
        paths[name].write_text(data)
    paths["bridge"] = tmp_path / "bridge.parquet"
    with duckdb.connect() as db:
        db.execute("CREATE TABLE b(bacdive_id INT, row_number INT, occurrence_id VARCHAR)")
        db.execute("INSERT INTO b VALUES (8,1,'u1'),(8,1,'u1'),(8,2,'u2'),(9,4,'u4')")
        db.execute("COPY b TO ? (FORMAT PARQUET)", [str(paths["bridge"])])
    paths["eligibility"] = tmp_path / "eligibility.json"
    paths["eligibility"].write_text(json.dumps({
        "phase":"full", "first_row":1, "last_row":4, "bridge_sha256":digest(paths["bridge"]),
        "graph_occurrences":{"gross":{"input_rows":4}, "excluded":{"any_explicit_locator":0}},
    }))
    return paths


def run(sources, tmp_path, pmid=None):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({k: {"path": p.name, "sha256": digest(p)} for k, p in sources.items()}))
    output = tmp_path / "result"
    reader.run(manifest, "assigned", output, pmid)
    with (output / "positions.tsv").open() as stream:
        positions = list(csv.DictReader(stream, delimiter="\t"))
    with (output / "coverage.tsv").open() as stream:
        coverage = {(r["route"], r["cohort"]): r for r in csv.DictReader(stream, delimiter="\t")}
    return positions, coverage


def test_multiple_positions_filtered_duplicates_and_case_only_record(sources, tmp_path):
    positions, totals = run(sources, tmp_path)
    assert [r["pmid"] for r in positions] == ["101", "101", "103"]
    assert [r["other_doi_keys"] for r in positions] == ["1", "0", "0"]
    assert positions[0]["eligible_originals"] == "2"
    assert positions[0]["retained_originals"] == positions[0]["bridge_public"] == "1"
    assert positions[0]["first_outside_mixed_ordinal"] == ""
    assert positions[1]["first_outside_mixed_ordinal"] == "4"
    assert totals["bridge", "mixed"]["pmids_entirely_outside"] == "1"
    assert totals["bridge", "mixed"]["positions_on_outside_records"] == "2"
    assert totals["case_record", "mixed"]["pmids_entirely_outside"] == "0"
    assert totals["case_record", "public"]["pmids_entirely_outside"] == "1"


def test_pilot_can_include_record_without_a_doi_or_a_physical(sources, tmp_path):
    sources["native"].write_text(sources["native"].read_text().replace("/2/lit/2\t9", "/4/lit/2\t11"))
    sources["effective"].write_text(sources["effective"].read_text().replace("/2/lit/2\t/2\t9", "/4/lit/2\t/4\t11"))
    positions, _ = run(sources, tmp_path, "103")
    assert len(positions) == 1
    assert positions[0]["retained_originals"] == "0"
    assert positions[0]["representative_ordinal"] == ""


@pytest.mark.parametrize(("name","old","new"), [
    ("effective","101\tbibliography\t/1/lit/1","102\tbibliography\t/1/lit/1"),
    ("predicates","1\tu1\th1\told\tother","1\tu1\th1\told\tbiolink:subclass_of"),
    ("public","1\tu1\th1","1\tu1\tother"),
    ("doi_record_counts","8\t2\t1\t1","8\t3\t1\t1"),
    ("effective","103\tbibliography\t/2/lit/2\t/2\t9\t\n",""),
    ("effective","104\tbibliography","141\tbibliography"),
    ("effective","/2/lit/2\t/2\t9","/2/lit/2\t/2\t11"),
    ("native","/3/lit/1\t10","/3/lit/1\t8"),
    ("effective","/2/lit/2\t/2\t9","/2/lit/2\t/2/lit\t9"),
    ("effective","10\tresolved\n","10\n"),
    ("effective","10\tresolved\n","10\tresolved\textra\n"),
])
def test_inconsistent_sources_rejected(sources, tmp_path, name, old, new):
    sources[name].write_text(sources[name].read_text().replace(old, new))
    with pytest.raises(ValueError):
        run(sources, tmp_path)
    assert not (tmp_path / "result").exists()


def test_reject_out_of_release_representative(sources, tmp_path):
    path = sources["bridge"]
    with duckdb.connect() as db:
        db.execute("CREATE TABLE modified AS SELECT * FROM read_parquet(?)", [str(path)])
        db.execute("UPDATE modified SET row_number=40 WHERE row_number=4")
        db.execute("COPY modified TO ? (FORMAT PARQUET)", [str(path)])
    certificate = json.loads(sources["eligibility"].read_text())
    certificate["bridge_sha256"] = digest(path)
    sources["eligibility"].write_text(json.dumps(certificate))
    with pytest.raises(ValueError, match="physical identity 40"):
        run(sources, tmp_path)
