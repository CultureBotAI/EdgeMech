"""Check dated work/record headers and physical identities in the independent readback."""

import sys
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from readback_bacdive_position_index_20261213 import main  # noqa: E402


def urn(n):
    return f"urn:kg-microbe:occurrence:v1:{n:064x}"


def ledger_row(n):
    return f"{n}\t{urn(n)}\t{n:064x}\tauthored\n"


@pytest.fixture
def case(tmp_path, monkeypatch):
    paths = {name: tmp_path / name for name in ("positions", "ledger", "bridge", "works", "records")}
    paths["ledger"].write_text(ledger_row(1) + ledger_row(3))
    pq.write_table(
        pa.table({"bacdive_id": [7, 7], "row_number": [1, 2], "occurrence_id": [urn(1), urn(2)]}),
        paths["bridge"],
    )
    paths["positions"].write_text(
        "doi\traw_index\tbacdive_id\tseries\tsource_role\n10.1234/example\t5\t7\tliteral\treference_doi\n"
    )
    paths["works"].write_text(
        "doi\tbacdive_records\teligible_originals\tin_census2\toutside_census2\tfirst_ordinal\t"
        "first_outside_ordinal\tfirst_outside_bacdive_id\treference_doi\tbibliography_doi\t"
        "record_pmid_only_reference\trecord_pmid_only_bibliography\trecord_numbered_title\n"
        "10.1234/example\t1\t2\t1\t1\t1\t2\t7\t2\t0\t0\t0\t0\n"
    )
    paths["records"].write_text(
        "doi\traw_record_index\tbacdive_id\tsource_roles\teligible_originals\tin_census2\t"
        "first_ordinal\tfirst_outside_ordinal\n10.1234/example\t5\t7\treference_doi\t2\t1\t1\t2\n"
    )
    args = [s for name, path in paths.items() for s in (f"--{name}", str(path))]
    monkeypatch.setattr(sys, "argv", ["readback", *args])
    return paths


def test_later_case_outside_bridge_keeps_values_but_changes_cutoff(case):
    assert main() == 0
    case["ledger"].write_text(ledger_row(1))
    with pytest.raises(duckdb.Error, match="header differs from the physical census"):
        main()
    for table in ("works", "records"):
        case[table].write_text(case[table].read_text().replace("census2", "census1"))
    assert main() == 0


@pytest.mark.parametrize(
    ("table", "old", "new"),
    [
        ("records", "in_census2", "in_census1"),
        ("works", "in_census2", "in_census1"),
        ("works", "outside_census2", "outside_census1"),
        ("works", "reference_doi\tbibliography_doi", "bibliography_doi\treference_doi"),
    ],
)
def test_each_header_is_checked_in_order(case, table, old, new):
    case[table].write_text(case[table].read_text().replace(old, new))
    with pytest.raises(duckdb.Error, match="header differs from the physical census"):
        main()


def test_repeated_ledger_row_does_not_pad_census_size(case):
    case["ledger"].write_text(ledger_row(1) * 2)
    with pytest.raises(duckdb.Error, match="duplicated physical census identity"):
        main()


def test_bridge_and_ledger_must_agree_at_enrolled_ordinal(case):
    case["ledger"].write_text(case["ledger"].read_text().replace(urn(1), urn(4)))
    with pytest.raises(duckdb.Error, match="Census occurrence differs"):
        main()
