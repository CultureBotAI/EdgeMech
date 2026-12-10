"""Verify the paper-access join used for the September literature cohort."""

import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("join_microbedecoder_paper_readings_20261210")


def row(ordinal):
    return {
        "row_number": ordinal,
        "occurrence_id": str(ordinal),
        "row_sha256": str(ordinal),
        "labels": {"subject_label": "subject", "object_label": "object"},
        "fields": {"source_column": "Literature_Major_end_products"},
    }


def paper(doi, role, ordinal, status="no_text"):
    return {
        "doi": doi,
        "occurrences_by_role": {role: [ordinal]},
        "previous_text_kinds": [],
        "status": status,
    }


def test_canary_skips_other_notes_and_full_checks_them(reader, tmp_path):
    cohort = [row(10), row(20)]
    index = {"rows": [paper("a", "literal", 10), paper("b", "literal", 20)]}
    note = tmp_path / "first.md"
    note.write_text("Original 10 has an independently read abstract.")
    first = {
        "note": "first.md",
        "sha256": hashlib.sha256(note.read_bytes()).hexdigest(),
        "ordinals": [10],
        "extent": "publisher_abstract",
        "doi": "a",
        "url": "https://doi.org/a",
    }
    second = {**first, "ordinals": [20], "doi": "b", "note": "absent.md"}
    rows = reader.join(index, cohort, [first, second], tmp_path, selected=10)
    assert [(r["ordinal"], r["has_verified_text"]) for r in rows] == [(10, True)]
    with pytest.raises((FileNotFoundError, ValueError)):
        reader.join(index, cohort, [first, second], tmp_path)
    with pytest.raises(ValueError, match="note does not identify"):
        reader.join(index, cohort, [first, {**second, "note": "first.md"}], tmp_path)


def test_correction_alone_never_establishes_access_to_original(reader, tmp_path):
    original = paper("a", "historical_title_match", 10)
    correction = paper("b", "historical_correction_notice", 10, "verified_abstract")
    index = {"rows": [original, correction]}
    assert not reader.join(index, [row(10)], [], tmp_path)[0]["has_verified_text"]
    note = tmp_path / "source"
    note.write_text("original 10")
    added = {
        "note": "source",
        "ordinals": [10],
        "doi": "b",
        "extent": "publisher_abstract",
        "sha256": hashlib.sha256(note.read_bytes()).hexdigest(),
        "url": "https://doi.org/b",
    }
    with pytest.raises(ValueError, match="enrolled primary"):
        reader.join(index, [row(10)], [added], tmp_path)
    with pytest.raises(ValueError, match="differs from"):
        reader.join(index, [row(10), row(50)], [], tmp_path)
    with pytest.raises(ValueError, match="Repeated DOI"):
        reader.join({"rows": [original, original]}, [row(10)], [], tmp_path)
