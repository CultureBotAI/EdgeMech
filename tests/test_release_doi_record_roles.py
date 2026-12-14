"""Exercise literature role overlap, locator ambiguity and duplicate DOI spellings."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("verify_release_doi_roles_arrow_20261211")


@pytest.mark.parametrize(("locators", "expected"), [
    (set(), "no_locator"),
    ({4, 7}, "multiple_locators"),
    ({8}, "missing_record"),
    ({9}, "duplicate_records"),
    ({1}, "numbered_only"),
    ({2}, "bibliography_only"),
    ({3}, "both"),
    ({4}, "neither"),
])
def test_unique_physical_record_role(verifier, locators, expected):
    indices = {1: {10}, 2: {20}, 3: {30}, 4: {40}, 9: {90, 91}}
    doi = "10.1234/example"
    roles = {(10, doi): {"reference_doi"}, (20, doi): {"bibliography_doi"},
             (30, doi): {"reference_doi", "bibliography_doi"},
             (40, "10.1234/another"): {"reference_doi"}}
    assert verifier.classify(locators, doi, indices, roles) == expected


def test_deduplicate_within_release_ordinal(verifier):
    tokens, dois, other = verifier.publication_keys(
        b"DOI:10.1234/ABC |https://doi.org/10.1234/abc|https://bacdive.dsmz.de/strain/13"
    )
    assert dois == {"10.1234/abc"}
    assert other == 0
    assert verifier.locator_ids((b"kgmicrobe.strain:bacdive_13", b"X:1"), tokens) == {13}


def test_unrecognized_host_is_not_a_doi_or_record_locator(verifier):
    tokens, dois, other = verifier.publication_keys(b"https://somewhere.test/10.1234/a")
    assert dois == set()
    assert other == 1
    assert verifier.locator_ids((b"NOT_A_STRAIN:13", b"X:1"), tokens) == set()


def test_canonical_key_and_unrecognized_doi_text_can_coexist(verifier):
    _, dois, other = verifier.publication_keys(
        b"10.1234/foo|http://dx.doi.org/10.1234/bar|unrelated 10.0.0.1/2"
    )
    assert dois == {"10.1234/foo"}
    assert other == 1


def test_portable_join_requires_original_uniqueness_and_recounts_hosts(monkeypatch):
    import hashlib
    import json

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    join = importlib.import_module("check_release_doi_portable_holdings_20261211")
    key = "10.1234/a"
    by_work = {key: {"reference_doi": 3}}
    expected = json.dumps({key: {"numbered_only": 3}}, separators=(",", ":"))
    independent = {"per_doi_role_counts_sha256": hashlib.sha256(expected.encode()).hexdigest(),
                   "rows_by_doi_count": {"1": 3}}
    row = {"literal_doi": key, "m1_body": "0", "m5_body": "1",
           "m1_held": "1", "m5_held": "1"}
    counts = join.summarize(by_work, independent, [row])
    assert counts["M1"] == {"other_bytes": {"doi_keys": 1, "originals": 3}}
    assert counts["M5"] == counts["union"] == {"body": {"doi_keys": 1, "originals": 3}}
    with pytest.raises(ValueError, match="lacks"):
        join.summarize(by_work, independent, [])
    independent["rows_by_doi_count"] = {"1": 1, "2": 1}
    with pytest.raises(ValueError, match="distinct physical"):
        join.summarize(by_work, independent, [row])
