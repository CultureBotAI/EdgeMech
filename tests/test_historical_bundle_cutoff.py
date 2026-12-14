"""Temporal attestation must bind the bundle bytes and individually assessed IDs."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("attest_historical_bundle_cutoff_20261209")


def test_cutoff_is_strict_and_timezone_aware(audit):
    audit.check_time("2026-11-19T21:26:44-08:00")
    for when in ("2026-11-20T05:26:45Z", "2026-11-19T21:26:46-08:00", "2026-11-11T02:30:24"):
        with pytest.raises(ValueError, match="pre-cutoff"):
            audit.check_time(when)


def test_git_digest_must_be_bound_to_exact_filename(audit, monkeypatch, tmp_path):
    monkeypatch.setattr(
        audit,
        "doc",
        lambda *_: {
            "number": 59,
            "merged": True,
            "merged_at": "2026-11-11T05:30:24Z",
            "merge_commit_sha": audit.MERGE,
        },
    )

    def git_stub(_repo, *args):
        if args[:3] == ("show", "-s", "--format=%cI"):
            return "2026-11-11T05:30:24Z"
        if args[0] == "show":
            return f"| `workspace/unrelated.json` | `{audit.VIEW}` |"
        return ""

    monkeypatch.setattr(audit, "git", git_stub)
    with pytest.raises(ValueError, match="Digest absent"):
        audit.dated_source(tmp_path, tmp_path / "receipt")


def test_canonical_reviewed_targets_define_quote_group(audit, monkeypatch, tmp_path):
    assessed = [f"id{i}" for i in range(10)]
    bundle = {
        "occurrence_ids": [*assessed, "deferred"],
        "reviews": [{"document": {"scope": {"reviewed_target_ids": assessed}}}],
    }
    receipt = {
        "historical_bundle_sha256": audit.BUNDLE_SHA,
        "source_manifest_sha256": audit.SOURCE_SHA,
        "member_sha256": audit.MEMBER_SHA,
        "census_manifest_sha256": audit.CENSUS_SHA,
        "exact_release_links": [
            {"occurrence_id": i, "row_number": n, "row_sha256": "x"}
            for n, i in enumerate(assessed, 1)
        ],
    }
    coverage = {
        "current_scientific_coverage": {
            "bundle_sha256": audit.BUNDLE_SHA,
            "verified_quotes": 10,
            "scientific_assessments": 10,
        },
        "current_assessed_occurrence_ids": assessed,
    }
    monkeypatch.setattr(
        audit, "doc", lambda path, _: bundle if path.name == "bundle.json" else receipt
    )
    assert set(audit.quote_rows(tmp_path, coverage, tmp_path)[1]) == set(assessed)
    receipt["exact_release_links"][1]["occurrence_id"] = "deferred"
    with pytest.raises(ValueError, match="individually assessed"):
        audit.quote_rows(tmp_path, coverage, tmp_path)
