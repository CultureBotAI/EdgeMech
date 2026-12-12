"""Test fixed-class citation ownership, ambiguous positions and record-local boundaries."""

import json
import shutil
import sqlite3
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_catalogue_classification_owners_20261211 import (
    doi_fields,
    owner_evidence,
    read_doi_pilot,
)


def sample():
    return {
        "General": {},
        "Safety information": {"risk assessment": {"biosafety level": "1", "@ref": 4}},
        "Reference": [
            {"@id": 4, "doi/url": "https://doi.org/10.5555/sample"},
            {"@id": 5, "doi/url": "10.5555/other"},
        ],
    }


def test_unique_immediate_parent_keeps_only_its_own_reference():
    state, positions, roles = owner_evidence(sample(), 7)
    assert state == "unique_source_field"
    assert positions[-1] == ["/7/Reference/0", 4]
    assert roles == ["doi", "10.5555/sample"]


@pytest.mark.parametrize(
    "change,expected",
    [
        ("competing_keyword", "possible_keyword_writer"),
        ("alternative_spelling", "possible_alternate_field_spelling"),
        ("scalar_keyword", "possible_keyword_writer"),
        ("duplicate_item", "absent_or_ambiguous_numbered_item"),
        ("invalid_ref", "missing_or_unresolved_immediate_reference"),
    ],
)
def test_competing_and_unresolved_sources_remain_unattributed(change, expected):
    record = sample()
    section = record["Safety information"]
    item = section["risk assessment"]
    if change == "competing_keyword":
        record["General"]["keywords"] = ["BSL-1"]
    elif change == "alternative_spelling":
        section["risk assessment"] = [item, {"biosafety level": "BSL-1", "@ref": 5}]
    elif change == "scalar_keyword":
        record["General"]["keywords"] = "tag1"
    elif change == "duplicate_item":
        record["Reference"].append(deepcopy(record["Reference"][0]))
    else:
        item["@ref"] = True
    assert owner_evidence(record, 7) == (expected, [], [])


@pytest.mark.parametrize(
    "reference,expected",
    [
        (4, "alternative_fields_same_numbered_source"),
        (5, "alternative_fields_different_numbered_sources"),
    ],
)
def test_alternative_fields_preserve_reference_consensus(reference, expected):
    record = sample()
    first = record["Safety information"]["risk assessment"]
    record["Safety information"]["risk assessment"] = [first, {**first, "@ref": reference}]
    state, positions, roles = owner_evidence(record, 7)
    assert state == expected
    assert positions[0][0] != positions[1][0]
    assert ("10.5555/other" in roles) == (reference == 5)


def test_numbered_dois_preserve_each_owner_and_the_full_literal():
    record = sample()
    record["Reference"][0]["doi/url"] = " https://doi.org/10.5555/Sample "
    field, = doi_fields(record, 7, owner_evidence(record, 7))
    item, = field["numbered_items"]
    assert item == {
        "item_pointer": "/7/Reference/0",
        "reference_id": 4,
        "doi_pointer": "/7/Reference/0/doi~1url",
        "raw_doi_value": " https://doi.org/10.5555/Sample ",
        "doi": "10.5555/sample",
    }
    assert field["reference_pointer"] == "/7/Safety information/risk assessment/@ref"


def test_competing_field_with_only_catalogue_reference_stays_visible():
    record = sample()
    section = record["Safety information"]
    original = section["risk assessment"]
    section["risk assessment"] = [original, {**original, "@ref": 5}]
    record["Reference"][1]["doi/url"] = "https://example.org/catalogue"
    evidence = owner_evidence(record, 7)
    assert evidence[0] == "alternative_fields_different_numbered_sources"
    one, two = doi_fields(record, 7, evidence)
    assert one["numbered_items"][0]["doi"] == "10.5555/sample"
    assert two["numbered_items"] == [
        {"item_pointer": "/7/Reference/1", "reference_id": 5, "doi_pointer": None,
         "raw_doi_value": None, "doi": None}
    ]
    record["General"]["keywords"] = ["1"]
    assert doi_fields(record, 7, owner_evidence(record, 7)) == []


def test_full_rejects_mutated_or_linked_pilot_before_population_scan(tmp_path):
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(b"{}")
    pilot.chmod(0o600)
    with pytest.raises(ValueError, match="pilot bytes"):
        read_doi_pilot(pilot)
    link = tmp_path / "link"
    link.symlink_to(pilot)
    with pytest.raises(OSError):
        read_doi_pilot(link)


def test_sqlite_batch_rejection_emits_no_rows(tmp_path):
    shell = shutil.which("sqlite3")
    if not shell:
        pytest.skip("The catalogue overlap report runs in the SQLite CLI")
    database = tmp_path / "map.sqlite"
    with sqlite3.connect(database) as conn:
        conn.executescript("CREATE TABLE pairs(ordinal, doi);"
                           "CREATE TABLE originals(ordinal, occurrence_id, row_sha256);")
    row = {
        "ordinal": 5978058, "occurrence_id": "fixture",
        "row_sha256": "f267f9300531dd01948e8f181a05fe804a9a8d43c91be4aa3f08aa6c0e5f5f07",
        "source_status": "unique_source_field", "doi_keys": ["10.1099/ijsem.0.004332"],
    }
    (tmp_path / "family.json").write_text(json.dumps({"original_count": 1, "rows": [row]}))
    (tmp_path / "cases.json").write_text(json.dumps({"originals": []}))
    script = Path(__file__).resolve().parents[1] / "scripts/adhoc/report_catalogue_numbered_doi_overlap_20261212.sql"
    result = subprocess.run(
        [shell, "-batch", "-readonly", "-header", "-tabs", "-cmd", ".parameter set :mode invalid",
         "-cmd", ".parameter set :family family.json", "-cmd", ".parameter set :cases cases.json",
         str(database)], cwd=tmp_path, input=script.read_text(), text=True, capture_output=True,
    )
    assert result.returncode != 0
    assert "CHECK constraint failed" in result.stderr
    assert result.stdout == ""
