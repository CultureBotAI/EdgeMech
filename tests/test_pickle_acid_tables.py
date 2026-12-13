"""Tests for source-to-table boundaries in the 2026-12-13 pickle comparison."""

import pytest

from scripts.adhoc.compare_pickle_acid_tables import DOI, FIELDS, compare


def comparison(chemical_label, n, table, fields=1):
    native_field = {
        "metabolite": chemical_label,
        "Chebi-ID": 17108,
        "kind of utilization tested": "builds acid from",
        "utilization activity": "-",
        "@ref": 42,
    }
    source = [(3, {"occurrence_id": "occ", "row_sha256": "row"}, 12, "CHEBI:17108")]
    records = {
        12: {
            "Name and taxonomic classification": {"strain designation": "strain A"},
            "Physiology and metabolism": {"metabolite utilization": [native_field] * fields},
            "Reference": [{"@id": 42, "doi/url": DOI}],
        }
    }
    tables = {"strain A": (9, 1, n, table)}
    return dict(zip(FIELDS, next(compare(source, records, tables)), strict=True))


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
