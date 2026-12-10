"""Count cases and paper bodies correctly when field citations overlap across hosts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from compare_field_publication_access_by_host_20261210 import (  # noqa: E402
    MENTIONS,
    ROSTER,
    compare,
    validate_holdings,
)

BODY_PROOF = {"record_sha256": "a" * 64, "object_sha256": "0" * 64, "size_bytes": 200}


def test_complementary_hosts_cover_a_case_only_in_union():
    worklist = {"case_index_sha256": "case-index", "dois": {
        "first": {"field_bindings": [{"ordinal": 1, "field": "a"}, {"ordinal": 1, "field": "b"},
                                      {"ordinal": 2, "field": "c"}]},
        "second": {"field_bindings": [{"ordinal": 1, "field": "a"}]},
        "context": {"field_bindings": [], "record_citations": [{"ordinal": 3}]},
        "third": {"field_bindings": [{"ordinal": 4, "field": "d"}]},
    }}
    holdings = {"resources": {
        "first": {"m1": [{"kind": "fulltext", **BODY_PROOF}], "m5": [{"kind": "abstract"}]},
        "second": {"m1": [], "m5": [{"kind": "pdf", **BODY_PROOF}]},
        "context": {"m1": [{"kind": "pdf", **BODY_PROOF}], "m5": []},
    }}
    result = compare(worklist, holdings, None)
    assert set(result["originals"]) == {"1", "2", "4"}
    assert result["distinct_field_linked_dois"] == 3
    assert len(result["originals"]["1"]["bindings_by_doi"]["first"]) == 2
    summary = result["host_summary"]
    assert summary["m1"] == {"distinct_keys_with_body": 1, "originals_with_any_cited_body": 2,
                             "originals_with_every_cited_body": 1}
    assert summary["m5"] == {"distinct_keys_with_body": 1, "originals_with_any_cited_body": 1,
                             "originals_with_every_cited_body": 0}
    assert summary["either"] == {"distinct_keys_with_body": 2, "originals_with_any_cited_body": 2,
                                 "originals_with_every_cited_body": 2}
    assert result["m1_body_dois_missing_on_m5"] == ["first"]
    assert result["field_dois_without_a_body_on_either"] == ["third"]


@pytest.mark.parametrize("key,value", [
    ("record_sha256", None), ("object_sha256", None), ("size_bytes", None),
    ("record_sha256", "a" * 63), ("object_sha256", "q" * 64),
    ("size_bytes", 0), ("size_bytes", True), ("size_bytes", "200"),
])
def test_incomplete_article_body_proof_cannot_count_toward_coverage(key, value):
    item = {"kind": "pdf", **BODY_PROOF}
    if value is None:
        del item[key]
    else:
        item[key] = value
    worklist = {"case_index_sha256": "case-index", "dois": {"direct": {"field_bindings": [{"ordinal": 1}]}}}
    with pytest.raises(ValueError, match="Article body lacks"):
        compare(worklist, {"resources": {"direct": {"m1": [], "m5": [item]}}}, 1)


@pytest.mark.parametrize("change", [
    {"only_doi": "doi:one"}, {"source_roster_sha256": "other"},
    {"source_mentions_sha256": "other"}, {"distinct_dois": 1},
    {"m1_measurement_sha256": None}, {"m5_measurement_sha256": "z" * 64},
    {"m5_measurement_sha256": "a" * 64},
])
def test_holdings_requires_complete_index_for_the_enrolled_mention_roster(change):
    holdings = {"only_doi": None, "source_roster_sha256": ROSTER, "source_mentions_sha256": MENTIONS,
                "m1_measurement_sha256": "a" * 64, "m5_measurement_sha256": "b" * 64,
                "resources": {}, "distinct_dois": 0}
    validate_holdings(holdings)
    with pytest.raises(ValueError):
        validate_holdings(holdings | change)
