"""Regression checks for physical occurrence versus original/DOI-pair coverage."""

import gzip
import hashlib
import importlib
import json
import sqlite3
from argparse import Namespace
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("count_remaining_field_pairs_20261213")


def test_partial_complete_and_duplicate_physical_originals(audit):
    inputs = [
        (1, "one", "a", "F", 1),
        (2, "two", "b", "P", 1),
        (3, "three", "c", "P", 1),
        (3, "three", "c", "U", 1),
        (4, "four", "d", "A", 0),
        (5, "five", "e", "F", 0),
    ]
    counts = {"N": (0, 0, 0), "A": (1, 0, 0), "F": (2, 1, 1), "P": (2, 2, 1), "U": (1, 1, 0)}
    result = audit.summarize(inputs, set(counts), counts, {1: ("one", "a"), 2: ("two", "b")})
    assert all(c["doi_keys"] == 1 for c in result["by_work"].values())
    assert result["totals"]["outside_census"] == 2
    assert result["qualifying_distinct_outside"] == 1
    assert result["by_work"]["partial"]["outside_census"] == 1
    assert result["by_work"]["complete"]["indexed_pairs"] == 2


def test_wrong_per_work_total_is_rejected(audit):
    with pytest.raises(ValueError, match="per-work report"):
        audit.summarize([(1, "one", "a", "F", 1)], {"F"}, {"F": (1, 1, 0)}, {1: ("one", "a")})


@pytest.mark.parametrize(("census", "pairs"), [
    ({1: ("same", "a"), 2: ("same", "b")}, []),
    ({1: ("same", "a")}, [(2, "same", "b", "F", 1)]),
    ({}, [(1, "same", "a", "F", 1), (2, "same", "b", "F", 1)]),
])
def test_occurrence_has_one_ordinal_across_sources(audit, census, pairs):
    with pytest.raises(ValueError, match="occurrence"):
        audit.summarize(pairs, {"F"}, {"F": (len(pairs), len(pairs), 0)}, census)


def sealed_source(root, flags=(1, 0), labels=("single_matching_field", "some_matching_fields")):
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    db_path = root / "lookup.sqlite"
    with closing(sqlite3.connect(db_path)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        db.execute("CREATE TABLE lookup(ordinal,occurrence_id,row_sha256,doi,qualification,sole_or_all)")
        db.executemany("INSERT INTO lookup VALUES(?,?,?,?,?,?)", [
            (1, "one", "a", "F", labels[0], flags[0]),
            (2, "two", "b", "F", labels[1], flags[1]),
        ])
        db.commit()

    census = root / "census.tsv"
    census.write_text("9\tnine\tc\tauthored\n")
    supplement = root / "extra.tsv"
    supplement.write_text("ordinal\toccurrence_id\trow_sha256\tdoi\tattribution\n")
    roster = root / "roster.tsv"
    roster.write_text("doi\nF\n")
    report = root / "field/full/work-witnesses.tsv.gz"
    report.parent.mkdir(parents=True)
    with gzip.open(report, "wt") as stream:
        stream.write("scope\tdoi\tindexed_pairs\tsole_or_all_pairs\talready_enrolled_pairs\n"
                     "all_keys\tF\t2\t1\t0\n")
    inputs = root / "field/inputs.json"
    inputs.write_text(json.dumps({
        k: {"file": p.name, "sha256": digest(p)}
        for k, p in dict(map=db_path, supplement=supplement, census=census, holdings=roster).items()
    }))
    handoff = root / "HANDOFF.sha256"
    handoff.write_text("".join(f"{digest(p)}  {p.relative_to(root)}\n" for p in (inputs, report, census)))
    return Namespace(root=root, census=root, handoff_sha256=digest(handoff), only_doi=None), db_path


@pytest.mark.parametrize(("flags", "labels"), [
    ((0, 1), ("single_matching_field", "some_matching_fields")),
    ((1, 0), ("single_matching_field", "unrecognized")),
])
def test_invalid_qualification_with_unchanged_counts(audit, tmp_path, flags, labels):
    args, _ = sealed_source(tmp_path, flags, labels)
    with pytest.raises(ValueError, match="qualification"):
        audit.run(args)


def test_unpinned_wal_cannot_change_the_sealed_database(audit, tmp_path):
    args, db_path = sealed_source(tmp_path)
    baseline = audit.run(args)
    assert baseline["totals"]["qualifying_pairs"] == 1
    with closing(sqlite3.connect(db_path)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO lookup VALUES(3,'three','c','F','qualified_owner',1)")
        writer.commit()
        assert db_path.with_suffix(".sqlite-wal").stat().st_size > 0
        with closing(sqlite3.connect(db_path)) as reader:
            assert reader.execute("SELECT count(*) FROM lookup").fetchone() == (3,)
        assert audit.run(args) == baseline
