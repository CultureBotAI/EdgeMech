"""Check the physical and citation joins used for the three-product DOI export."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_product_citation_coverage_20261213")


def test_counts_include_each_new_pair_once_in_its_own_cohort(reader):
    row = {
        "ordinal": 3,
        "occurrence_id": "uid",
        "row_sha256": "hash",
        "predicate": "METPO:2000202",
        "existing_strict_dois": ["old"],
        "conservative_dois": ["old", "catalogue", "new", "new"],
    }
    catalogue = [
        {
            "ordinal": "3",
            "occurrence_id": "uid",
            "row_sha256": "hash",
            "doi": "catalogue",
            "attribution": "unique_source_field",
        }
    ]
    members = {("combined", 3, "uid", "hash", "METPO:2000202")}
    assert reader.additional_counts([row], catalogue, members) == {
        "new": {"eligible": 1, "mixed": 1}
    }
    with pytest.raises(ValueError, match="Conflicting census identity"):
        reader.additional_counts([row], [], {("combined", 3, "different", "hash", "METPO:2000202")})


def test_missing_roster_key_fails_even_during_single_doi_pilot(reader):
    row = {"doi": "control"}
    for view in reader.VIEWS:
        for field in ("frozen", "oxygen_agreement", "union"):
            row[f"{field}_{view}"] = "0"
    with pytest.raises(ValueError, match="missing"):
        reader.extend_roster([row], {"absent": {"eligible": 1}}, "control")
    assert (
        reader.extend_roster([row], {"control": {"eligible": 2}}, "control")[0]["union_eligible"]
        == 2
    )
