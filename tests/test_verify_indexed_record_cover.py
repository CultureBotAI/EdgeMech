"""Synthetic physical and graph certificate checks for the 2026-12-13 verifier."""
import json
from pathlib import Path

import duckdb
import pytest

SQL = (Path(__file__).parents[1] / "scripts/adhoc/verify_indexed_record_cover_20261213.sql").read_text()


@pytest.fixture
def plan(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sources = {
        "fields": ("ordinal\toccurrence_id\trow_sha256\tstrict_dois\tbacdive_id\taccepted_routes\talternative_record_ids\n"
                   "1\to1\th1\tk\t10\tnative_bridge\t\n2\to2\th2\tk\t20\tqualified_numbered_source\t\n"),
        "native": ("bacdive_id\troute\trepresentative_ordinal\toccurrence_id\trow_sha256\n"
                   "10\tplanned_field_record\t1\to1\th1\n20\tadditional_record_witness\t3\to3\th3\n"),
        "counts": "k\t2\t2\t0\ncovered\t1\t1\t1\n",
        "aliases": "literal_key\tacquisition_work\nk\twork\n",
        "ledger": "9\to9\th9\tauthored\n",
        "classifications": "9\tcovered\tcovered\to9\th9\trecord\tstrict\t1\n",
    }
    for name, content in sources.items():
        Path(f"{name}.tsv").write_text(content)
    Path("work-witnesses.tsv").write_text("identifier\tordinal\toccurrence_id\trow_sha256\nwork\t1\to1\th1\n")
    Path("record-witnesses.tsv").write_text("bacdive_id\tordinal\toccurrence_id\trow_sha256\n"
                                          "10\t1\to1\th1\n20\t3\to3\th3\n")
    Path("matching.tsv").write_text("identifier\tbacdive_id\tordinal\nwork\t10\t1\n")
    Path("cover.tsv").write_text("side\tidentifier\nwork\twork\n")
    Path("summary.json").write_text(json.dumps(dict(
        unit="indexed-work", only=None, census=1, obligations=1, missing_records=2,
        eligible_work_record_links=2, maximum_overlap=1, minimum_originals=2,
    )))

    def replay():
        with duckdb.connect() as con:
            for name in sources:
                con.execute(f"SET VARIABLE {name}_path='{name}.tsv'")
            con.execute("SET VARIABLE expected_unit='indexed-work'")
            con.execute("SET VARIABLE pilot_key=''")
            return con.execute(SQL).fetchall()
    return replay


def test_cover_proves_minimum_on_numbered_and_bridge_routes(plan):
    rows = plan()
    assert len(rows) == 1
    assert rows[0] == ("indexed-work", "", 1, 2, 2, 1, 1, 0, 2, 0, 0, 0, "verified")


@pytest.mark.parametrize(("path", "before", "after"), [
    ("cover.tsv", "work\twork", "record\t10"),        # Same size, misses the edge to 20.
    ("matching.tsv", "work\t10\t1", "work\t20\t1"),  # Correct endpoints, wrong physical witness.
    ("record-witnesses.tsv", "20\t3\to3\th3", "20\t3\to3\tstale"),
    ("work-witnesses.tsv", "work\t1\to1\th1", "work\t1\to1\th1\nwork\t1\to1\th1"),
    ("classifications.tsv", "o9\th9", "o9\tstale"),
])
def test_bad_evidence_rejected(plan, path, before, after):
    file = Path(path)
    data = file.read_text()
    assert before in data
    file.write_text(data.replace(before, after))
    with pytest.raises(duckdb.Error, match="differs"):
        plan()
