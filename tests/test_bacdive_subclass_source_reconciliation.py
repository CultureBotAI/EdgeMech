"""Keep classification references distinct from record-version identifiers."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from reconcile_bacdive_subclass_sources_514_20261211 import report, taxonomy_source  # noqa: E402


def test_reference_roles_and_pointers():
    entry = {"@id": 5, "doi/url": "https://www.dsmz.de/example"}
    roles = taxonomy_source(7, "5", entry, "10.13145/bacdive.synthetic")
    assert roles["field_publication_identifiers"] == []
    assert roles["catalogue_reference"]["pointer"] == "/7/Reference/0"
    assert roles["catalogue_reference"]["local_reference_id"] == 5
    assert roles["record_version_doi"] == "10.13145/bacdive.synthetic"
    with pytest.raises(ValueError):
        taxonomy_source(7, 6, entry, "10.13145/bacdive.synthetic")
    with pytest.raises(ValueError):
        taxonomy_source(
            7,
            5,
            {"@id": 5, "doi/url": "https://doi.org/10.1234/example"},
            "10.13145/bacdive.synthetic",
        )


def test_eligibility_and_occurrence_multiplicity():
    source = {"ordinal": 1, "occurrence_id": "u", "row_sha256": "r", "family": "synthetic"}
    physical = dict(source, eligible=True)
    assert report([source], {"rows": [physical]})["by_family"] == {"synthetic": 1}
    with pytest.raises(ValueError):
        report([source], {"rows": [dict(physical, eligible=False)]})
    with pytest.raises(ValueError):
        report([source, dict(source, ordinal=2)], {"rows": [physical, dict(physical, ordinal=2)]})
