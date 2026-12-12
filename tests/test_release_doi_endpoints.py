"""Endpoint counts use their own role, including when a case also cites a paper."""

import csv
import gzip
from pathlib import Path

import pytest

from scripts.adhoc.compare_release_doi_endpoints_20261212 import coverage_sets, projection


def identifier(field, key):
    return {"field": field, "kind": "doi", "literal": key, "key": key, "span": [4, 4 + len(key)]}


def test_endpoints_preserve_positions_without_promoting_publication_cells():
    case = {
        "ordinal": 17,
        "occurrence_id": "example",
        "row_sha256": "example-row",
        "census_role": "reported_only",
        "primary_knowledge_source": "example-source",
        "release_literal_identifiers": [
            identifier("publications", "10.1/p"),
            identifier("subject", "10.1/a"),
            identifier("object", "10.1/a"),
            identifier("object", "10.1/b"),
        ],
    }
    rows = projection([case], {"10.1/a"}, {"10.1/a"})
    assert [(r["field"], r["doi_key"]) for r in rows] == [
        ("object", "10.1/a"), ("object", "10.1/b"), ("subject", "10.1/a")
    ]
    assert [r["on_roster"] for r in rows] == [True, False, True]
    assert all(r["census_role"] == "reported_only" for r in rows)


def test_duplicate_keys_cannot_hide_a_missing_unlinked_key(tmp_path: Path):
    table = tmp_path / "coverage.tsv.gz"
    with gzip.open(table, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(["doi", "authored_any_saved_link", "historical_only_any_saved_link", "reported_only_any_saved_link"])
        writer.writerows([["10.1/a", 0, 0, 0], ["10.1/a", 0, 0, 0]])
    with pytest.raises(ValueError, match="repeated DOI"):
        coverage_sets(table, {"lookup_keys": 2, "keys_with_any_case_link": 0})
