"""Check inclusion and exclusion of oxygen references in the field coverage report."""

import gzip
import hashlib
import importlib.util
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

PATH = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/compare_oxygen_field_coverage_20261213.py"
)
spec = importlib.util.spec_from_file_location("oxygen_field_coverage", PATH)
coverage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coverage)


@pytest.fixture
def sources(monkeypatch):
    physical = [
        {
            "ordinal": n,
            "row_sha256": f"row-{n}",
            "candidate_dois": ["doi-a"],
            "existing_strict_dois": [],
        }
        for n in (1, 2)
    ]
    entries = {
        coverage.OXYGEN: json.dumps({"rows": physical}).encode(),
        coverage.AGREEMENT: (
            "1\trow-1\tboth\tsame_doi_on_all_references\t1\t2\t0\tdoi-a\n"
            "2\trow-2\tboth\tdoi_on_some_references\t1\t2\t1\tdoi-a\n"
        ).encode(),
        coverage.CATALOGUE: b"ordinal\n",
    }
    monkeypatch.setattr(coverage, "read_verified", lambda root, entry: entries[entry])
    return entries


def test_empty_alternative_is_excluded(sources):
    assert coverage.agreeing_citations(None) == {1: ("row-1", "doi-a")}


def test_frozen_catalogue_overlap_is_rejected(sources):
    sources[coverage.CATALOGUE] = b"ordinal\n1\n"
    with pytest.raises(ValueError, match="Overlap"):
        coverage.agreeing_citations(None)


def test_mismatching_row_identity_is_rejected(sources):
    sources[coverage.AGREEMENT] = sources[coverage.AGREEMENT].replace(b"row-1", b"wrong")
    with pytest.raises(ValueError, match="Oxygen source disagreement"):
        coverage.agreeing_citations(None)


def write_pinned(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return name, hashlib.sha256(data).hexdigest()


def test_full_comparison_preserves_source_and_cohort_scopes(tmp_path, monkeypatch):
    physical = [
        {
            "ordinal": n,
            "row_sha256": f"h{n}",
            "candidate_dois": ["doi-a"],
            "existing_strict_dois": [],
        }
        for n in (1, 2)
    ]
    inputs = {
        "OXYGEN": json.dumps({"rows": physical}).encode(),
        "CATALOGUE": b"ordinal\n",
        "AGREEMENT": b"".join(
            f"{n}\th{n}\tstructured\tsame_doi_on_all_references\t1\t1\t0\tdoi-a\n".encode()
            for n in (1, 2)
        ),
    }
    for name, data in inputs.items():
        monkeypatch.setattr(coverage, name, write_pinned(tmp_path, name, data))

    columns = (
        "doi\tqualified_field\tqualified_field_in_census\t"
        "qualified_field_in_census_public_m5\tqualified_field_in_census_registered_m5\n"
    )
    for cutoff, frozen_mixed in ((1102, 5), (1103, 6)):
        path = tmp_path / f"non-subclass-predicate-coverage-{cutoff}-20261213" / "cohort.sqlite"
        path.parent.mkdir()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE v(co TEXT,o INTEGER,h TEXT,scope TEXT)")
            db.executemany(
                "INSERT INTO v VALUES (?,?,?,'retained')",
                [
                    ("combined", 1, "h1"),
                    ("combined", 2, "h2"),
                    ("combined", 3, "h3"),
                    ("public_origin", 2, "h2"),
                    ("public_origin", 3, "h3"),
                    ("registered", 3, "h3"),
                ],
            )
        snapshot = {
            "census_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "export": f"export-{cutoff}",
        }
        monkeypatch.setitem(coverage.CUTOFFS, cutoff, snapshot)
        for roster in ("registered", "publisher-inclusive"):
            tsv = columns + f"doi-a\t9\t{frozen_mixed}\t3\t1\n"
            if roster == "publisher-inclusive":
                tsv += "doi-extra\t0\t0\t0\t0\n"
            _, snapshot[roster] = write_pinned(
                tmp_path, f"export-{cutoff}/{roster}/by-doi.tsv.gz", gzip.compress(tsv.encode())
            )
            rows = coverage.comparison(tmp_path, cutoff, roster)
            assert rows[0] == {
                "doi": "doi-a",
                "frozen_eligible": 9,
                "oxygen_agreement_eligible": 2,
                "union_eligible": 11,
                "frozen_mixed": frozen_mixed,
                "oxygen_agreement_mixed": 2,
                "union_mixed": frozen_mixed + 2,
                "frozen_public_m5": 3,
                "oxygen_agreement_public_m5": 1,
                "union_public_m5": 4,
                "frozen_registered_m5": 1,
                "oxygen_agreement_registered_m5": 0,
                "union_registered_m5": 1,
            }
            assert coverage.comparison(tmp_path, cutoff, roster, "doi-a") == rows[:1]
            if roster == "registered":
                assert len(rows) == 1
            else:
                assert len(rows) == 2 and rows[1]["doi"] == "doi-extra"
                assert all(value == 0 for key, value in rows[1].items() if key != "doi")
