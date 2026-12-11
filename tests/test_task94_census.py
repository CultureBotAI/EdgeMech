"""Check the public evidence and original identity gates on synthetic rows."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from extend_ordinary_census_task94_20261211 import admit  # noqa: E402


@pytest.fixture
def inputs():
    physical = dict(
        ordinal=1,
        occurrence_id="synthetic",
        row_sha256="a" * 64,
        eligible=True,
        historical_overlap=False,
        frozen_overlap=False,
        already_observed=False,
    )
    case = dict(
        original=1,
        occurrence_id="synthetic",
        row_sha256="a" * 64,
        disposition="ORDINARY_COMPLETE_BOUNDED_SOURCE_ARTIFACT_AND_RUNTIME_READBACK",
        axes=6,
        details=19,
        outer_exit_code=0,
        exact_outer_finish_utc="UNKNOWN",
        source_extent="Synthetic source scope",
        native_started_utc="2026-12-01T01:01:00Z",
        native_completed_utc="2026-12-01T01:02:00Z",
        outer_observed_utc="2026-12-01T01:03:00Z",
        source_owner_receipt_sha256="d" * 64,
        independent_runtime_receipt_sha256="e" * 64,
        artifact_pins={
            "ASSESSMENT.json": {"sha256": "b" * 64},
            "NATIVE-FINAL.md": {"sha256": "c" * 64},
        },
    )
    return case, physical


def test_preserves_public_process_and_matching_identity(inputs):
    case, physical = inputs
    result = admit(case, physical)
    assert result["role"] == "authored"
    assert result["occurrence_id"] == physical["occurrence_id"]
    assert result["public_evidence"]["process"] == case
    assert result["public_evidence"]["independent_source_artifact_sha256"] == "d" * 64
    assert result["public_evidence"]["independent_native_linkage_sha256"] == "e" * 64


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("row_sha256", "f" * 64),
        ("axes", 5),
        ("details", 18),
        ("outer_exit_code", 1),
        ("independent_runtime_receipt_sha256", "d" * 64),
        ("outer_observed_utc", "2026-12-01T01:00:00Z"),
    ],
)
def test_rejects_unmatched_or_incomplete_evidence(inputs, key, value):
    case, physical = inputs
    case[key] = value
    with pytest.raises(ValueError):
        admit(case, physical)
