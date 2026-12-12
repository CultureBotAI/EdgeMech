"""Exercise fixed-budget witnesses with synthetic ordinal, record and DOI labels."""

import importlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest


def table(path, header, rows):
    body = ([header] if header else []) + list(rows)
    path.write_text("".join("\t".join(map(str, row)) + "\n" for row in body))
    return path


def identity(o):
    return [o, f"urn-{o}", f"hash-{o}"]


def test_all_alternatives_are_scored_and_existing_records_are_restricted(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    mod = importlib.import_module("choose_simultaneous_doi_witnesses_20261212")
    routes = [(k, 7, 70, "required_record", 100) for k in "xyzw"] + [
        (k, 5, 50, "in_census", 200) for k in "ab"
    ]
    a = SimpleNamespace(record=None, out=tmp_path / "out")
    a.roster = table(
        tmp_path / "roster",
        [
            "doi",
            "bacdive_id",
            "raw_record_index",
            "route",
            "physical_ordinal",
            "occurrence_id",
            "row_sha256",
        ],
        [(k, r, raw, route, *identity(o)) for k, r, raw, route, o in routes],
    )
    a.work_records = table(
        tmp_path / "membership",
        ["doi", "bacdive_id", "raw_record_index"],
        [(k, r, raw) for k, r, raw, _, _ in routes],
    )
    a.ledger = table(
        tmp_path / "ledger", None, [(*identity(o), "authored") for o in (200, 201, 202)]
    )
    a.census_records = table(
        tmp_path / "census", None, [(5, *identity(o), "authored") for o in (200, 201, 202)]
    )
    a.catalogue = table(
        tmp_path / "catalogue",
        ["ordinal", "occurrence_id", "row_sha256", "doi", "attribution", "pair_in_seven"],
        [(*identity(103), "w", "unique_source_field", 0)],
    )
    pairs = [
        (101, "x", 70),
        (102, "y", 70),
        (103, "x", 70),
        (201, "a", 50),
        (202, "b", 50),
        (203, "b", 50),
    ]
    a.nonliteral = tmp_path / "comp.sqlite"
    with sqlite3.connect(a.nonliteral) as db:
        db.executescript(
            "CREATE TABLE originals(ordinal,record_index,occurrence_id,row_sha256); CREATE TABLE works(ordinal,doi,support,witnesses);"
        )
        db.executemany(
            "INSERT INTO originals VALUES (?,?,?,?)",
            [(o, raw, *identity(o)[1:]) for o, _, raw in pairs],
        )
        db.executemany(
            "INSERT INTO works VALUES (?,?,?,?)",
            [(o, k, "single_matching_field", "{}") for o, k, _ in pairs],
        )
    a.lookup = tmp_path / "lookup.sqlite"
    with sqlite3.connect(a.lookup) as db:
        db.executescript("""CREATE TABLE originals(ordinal INTEGER PRIMARY KEY,occurrence_id,row_sha256);
          CREATE TABLE pairs(ordinal,doi,family_id,quality_id);
          CREATE TABLE qualities(quality_id,qualification,sole_or_all);
          CREATE TABLE sources(family_id,family);
          INSERT INTO sources VALUES (1,'nonliteral DOI'),(2,'other');
          INSERT INTO qualities VALUES (1,'single_matching_field',1);""")
        db.executemany("INSERT INTO originals VALUES (?,?,?)", [identity(o) for o, _, _ in pairs])
        db.executemany(
            "INSERT INTO pairs VALUES (?,?,?,1)", [(o, k, 1) for o, k, _ in pairs] + [(103, "z", 2)]
        )
    mod.solve(a)
    summary = json.loads((a.out / "summary.json").read_text())
    assert summary["one_per_record"] == {"required_record": 3, "in_census": 1}
    assert summary["all_existing_plus_one_per_new_total"] == 5
    assert summary["baseline_single_key"] == 0 and summary["prior_independent_per_key"] == 4
    assert summary["permitted_per_key_unconstrained"] == 6
    choices = {r["doi"]: r for r in mod.tsv(a.out / "doi-choices.tsv")}
    assert {choices[k]["best_ordinal"] for k in "xyzw"} == {"103"}
    assert (
        choices["z"]["best_source"] == "other"
        and choices["w"]["best_source"] == "catalogue level one"
    )
    assert choices["y"]["best_strong"] == "0"
    assert (
        choices["a"]["with_existing_ordinal"] == "201"
        and choices["b"]["with_existing_ordinal"] == "202"
    )
    assert "203" not in {r["ordinal"] for r in mod.tsv(a.out / "record-candidates.tsv")}
    with pytest.raises(FileExistsError):
        mod.solve(a)
    a.out = tmp_path / "retry"
    census_before = a.census_records.read_bytes()
    a.census_records.write_bytes(census_before.replace(b"authored", b"historical_only", 1))
    with pytest.raises(ValueError, match="Inconsistent census role"):
        mod.solve(a)
    assert not a.out.exists()
    a.census_records.write_bytes(census_before)
    with sqlite3.connect(a.lookup) as db:
        db.execute("INSERT INTO qualities VALUES (2,'possible',0)")
        db.execute("INSERT INTO pairs VALUES (103,'w',2,2)")
    with pytest.raises(ValueError, match="Overlapping catalogue"):
        mod.solve(a)
    assert not a.out.exists()
    with sqlite3.connect(a.lookup) as db:
        db.execute("DELETE FROM pairs WHERE doi='w'")
    catalogue_before = a.catalogue.read_bytes()
    with a.catalogue.open("ab") as stream:
        stream.write(catalogue_before.splitlines(keepends=True)[1])
    with pytest.raises(ValueError, match="Duplicate catalogue"):
        mod.solve(a)
    a.catalogue.write_bytes(catalogue_before)
    write_text = Path.write_text

    def fail_summary(path, *args, **kwargs):
        if path.name == "summary.json":
            raise OSError("temporary write failure")
        return write_text(path, *args, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "write_text", fail_summary)
        with pytest.raises(OSError, match="temporary write failure"):
            mod.solve(a)
    assert not a.out.exists() and not list(tmp_path.glob(".doi-plan-*"))
    mod.solve(a)
    assert (a.out / "summary.json").read_bytes() == (tmp_path / "out" / "summary.json").read_bytes()
    a.out = tmp_path / "bad-membership"
    a.work_records.write_text(a.work_records.read_text().replace("x\t7\t70", "x\t7\t71"))
    with pytest.raises(ValueError, match="Invalid native membership"):
        mod.solve(a)
