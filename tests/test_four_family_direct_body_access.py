"""Verify per-original counts across multiple direct DOI keys and duplicate library records."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from four_family_direct_body_access_20261211 import COMPILATION, report  # noqa: E402


def test_body_on_some_or_all_cited_keys():
    first = {"kind": "pdf", "size_bytes": 123, "record_sha256": "a" * 64, "object_sha256": "b" * 64}
    second = {**first, "record_sha256": "c" * 64}
    holdings = {
        COMPILATION: {"m1": [first, second], "m5": [first]},
        "article": {"m1": [{"kind": "abstract"}], "m5": [first]},
    }
    rows = [
        ("shape", (1, "one", "a", {COMPILATION, "article"}, [])),
        ("deposit", (2, "two", "b", {COMPILATION}, [])),
        ("deposit", (3, "three", "c", set(), [])),
        ("deposit", (4, "four", "d", {"unavailable"}, [])),
    ]
    result = report(rows, holdings, {COMPILATION, "article", "unavailable"})
    assert result["all_literal_field_dois_have_body"] == {"m1": 1, "m5": 2}
    assert result["combined"]["original_doi_pairs"] == 4
    assert result["combined"]["host_partitions"]["m1"]["compilation_only"] == 2
    assert result["combined"]["host_partitions"]["m5"]["both"] == 1
    assert len(result["body_records_by_literal_doi"][COMPILATION]["m1"]) == 2
    assert [row["ordinal"] for row in result["direct_field_bindings"]] == [1, 2, 4]


def test_only_measured_keys_contribute_to_availability():
    with pytest.raises(ValueError, match="outside the measured roster"):
        report([("deposit", (1, "one", "a", {"unknown"}, []))], {}, set())
