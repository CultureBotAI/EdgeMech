"""Check that release citations keep the exact occurrence identity, multiplicity and source."""

import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def roster(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("export_release_doi_occurrences_20261211")


def test_roster_keeps_repeated_rows_distinct_and_deduplicates_doi_tokens(roster):
    header = ["predicate", "primary_knowledge_source", "publications"]
    raw = b"x:p\tinfores:bacdive\tDOI:10.1234/ABC|https://doi.org/10.1234/abc\n"
    sha = hashlib.sha256(raw).hexdigest()
    doi = "10.1234/abc"
    first = roster.PILOT
    rows = [(first - 1, b"infores:bacdive\tother\tDOI:10.1234/x\n", ""), (first, raw, sha),
            (first + 1, raw, sha)]
    reference = {
        "physical_control": {"ordinal": first, "physical_sha256": sha, "publication_doi_to_native_role": {doi: "both"}},
        "by_doi": {doi: {"both": 1, "reference_doi": 1}},
        "counts": {"eligible_primary_rows": 2, "rows_with_publication_doi": 2},
    }
    data, pilot, counts = roster.make_roster(rows, header, reference)
    assert counts == {"eligible_primary_rows": 2, "rows": 2, "distinct_dois": 1, "by_predicate": {"x:p": 2}}
    assert data.splitlines() == [roster.HEADER.rstrip(), pilot.rstrip(), f"{first + 1}\t{sha}\tx:p\t{doi}".encode()]
    with pytest.raises(ValueError, match="identity or ordering"):
        roster.make_roster(rows + [rows[-1]], header, reference)
    with pytest.raises(ValueError, match="identity or ordering"):
        roster.make_roster([(first, raw, "wrong")], header, reference)
    with pytest.raises(ValueError, match="independent occurrence counts"):
        roster.make_roster(rows, header, dict(reference, by_doi={"10.1234/another": {"both": 2}}))


@pytest.mark.parametrize("publication", [b"10.1234/a|doi:10.1234/b", b"example.com/10.1234/a"])
def test_changed_release_shape_requires_investigation(roster, publication):
    raw = b"infores:bacdive\tx:p\t" + publication
    with pytest.raises(ValueError, match="DOI spelling or multiplicity"):
        roster.make_roster([(roster.PILOT, raw, hashlib.sha256(raw).hexdigest())],
                           ["primary_knowledge_source", "predicate", "publications"], {})
