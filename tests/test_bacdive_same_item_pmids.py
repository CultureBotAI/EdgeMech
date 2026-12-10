"""Regress same-item and field-owner boundaries for the December BacDive acquisition roster."""

import importlib
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return (
        importlib.import_module("bacdive_same_item_pmids_20261209"),
        importlib.import_module("catalog_bacdive_dois_20261209"),
    )


def roster_for(modules, record):
    audit, catalog = modules
    record["General"] = {"BacDive-ID": 3, "doi": "10.1234/record"}
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(catalog.SCHEMA)
        catalog.insert_record(db, 0, record)
        roster = {}
        shapes = Counter()
        audit.add_record(roster, db, 0, record, shapes)
        return roster, audit.summarize(roster) | {"shapes": shapes}


def test_record_bibliography_does_not_inherit_other_items_pmid_or_reference(modules):
    roster, summary = roster_for(
        modules,
        {
            "Reference": [
                {"@id": 10, "doi/url": "10.1234/a", "pubmed": 15},
                {"@id": 11, "doi/url": "10.1234/b", "journal": "Recorded journal"},
            ],
            "External links": {
                "literature": [
                    {"DOI": "10.1234/a", "Pubmed-ID": "15"},
                    {"DOI": "10.1234/c"},
                    {"Pubmed-ID": 30},
                ]
            },
            "metadata": {"@ref": 10},
        },
    )
    assert set(roster) == {"10.1234/a", "10.1234/b", "10.1234/c"}
    assert summary["doi_pmid_pairs"] == 1
    a = roster["10.1234/a"]
    assert sorted(a["same_item_pmids"]["15"]) == ["bibliography_doi", "reference_doi"]
    assert a["examples"]["raw_owner_link"]["reference_id"] == "10"
    assert "ref_pointer" not in a["examples"]["raw_owner_link"]
    assert not roster["10.1234/b"]["same_item_pmids"]
    assert roster["10.1234/b"]["metadata_triage"] == "journal_field_without_pmid"
    assert "raw_owner_link" not in roster["10.1234/c"]["examples"]


def test_conflicts_and_shared_pmids_are_flagged_without_collapsing_keys(modules):
    roster, summary = roster_for(
        modules,
        {
            "External links": {
                "literature": [
                    {"DOI": "10.1234/a", "Pubmed-ID": "0015"},
                    {"DOI": "10.1234/a", "Pubmed-ID": 16},
                    {"DOI": "10.1234/b", "Pubmed-ID": 15},
                ]
            }
        },
    )
    assert summary["dois_with_multiple_reported_pmids"] == ["10.1234/a"]
    assert summary["pmids_reported_for_multiple_dois"] == {"15": ["10.1234/a", "10.1234/b"]}
    assert roster["10.1234/a"]["shared_pmids"] == ["15"]


def test_duplicate_refid_separate_pmids_and_no_field_assignment(modules):
    roster, _ = roster_for(
        modules,
        {
            "Reference": [
                {"@id": 4, "doi/url": "10.1234/a", "pubmed": "5"},
                {"@id": "04", "doi/url": "10.1234/b", "pubmed": 6},
            ],
            "metadata": {"@ref": 4},
        },
    )
    a = roster["10.1234/a"]
    assert list(a["same_item_pmids"]) == ["5"]
    assert a["mentions"]["ambiguous_reference_owner_link"] == 1
    assert "raw_owner_link" not in a["examples"]


@pytest.mark.parametrize(
    "item",
    [
        {"DOI": "10.1234/a 10.1234/b", "Pubmed-ID": 15},
        {"DOI": "10.1234/a", "doi": "10.1234/b", "Pubmed-ID": 15},
    ],
)
def test_withhold_unresolved_pairing_when_item_lists_two_distinct_dois(modules, item):
    roster, summary = roster_for(modules, {"External links": {"literature": item}})
    assert set(roster) == {"10.1234/a", "10.1234/b"}
    assert summary["doi_pmid_pairs"] == 0
    assert summary["mentions"]["withheld_multiple_dois_in_field"] == 2


def test_invalid_pmid_is_visible_and_scheme_typing_is_independent(modules):
    roster, _ = roster_for(
        modules,
        {
            "Reference": {
                "@id": 4,
                "doi/url": "10.60712/si-id20.1",
                "pubmed": True,
                "title": "Entry",
            }
        },
    )
    row = roster["10.60712/si-id20.1"]
    assert row["resource_type_from_scheme"] == "StrainInfo dataset"
    assert not row["same_item_pmids"]
    assert row["mentions"]["with_invalid_pmid_field"] == 1


def test_publish_refuses_replacement_including_matching_bytes(modules, tmp_path):
    target = tmp_path / "roster.json.gz"
    modules[0].publish(target, b"fixture")
    assert target.read_bytes() == b"fixture" and target.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        modules[0].publish(target, b"fixture")


def test_publish_requires_private_mode_in_final_path_observation(modules, tmp_path, monkeypatch):
    target = tmp_path / "private.json.gz"
    real_lstat = Path.lstat

    def observed_lstat(path):
        observed = real_lstat(path)
        if path == target:
            values = list(observed)
            values[0] |= 0o040
            return os.stat_result(values)
        return observed

    monkeypatch.setattr(Path, "lstat", observed_lstat)
    with pytest.raises(ValueError, match="Final private output identity or mode"):
        modules[0].publish(target, b"synthetic")


def test_structural_inventory_includes_items_without_typed_dois(modules):
    roster, summary = roster_for(
        modules,
        {
            "External links": {
                "literature": [
                    {"Pubmed-ID": [4, 5], "DOI": ["10.1234/a", "10.1234/b"]},
                    {"Pubmed-ID": "14; 15"},
                ]
            }
        },
    )
    assert roster == {}
    assert summary["shapes"]["bibliography_doi_items"] == 2
    assert summary["shapes"]["items_with_doi_array"] == 1
    assert summary["shapes"]["items_with_pmid_array"] == 1
    assert summary["shapes"]["items_with_plural_pmid_text"] == 1
