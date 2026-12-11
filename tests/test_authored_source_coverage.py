"""Check per-source authoring tiers independently of the frozen historical count."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from authored_source_coverage_20261210 import count_sources  # noqa: E402


def test_source_totals_keep_authored_depth_and_zero_coverage_separate():
    rows = [
        {"primary_knowledge_source": "s", "tier": "versioned_common"},
        {"primary_knowledge_source": "s", "tier": "native_only_narrative"},
    ]
    groups = count_sources(rows, {"s": 3, "other": 10, "excluded-only": 0})
    assert [item["authored_in_selection"] for item in groups.values()] == [2, 0, 0]
    assert groups["s"]["by_tier"]["versioned_common"] == 1
    assert groups["s"]["by_tier"]["native_only_narrative"] == 1
    assert groups["other"]["eligible"] == 10
    assert groups["excluded-only"]["eligible"] == 0


def test_authority_must_include_the_exact_source_and_admit_the_authored_original():
    rows = [{"primary_knowledge_source": "original", "tier": "versioned_verbatim"}]
    with pytest.raises(KeyError):
        count_sources(rows, {"alias": 3})
    for count in (0, True, 2.0):
        with pytest.raises(ValueError):
            count_sources(rows, {"original": count})


def test_alternate_tiers_count_each_public_or_versioned_record_once():
    from authored_primary_source_186_20261210 import TIERS

    rows = [{"primary_knowledge_source": "s", "tier": tier} for tier in TIERS]
    sources = count_sources(rows, {"s": 3, "new": 8}, TIERS)
    assert sources["s"] == {
        "eligible": 3,
        "authored_in_selection": 3,
        "by_tier": dict.fromkeys(TIERS, 1),
    }
    assert sources["new"] == {
        "eligible": 8,
        "authored_in_selection": 0,
        "by_tier": dict.fromkeys(TIERS, 0),
    }


def test_all_review_sources_distinguish_overlap_and_public_only():
    from review_coverage_by_source_20261211 import source_counts

    rows = [
        {"primary_knowledge_source": "s", "role": role}
        for role in ("authored", "historical_only", "authored_and_historical", "reported_only")
    ]
    summary = source_counts(rows, {"s": 7, "other": 5})
    assert summary["s"] == {
        "eligible": 7,
        "authored": 2,
        "historical": 2,
        "authored_and_historical": 1,
        "public_report_only": 1,
        "documented_or_reported": 4,
        "outside_documented_or_reported": 3,
    }
    assert summary["other"]["outside_documented_or_reported"] == 5
