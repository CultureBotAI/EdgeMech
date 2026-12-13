"""Check inclusion and exclusion of oxygen references in the field coverage report."""

import importlib.util
import json
from pathlib import Path

import pytest

PATH = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/compare_oxygen_field_coverage_20261213.py"
)
spec = importlib.util.spec_from_file_location("oxygen_field_coverage", PATH)
coverage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coverage)


@pytest.fixture
def sources(monkeypatch):
    physical = [
        {
            "ordinal": n,
            "row_sha256": f"row-{n}",
            "candidate_dois": ["doi-a"],
            "existing_strict_dois": [],
        }
        for n in (1, 2)
    ]
    entries = {
        coverage.OXYGEN: json.dumps({"rows": physical}).encode(),
        coverage.AGREEMENT: (
            "1\trow-1\tboth\tsame_doi_on_all_references\t1\t2\t0\tdoi-a\n"
            "2\trow-2\tboth\tdoi_on_some_references\t1\t2\t1\tdoi-a\n"
        ).encode(),
        coverage.CATALOGUE: b"ordinal\n",
    }
    monkeypatch.setattr(coverage, "read_verified", lambda root, entry: entries[entry])
    return entries


def test_empty_alternative_is_excluded(sources):
    assert coverage.agreeing_citations(None) == {1: ("row-1", "doi-a")}


def test_frozen_catalogue_overlap_is_rejected(sources):
    sources[coverage.CATALOGUE] = b"ordinal\n1\n"
    with pytest.raises(ValueError, match="Overlap"):
        coverage.agreeing_citations(None)


def test_mismatching_row_identity_is_rejected(sources):
    sources[coverage.AGREEMENT] = sources[coverage.AGREEMENT].replace(b"row-1", b"wrong")
    with pytest.raises(ValueError, match="Oxygen source disagreement"):
        coverage.agreeing_citations(None)
