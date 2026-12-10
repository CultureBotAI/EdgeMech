"""Exercise literal strain linkage, historical role boundaries, and saved canary integrity."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import trace_literature_bacdive_citations_20261210 as trace  # noqa: E402


def record(record_id, deposits):
    return {
        "General": {"BacDive-ID": record_id},
        "External links": {"culture collection no.": deposits},
    }


def test_exact_deposits_keep_both_shared_and_competing_owners():
    native = {
        1: {"Strain": "DSM 10;ATCC 9;NA", "Literature_Strain": "DSM 100"},
        2: {"Strain": "DSM 10", "Literature_Strain": ""},
    }
    first, second = record(7, "DSM 10, ATCC 9"), record(9, "DSM 10, ATCC 90")
    selected, candidates = trace.scan_deposits(enumerate([first, second]), native, {0})
    assert list(selected) == [0]
    assert trace.deposit_candidates(native[1], candidates)[
        "raw_indices_matching_all_found_tokens"
    ] == [0]
    assert trace.deposit_candidates(native[2], candidates)[
        "raw_indices_matching_all_found_tokens"
    ] == [0, 1]
    assert trace.field_matches(native[1], first, 0)["Literature_Strain"] == []
    with pytest.raises(ValueError, match="absent"):
        trace.scan_deposits(enumerate([first]), native, {2})


def test_text_versions_and_external_items_keep_distinct_roles(monkeypatch):
    raw = dict(record(9, "DSM 8"), items=[{"doi": "10.x/aa"}, {"doi": "10.x/bb"}])

    def citation(role, i):
        return dict(
            pointer=f"/0/items/{i}/doi",
            role=role,
            raw_doi=raw["items"][i]["doi"],
            character_span=[0, 7],
            normalized_doi=raw["items"][i]["doi"],
        )

    mentions = [citation("record_doi", 0), citation("bibliography_doi", 1)]
    monkeypatch.setattr(
        trace,
        "record_citations",
        lambda *args: dict(doi_occurrences=mentions, malformed_source_doi_leads=[]),
    )
    monkeypatch.setattr(
        trace,
        "citation_identity",
        lambda bid, mention, *args: {"acquisition_doi": mention["normalized_doi"]},
    )
    rows = trace.citations(SimpleNamespace(db=None, malformed={}), raw, 0, ({}, {}))[
        "doi_occurrences"
    ]
    assert rows[0]["citation_scope"] == "bacdive_record_version"
    assert "identity" not in rows[0] and rows[1]["identity"] == {"acquisition_doi": "10.x/bb"}
    mentions[0]["pointer"] = "/1/items/0/doi"
    with pytest.raises(ValueError, match="another raw record"):
        trace.citations(SimpleNamespace(db=None, malformed={}), raw, 0, ({}, {}))


def test_missing_id_needs_independent_banks_unique_record_and_species():
    tax = {"species": "Example species"}
    raw = {0: record(7, "DSM 10, ATCC 9") | {"Name and taxonomic classification": tax}}
    src = dict(
        Genus="Example", Species="species", Literature_Genus="Prior", Literature_Species="species"
    )
    a = {"raw_index": 0}
    matches = {"DSM 10": [a], "ATCC 9": [a]}

    def evaluate(found):
        return trace.corroborate_missing_id(src, {"exact_token_matches": found}, raw, set(), 1)

    assert evaluate(matches)["owner_bacdive_id"] == 7
    assert not evaluate(matches)["native_literature_species_matches_central"]
    assert evaluate({"DSM 10": [a], "DSM 11": [a], "7": [a]}) is None
    assert evaluate(matches | {"ATCC 9": [a, {"raw_index": 1}]}) is None
    assert trace.corroborate_missing_id(src, {"exact_token_matches": matches}, raw, {1}, 1) is None
    raw[0]["Name and taxonomic classification"] = [tax, {"species": "Other species"}]
    assert evaluate(matches) is None


def test_saved_pilot_requires_exact_bytes_private_mode_and_regular_file(tmp_path):
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(b"genuine")
    pilot.chmod(0o600)
    trace.verify_saved_pilot(pilot, b"genuine")
    with pytest.raises(ValueError, match="private copy"):
        trace.verify_saved_pilot(pilot, b"changed")
    pilot.chmod(0o644)
    with pytest.raises(ValueError, match="private copy"):
        trace.verify_saved_pilot(pilot, b"genuine")
    link = tmp_path / "symlink"
    link.symlink_to(pilot)
    with pytest.raises(OSError):
        trace.verify_saved_pilot(link, b"genuine")
