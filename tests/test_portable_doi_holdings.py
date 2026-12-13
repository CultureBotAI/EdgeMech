"""Regression tests for exact DOI aliases and publication availability."""

import pytest

from scripts.adhoc.tabulate_bacdive_doi_holdings import holdings


def test_surviving_alias_requires_its_own_verified_match():
    pdf = {
        "kind": "pdf",
        "object_sha256": "digest",
        "size_bytes": 100,
        "identifiers": ["DOI:10.1/A", "doi:10.1/b", "pmid:123"],
    }
    catalog = {
        "p": pdf,
        "m": {**pdf, "kind": "artifact", "identifiers": ["doi:10.1/b"]},
        "s": {**pdf, "kind": "supplement", "identifiers": ["doi:10.1/a"]},
    }
    obj = {"matching_dois": ["10.1/a"], "object_sha256": "digest", "size_bytes": 100}
    audit = {
        "objects": [
            {**obj, "record_sha256": "p", "kind": "pdf", "state": "verified_local_bytes"},
            {**obj, "record_sha256": "s", "kind": "supplement", "state": "catalog_only"},
        ]
    }
    assert list(holdings(["10.1/b", "10.1/a", "10.1/c"], catalog, audit)) == [
        ("10.1/b", 1, 0, 0, 0, 0, 1, 1),
        ("10.1/a", 2, 1, 0, 1, 1, 0, 0),
        ("10.1/c", 0, 0, 0, 0, 0, 0, 0),
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"size_bytes": 99},
        {"kind": "fulltext"},
        {"matching_dois": ["10.1/b"]},
        {"matching_dois": ["10.1/a", "10.1/a"]},
        {"state": "unmeasured"},
    ],
)
def test_inconsistent_object_report_is_rejected(change):
    record = {"kind": "pdf", "identifiers": ["doi:10.1/a"], "size_bytes": 20, "object_sha256": "h"}
    row = {
        **record,
        "record_sha256": "p",
        "state": "verified_local_bytes",
        "matching_dois": ["10.1/a"],
    }
    with pytest.raises(ValueError):
        list(holdings(["10.1/a"], {"p": record}, {"objects": [{**row, **change}]}))
