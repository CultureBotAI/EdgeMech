"""Check the physical and citation joins used for the three-product DOI export."""

import importlib
import sqlite3
from contextlib import closing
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
    members = {("combined", 3, "uid", "hash", "METPO:2000202", "infores:bacdive", "authored")}
    assert reader.additional_counts(
        [row], reader.qualified_catalogue_pairs(catalogue), members
    ) == {"new": {"eligible": 1, "mixed": 1}}
    with pytest.raises(ValueError, match="Conflicting census identity"):
        reader.additional_counts([dict(row, row_sha256="different")], set(), members)


def test_asymmetric_nested_membership_and_unchanged_frozen_counts(reader):
    rows = []
    members = set()
    for n, cohorts in enumerate(
        [
            ("combined",),
            ("combined", "public_origin"),
            ("combined", "public_origin", "registered"),
        ],
        1,
    ):
        row = dict(
            ordinal=n,
            occurrence_id=f"occ{n}",
            row_sha256=f"h{n}",
            predicate="METPO:2000222",
            conservative_dois=["example"],
            existing_strict_dois=[],
        )
        rows.append(row)
        for cohort in cohorts:
            members.add(
                (cohort, n, f"occ{n}", f"h{n}", row["predicate"], "infores:bacdive", "authored")
            )
    counts = reader.additional_counts(rows, set(), members)
    prior = {"doi": "example"}
    for view in reader.VIEWS:
        prior.update(
            {f"frozen_{view}": "10", f"oxygen_agreement_{view}": "4", f"union_{view}": "14"}
        )
    (output,) = reader.extend_roster([prior], counts)
    for view, n in {"eligible": 3, "mixed": 3, "public_m5": 2, "registered_m5": 1}.items():
        assert output[f"frozen_{view}"] == 10
        assert output[f"oxygen_agreement_{view}"] == 4
        assert output[f"three_product_additional_{view}"] == n
        assert output[f"union_{view}"] == 14 + n


def test_complete_census_delta_and_previous_field_coverage(reader):
    earlier = (
        "combined",
        1931106,
        "bactotraits-occurrence",
        "digest",
        "relation",
        "infores:bactotraits",
        "m1_only_six_axis",
    )
    prior = {earlier}
    added = reader.ADDITION_1104
    current = {earlier, added}
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE lookup(ordinal, sole_or_all)")
        reader.verify_carry_forward(prior, current, set(), db)
        with pytest.raises(ValueError, match="membership"):
            reader.verify_carry_forward(prior, {added}, set(), db)
        with pytest.raises(ValueError, match="membership"):
            reader.verify_carry_forward(
                prior, {earlier, (*added[:-2], "infores:bacdive", added[-1])}, set(), db
            )
        with pytest.raises(ValueError, match="earlier field"):
            reader.verify_carry_forward(prior, current, {(added[1], added[2], added[3], "doi")}, db)
        db.execute("INSERT INTO lookup VALUES (?, 1)", (added[1],))
        with pytest.raises(ValueError, match="earlier field"):
            reader.verify_carry_forward(prior, current, set(), db)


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
