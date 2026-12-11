"""Exercise the evidence boundary for a public ordinary-completion census return."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from extend_ordinary_census_208_20261211 import evidence  # noqa: E402


@pytest.mark.parametrize("source_hash", ["", "unavailable", "a" * 64])
def test_prior_native_completion_cannot_substitute_for_independent_source(source_hash):
    pins = {"assessment_sha256": "a" * 64, "native_final_sha256": "b" * 64,
            "source": source_hash, "runtime": "c" * 64}
    with pytest.raises(ValueError, match="Missing or conflated"):
        evidence(1, pins, "source", "runtime", "2026-12-11T02:00:00Z", "limited packet", "complete")


def test_retains_both_independent_references_and_process_disposition():
    pins = {"assessment_sha256": "a" * 64, "native_final_sha256": "b" * 64,
            "source": "c" * 64, "runtime": "d" * 64}
    row = evidence(1, pins, "source", "runtime", "2026-12-11T02:00:00Z", "limited packet",
                   {"note": "retained comparison correction"})
    assert row["independent_source_artifact_sha256"] == pins["source"]
    assert row["independent_native_linkage_sha256"] == pins["runtime"]
    assert row["process"] == {"note": "retained comparison correction"}
