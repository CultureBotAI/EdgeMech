"""Regression test for #321 dated residual record membership and version DOI counting."""

import csv
import gzip
import importlib
import json
import sys
from pathlib import Path

import pytest


def test_subtracted_members_and_shared_record_counts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    projector = importlib.import_module("project_bacdive_residual_record_versions_20261212")
    first = projector.CONTROL
    physical = {
        first: ("pilot", "p", 10),
        2: ("numbered", "n", 20),
        3: ("res1", "a", 20),
        4: ("res2", "b", 20),
        5: ("missing", "c", 30),
    }
    census = {4: ("res2", "b", "authored")}
    versions = {
        10: ("/0", "10.13145/bacdive10.20241212.9.2", "2024-12-12 / 9.2"),
        20: ("/1", "10.13145/bacdive20.20240510.9", "2024-05-10 / 9"),
    }
    roster = {versions[20][1]}
    inputs = (physical, {first}, {2}, census, roster, versions)
    data, summary = projector.project_rows(*inputs)
    rows = list(csv.DictReader(data.decode().splitlines(), delimiter="\t"))
    assert len(rows) == 5
    assert [(r["ordinal"], r["disposition"]) for r in rows] == [
        ("2", "numbered_item"),
        ("3", "residual"),
        ("4", "residual"),
        ("5", "residual"),
        (str(first), "catalogue_field"),
    ]
    assert summary["residual_occurrences_by_revision"] == {
        "2024-05-10 / 9": 2,
        "absent_raw_record": 1,
    }
    assert summary["residual_distinct_version_dois_by_revision"] == {"2024-05-10 / 9": 1}
    assert summary["distinct_residual_version_dois_in_v10"] == [versions[20][1]]
    assert summary["census765_by_disposition"] == {"residual": 1}
    assert rows[3]["record_version_doi"] == ""
    assert rows[3]["v10_citation_key_match"] == "0"
    census[4] = ("res2", "different", "authored")
    with pytest.raises(ValueError, match="census tuple differs"):
        projector.project_rows(*inputs)


def test_coherent_replacement_pilot_rejected_before_full_scan(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    projector = importlib.import_module("project_bacdive_residual_record_versions_20261212")
    data = b"ordinal\n3059063\n"
    (tmp_path / "originals.tsv.gz").write_bytes(gzip.compress(data, mtime=0))
    forged = {
        "physical_originals": 1,
        "dispositions": {"catalogue_field": 1},
        "uncompressed_table_sha256": projector.digest(data),
        "control": {"ordinal": 3059063},
        "added_field_bindings": 42,
    }
    (tmp_path / "summary.json").write_text(json.dumps(forged))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "project",
            "--repo",
            ".",
            "--root",
            ".",
            "--out",
            str(tmp_path / "full"),
            "--verified-pilot",
            str(tmp_path),
        ],
    )
    monkeypatch.setattr(projector, "measure", lambda *args: pytest.fail("Full scan started"))
    with pytest.raises(ValueError, match="Input digest differs"):
        projector.main()
    assert not (tmp_path / "full").exists()
