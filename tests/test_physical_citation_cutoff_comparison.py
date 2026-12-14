"""Regression checks for complete physical-citation DuckDB cutoff comparisons."""

import importlib
from pathlib import Path

import duckdb
import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("compare_physical_citation_cutoffs")


def snapshot(path, ddl):
    with duckdb.connect(str(path)) as db:
        db.execute(ddl)
    return path


def test_duplicate_evidence_is_compared_with_its_multiplicity(tmp_path, reader, capsys):
    old = snapshot(
        tmp_path / "old.db", "CREATE TABLE native_positions AS FROM (VALUES (7),(7),(8)) t(id)"
    )
    new = snapshot(
        tmp_path / "new.db", "CREATE TABLE native_positions AS FROM (VALUES (7),(8),(8)) t(id)"
    )
    reader.compare(old, new, ("native_positions",))
    result = capsys.readouterr().out.splitlines()
    assert result == ["table\tnative_positions\tschema_equal\t3\t3\t1\t1"]


def test_status_replacement_insertion_and_removal(tmp_path, reader, capsys):
    old = snapshot(
        tmp_path / "old.db",
        "CREATE TABLE ordinal_status AS FROM (VALUES (1,3),(2,3),(3,3)) s(ordinal,status)",
    )
    new = snapshot(
        tmp_path / "new.db",
        "CREATE TABLE ordinal_status AS FROM (VALUES (1,15),(2,3),(4,3)) s(ordinal,status)",
    )
    reader.compare(old, new, ("ordinal_status",))
    assert capsys.readouterr().out.splitlines() == [
        "status_change\t1\t3\t15",
        "status_change\t3\t3\tNone",
        "status_change\t4\tNone\t3",
        "table\tordinal_status\tschema_equal\t3\t3\t2\t2",
    ]


@pytest.mark.parametrize("insert", ["(1,3)", "(NULL,3)", "(2,NULL)"])
def test_improper_status_identities_raise(tmp_path, reader, insert):
    statement = "CREATE TABLE ordinal_status(ordinal INTEGER,status UTINYINT); "
    old = snapshot(tmp_path / "old.db", statement + "INSERT INTO ordinal_status VALUES (1,3)")
    new = snapshot(
        tmp_path / "new.db", statement + f"INSERT INTO ordinal_status VALUES (1,3),{insert}"
    )
    with pytest.raises(ValueError, match="duplicate ordinal or missing ordinal/status"):
        reader.compare(old, new, ("ordinal_status",))


def test_schema_and_complete_inventory_are_checked(tmp_path, reader):
    old = snapshot(tmp_path / "old.db", "CREATE TABLE native_positions (a INTEGER,b VARCHAR)")
    new = snapshot(tmp_path / "new.db", "CREATE TABLE native_positions (b VARCHAR,a INTEGER)")
    with pytest.raises(ValueError, match="Different or missing native_positions schema"):
        reader.compare(old, new, ("native_positions",))
    with pytest.raises(ValueError, match="Unexpected table inventory"):
        reader.compare(old, new, reader.TABLES)


def test_all_provenance_changes_sort_by_content(tmp_path, reader, capsys):
    ddl = "CREATE TABLE input_digests(role VARCHAR, hash_label VARCHAR);"
    old = snapshot(tmp_path / "old.db", ddl)
    new = snapshot(
        tmp_path / "new.db",
        ddl + "INSERT INTO input_digests VALUES ('z','0'),('a','9'),('a','1')",
    )
    reader.compare(old, new, ("input_digests",))
    assert capsys.readouterr().out.splitlines() == [
        "change\tinput_digests\tlater\ta\t1",
        "change\tinput_digests\tlater\ta\t9",
        "change\tinput_digests\tlater\tz\t0",
        "table\tinput_digests\tschema_equal\t0\t3\t0\t3",
    ]
