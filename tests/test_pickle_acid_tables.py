"""Tests for source-to-table boundaries in the 2026-12-13 pickle comparison."""

import csv
import gzip
import hashlib
import runpy
import sqlite3
from pathlib import Path

import pytest

AUDIT = runpy.run_path(
    str(Path(__file__).parents[1] / "scripts/adhoc/compare_pickle_acid_tables.py")
)
DOI = AUDIT["DOI"]


def comparison(chemical_label, n, table, fields=1, extra_refs=(), positive=False, activity="-"):
    native_field = {
        "metabolite": chemical_label,
        "Chebi-ID": 17108,
        "kind of utilization tested": "builds acid from",
        "utilization activity": activity,
        "@ref": 42,
    }
    source = [(3, {"occurrence_id": "occ", "row_sha256": "row"}, 12, "CHEBI:17108")]
    records = {
        12: {
            "Name and taxonomic classification": {"strain designation": "strain A"},
            "Physiology and metabolism": {"metabolite utilization": [native_field] * fields},
            "Reference": [{"@id": 42, "doi/url": DOI}, *extra_refs],
        }
    }
    tables = {"strain A": (9, 1, n, table)}
    output = next(AUDIT["compare"](source, records, tables, positive))
    fields = [*AUDIT["FIELDS"], "native_activity"] if positive else AUDIT["FIELDS"]
    return dict(zip(fields, output, strict=True))


@pytest.mark.parametrize(
    "n,sign,expected",
    [
        (1, "–", "singleton_negative"),
        (3, "–", "group_negative"),
        (3, "d", "group_variable"),
        (1, "+w", "singleton_positive_or_weak"),
    ],
)
def test_one_strain_and_groups_keep_reported_sign(n, sign, expected):
    row = comparison("D-arabinose", n, {"d-arabinose": ("D-Arabinose", [sign])})
    assert row["comparison"] == expected
    assert row["table_value"] == sign


def test_other_stereoisomer_does_not_supply_the_cell():
    row = comparison("D-arabinose", 1, {"l-arabinose": ("L-Arabinose", ["–"])})
    assert row["comparison"] == "no_exact_table_label"
    assert row["table_value"] == ""


def test_multiple_candidate_fields_cannot_be_claimed_as_one():
    with pytest.raises(ValueError, match="exactly one negative field"):
        comparison("D-arabinose", 1, {}, fields=2)


def test_conflicting_native_reference_ids_are_ambiguous():
    with pytest.raises(ValueError, match="unique immediate paper"):
        comparison("D-arabinose", 1, {}, extra_refs=[{"@id": 42, "doi/url": "other"}])


def test_modified_native_archive_is_rejected(tmp_path):
    raw = tmp_path / "raw.json"
    raw.write_text('[{"General": {"BacDive-ID": 12}}]')
    with pytest.raises(ValueError, match="frozen archive"):
        AUDIT["native_records"](raw, {12})


@pytest.mark.parametrize(
    ("table_sign", "expected"),
    [("+", "positive"), ("+w", "weak_positive"), ("d", "variable"), ("–", "negative")],
)
def test_positive_source_does_not_determine_paper_sign(table_sign, expected):
    row = comparison(
        "D-arabinose",
        3,
        {"d-arabinose": ("D-Arabinose", [table_sign])},
        positive=True,
        activity="+",
    )
    assert row["native_activity"] == "+"
    assert row["comparison"] == "group_" + expected
    assert row["table_value"] == table_sign


def test_positive_missing_label_and_wrong_native_sign():
    row = comparison(
        "D-arabinose", 1, {"l-arabinose": ("L-Arabinose", ["+"])}, positive=True, activity="+"
    )
    assert row["comparison"] == "no_exact_table_label"
    assert row["table_value"] == ""
    with pytest.raises(ValueError, match="one positive field"):
        comparison("D-arabinose", 1, {}, positive=True)


def test_positive_sqlite_pair_requires_one_qualified_row_per_original(tmp_path, monkeypatch):
    db = tmp_path / "pairs.sqlite"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE lookup (ordinal, doi, occurrence_id, row_sha256, qualification, sole_or_all)"
        )
        conn.executemany(
            "INSERT INTO lookup VALUES (?, ?, 'id', 'digest', 'matched_unique_position', ?)",
            [(3, DOI, 1), (4, DOI, 0), (5, DOI, 1), (5, DOI, 1), (6, "other", 1)],
        )
        conn.execute(
            "INSERT INTO lookup VALUES (8, ?, 'id', 'digest', 'some_matching_fields', 1)", (DOI,)
        )
    read = AUDIT["positive_pairs"]
    with pytest.raises(ValueError, match="verified seven-source"):
        read(db, [3])
    monkeypatch.setitem(
        read.__globals__, "FIELD_LOOKUP_SHA", hashlib.sha256(db.read_bytes()).hexdigest()
    )
    assert read(db, [3])[3]["occurrence_id"] == "id"
    for rejected in (4, 5, 6, 7, 8):
        with pytest.raises(ValueError, match="one qualified lookup pair"):
            read(db, [rejected])


@pytest.mark.parametrize("defect", ["missing_pair", "swapped_id", "missing_release", "none"])
def test_release_and_pair_identity(tmp_path, monkeypatch, defect):
    columns = [
        "kgmicrobe.strain:bacdive_12",
        "METPO:2000028",
        "CHEBI:17108",
        "RO:0000057",
        "infores:bacdive",
        *([""] * 16),
        f"doi:{DOI}",
    ]
    physical = ("\t".join(columns) + "\n").encode()
    digest = hashlib.sha256(physical).hexdigest()
    numbered = tmp_path / "numbered.tsv"
    full = b"4:" + physical + b"5:" + physical
    numbered.write_bytes(b"4:" + physical if defect == "missing_release" else full)
    read = AUDIT["paired_rows"]
    monkeypatch.setitem(read.__globals__, "NUMBERED_RELEASE_SHA", hashlib.sha256(full).hexdigest())
    pairs = tmp_path / "pairs.tsv.gz"
    with gzip.open(pairs, "wt", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["ordinal", "source_class", "doi", "row_sha256", "occurrence_id"])
        for ordinal in (3, 4):
            if defect == "missing_pair" and ordinal == 4:
                continue
            identifier = AUDIT["occurrence_id"](
                manifest_sha256=AUDIT["RELEASE_MANIFEST_SHA"],
                member="merged-kg_edges.tsv",
                member_sha256=AUDIT["EDGE_MEMBER_SHA"],
                row_number=7 - ordinal if defect == "swapped_id" else ordinal,
                row_sha256=digest,
            )
            writer.writerow([ordinal, "unique_entry", DOI, digest, identifier])
    if defect == "none":
        assert [r[0] for r in read(pairs, numbered, None)] == [3, 4]
        assert [r[0] for r in read(pairs, numbered, 3)] == [3]
    else:
        message = {
            "missing_pair": "Missing qualified DOI pair",
            "missing_release": "Numbered release cohort",
            "swapped_id": "Mismatched occurrence identity",
        }[defect]
        with pytest.raises(ValueError, match=message):
            list(read(pairs, numbered, None))
