"""Synthetic physical routes for the dated non-common structured-product citation report."""

import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    import report_noncommon_product_citations

    return report_noncommon_product_citations


@pytest.fixture
def inputs(tmp_path):
    source = tmp_path / "source.json"
    native = tmp_path / "native.sqlite"
    cohort = tmp_path / "cohort.sqlite"
    roster = tmp_path / "roster.tsv"
    docs = []
    with closing(sqlite3.connect(native)) as db:
        db.executescript("""
            CREATE TABLE phys(o INTEGER PRIMARY KEY,occ TEXT,h TEXT);
            CREATE TABLE selected(o INTEGER PRIMARY KEY,rec INTEGER);
            CREATE TABLE candidates(o INTEGER,doi TEXT);
            CREATE TABLE conservative(o INTEGER,doi TEXT);
            CREATE TABLE matchedrefs(o INTEGER,ix INTEGER,ptr TEXT,owner TEXT,rptr TEXT,literal TEXT);
            CREATE TABLE matching(o INTEGER,ix INTEGER,ptr TEXT);
            CREATE TABLE owners(o INTEGER,ix INTEGER,ptr TEXT,owner TEXT);
            CREATE TABLE typed(o INTEGER,ix INTEGER,ptr TEXT,owner TEXT,rptr TEXT,doi TEXT);
            CREATE TABLE natives(ix INTEGER PRIMARY KEY,rr TEXT);
        """)
        for n, fields, candidate, common in [
            (1, [["a", "b"], ["a"]], ["a", "b"], ["a"]),
            (2, [["b"], ["c"]], ["b", "c"], []),
            (3, [["b"], [""]], ["b"], []),
        ]:
            occ, digest = f"occ{n}", f"digest{n}"
            db.execute("INSERT INTO phys VALUES (?,?,?)", (n, occ, digest))
            db.execute("INSERT INTO selected VALUES (?,?)", (n, n))
            db.executemany("INSERT INTO candidates VALUES (?,?)", [(n, d) for d in candidate])
            db.executemany("INSERT INTO conservative VALUES (?,?)", [(n, d) for d in common])
            positions = []
            native_items = []
            for f, works in enumerate(fields):
                ptr = f"/{n}/fields/{f}"
                db.execute("INSERT INTO matching VALUES (?,?,?)", (n, n, ptr))
                refs = []
                for work in works:
                    i = len(native_items)
                    pointer = f"/{n}/Reference/{i}"
                    native_items.append({"@id": i, "doi/url": work, "title": "fixture"})
                    refs.append(
                        {
                            "native_ref": i,
                            "numbered_items": [
                                {"pointer": pointer, "typed_dois": [work] if work else []}
                            ],
                        }
                    )
                    coords = (n, n, ptr, str(i), pointer, work)
                    db.execute("INSERT INTO owners VALUES (?,?,?,?)", coords[:4])
                    db.execute("INSERT INTO matchedrefs VALUES (?,?,?,?,?,?)", coords)
                    if work:
                        db.execute("INSERT INTO typed VALUES (?,?,?,?,?,?)", coords)
                positions.append({"pointer": ptr, "references": refs})
            docs.append(
                {
                    "ordinal": n,
                    "occurrence_id": occ,
                    "row_sha256": digest,
                    "matching_fields": len(fields),
                    "raw_records": [{"index": n, "positions": positions}],
                    "candidate_dois": candidate,
                    "conservative_dois": common,
                }
            )
            db.execute("INSERT INTO natives VALUES (?,?)", (n, json.dumps(native_items)))
        db.commit()
    source.write_text(json.dumps({"rows": docs}), encoding="utf-8")
    with closing(sqlite3.connect(cohort)) as db:
        db.executescript("""
            CREATE TABLE cohort(co TEXT,o INTEGER,occ TEXT,h TEXT,pred TEXT);
            INSERT INTO cohort VALUES ('combined',1,'occ1','digest1','example');
            INSERT INTO cohort VALUES ('public_origin',1,'occ1','digest1','example');
            CREATE TABLE dc(o INTEGER,occ TEXT,h TEXT,doi TEXT,flag INTEGER);
            INSERT INTO dc VALUES (1,'occ1','digest1','b',1);
        """)
        db.commit()
    roster.write_text(
        "doi\tsigned_union_with_all_structured_products_eligible\nc\t5\na\t4\nb\t3\nz\t0\n"
    )
    return {
        "source": source,
        "native": native,
        "cohort": cohort,
        "registered": roster,
        "publisher_inclusive": roster,
    }


def manifest(tmp_path, inputs):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                name: {"path": file.name, "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}
                for name, file in inputs.items()
            }
        )
    )
    return path


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def test_pilot_full_competitors_and_mixed_common_bearing_original(tool, inputs, tmp_path):
    spec = manifest(tmp_path, inputs)
    tool.run(spec, tmp_path / "pilot", 1)
    (pilot,) = read(tmp_path / "pilot/candidate-pairs.tsv")
    assert (
        pilot["candidate_doi"],
        pilot["common_works_on_original"],
        pilot["supporting_fields"],
        pilot["public_m5_exact_strict_pairs"],
    ) == ("b", "1", "1", "1")
    tool.run(spec, tmp_path / "full")
    pairs = read(tmp_path / "full/candidate-pairs.tsv")
    assert len(pairs) == 4 and pairs[0] == pilot
    routes = read(tmp_path / "full/numbered-alternatives.tsv")
    assert {r["role"] for r in routes} == {"common_work", "candidate_work", "empty_doi_or_url"}
    counts = read(tmp_path / "full/registered.tsv")
    assert [r["doi"] for r in counts] == ["c", "a", "b", "z"]
    assert [r["candidate_pairs"] for r in counts] == ["1", "0", "3", "0"]
    assert sum(int(r["signed_union_with_all_structured_products_eligible"]) for r in counts) == 12


def test_wrong_source_coordinates_fail_before_publishing(tool, inputs, tmp_path):
    with closing(sqlite3.connect(inputs["native"])) as db:
        db.execute("UPDATE matchedrefs SET rptr='/wrong' WHERE o=2")
        db.commit()
    with pytest.raises(ValueError, match="numbered positions"):
        tool.run(manifest(tmp_path, inputs), tmp_path / "error", 2)
    assert not (tmp_path / "error").exists()


def test_wrong_cohort_identity_fails(tool, inputs, tmp_path):
    with closing(sqlite3.connect(inputs["cohort"])) as db:
        db.execute("UPDATE cohort SET h='other'")
        db.commit()
    with pytest.raises(ValueError, match="Cohort ordinal"):
        tool.run(manifest(tmp_path, inputs), tmp_path / "error", 1)


@pytest.mark.parametrize("change", ["swapped_counts", "missing_zero_key"])
def test_rosters_must_match_per_key_even_with_equal_totals(tool, inputs, tmp_path, change):
    path = tmp_path / "inclusive.tsv"
    old = inputs["registered"].read_text()
    if change == "swapped_counts":
        new = old.replace("a\t4", "a\t3").replace("b\t3", "b\t4")
    else:
        new = old.replace("z\t0\n", "")
    path.write_text(new)
    inputs["publisher_inclusive"] = path
    with pytest.raises(ValueError, match="per-key qualification"):
        tool.run(manifest(tmp_path, inputs), tmp_path / "inconsistent", 1)
    assert not (tmp_path / "inconsistent").exists()


@pytest.mark.parametrize("owner", [None, "unresolved"])
def test_field_without_numbered_target_remains_an_alternative(tool, inputs, tmp_path, owner):
    docs = json.loads(inputs["source"].read_text())
    position = docs["rows"][2]["raw_records"][0]["positions"][1]
    position["references"] = [] if owner is None else [{"native_ref": owner, "numbered_items": []}]
    inputs["source"].write_text(json.dumps(docs))
    with closing(sqlite3.connect(inputs["native"])) as db:
        db.execute("DELETE FROM matchedrefs WHERE o=3 AND ptr=?", (position["pointer"],))
        db.execute("DELETE FROM owners WHERE o=3 AND ptr=?", (position["pointer"],))
        if owner is not None:
            db.execute("INSERT INTO owners VALUES(3,3,?,?)", (position["pointer"], owner))
        db.commit()
    tool.run(manifest(tmp_path, inputs), tmp_path / "ok", 3)
    (pair,) = read(tmp_path / "ok/candidate-pairs.tsv")
    assert (pair["matching_fields"], pair["fields_without_typed_doi"]) == ("2", "1")
    _, competitor = read(tmp_path / "ok/numbered-alternatives.tsv")
    expected = "field_without_numbered_owner" if owner is None else "unresolved_numbered_owner"
    assert competitor["role"] == expected
    assert competitor["numbered_reference_id"] == (owner or "")
    assert competitor["numbered_item_pointer"] == ""
