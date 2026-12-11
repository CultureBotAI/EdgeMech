"""Regression controls for within-original intersections and deduplicated global DOI keys."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from bacdive_seven_family_key_union_20261211 import (  # noqa: E402
    ANY,
    COMMON,
    DIRECT,
    candidates,
    summarize,
)


def test_shared_requires_every_alternative_including_one_with_no_doi():
    row = {"source_class": "multiple_entry", "candidates": [{"doi": ["a", "b", "a"]}, {"doi": ["a"]}]}
    assert candidates(row) == (set(), {"a"}, {"a", "b"})
    row["candidates"].append({"doi": []})
    assert candidates(row) == (set(), set(), {"a", "b"})


def test_unresolved_source_cannot_promote_an_identifier():
    row = {"source_class": "unresolved_producer", "candidates": [{"doi": ["a"]}]}
    assert candidates(row) == (set(), set(), {"a"})


def test_one_key_can_have_different_support_across_families():
    counts = {"a": {DIRECT: 3, COMMON: 1, ANY: 6}, "b": {ANY: 2}, "c": {COMMON: 1, ANY: 1}}
    assert summarize(counts) == {DIRECT: 1, COMMON: 2, ANY: 3, "direct_or_common": 2, "possible_only": 1}
