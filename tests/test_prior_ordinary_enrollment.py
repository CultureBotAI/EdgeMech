"""Check retrospective public pin recovery with invented records and no assessment bodies."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from enroll_one_public_ordinary_20261211 import recovered_prior  # noqa: E402


@pytest.fixture
def bundle():
    scope = {"m5_abstract_text_read": False}
    pins = dict(
        zip(
            (
                "assessment_sha256",
                "native_final_sha256",
                "accepted_source_review_sha256",
                "independent_native_output_linkage_review_sha256",
            ),
            (k * 64 for k in "abcd"),
            strict=True,
        )
    )
    row = dict(
        ordinal=17,
        occurrence_id="example",
        row_sha256="0" * 64,
        eligible=True,
        frozen_overlap=False,
        historical_overlap=False,
    )
    control = dict(task=3, ordinal=17, corroboration_section="prior", public_final_sha256="1" * 64)
    status = "COMPLETE_WITH_SOURCE_AND_LITERATURE_LIMITS"
    t = "2026-01-01T12:00:00Z"
    owner = dict(
        record_type="explicitly_public_finite_ordinary_completion_disposition",
        visibility="PUBLIC",
        eligibility=dict(status="ELIGIBLE_WITHIN_PINNED_RELEASE_SCOPE"),
        original=17,
        ordinary_completion=dict(
            status=status,
            finite_original_count=1,
            assessed_axes=6,
            required_detail_fields=19,
            rating_prose_published=False,
            scientific_approval_granted=False,
        ),
        native_completion=dict(
            saved_final_and_native_response_equal=True,
            saved_final_bytes=9,
            final_response_utc=t,
            task_complete_utc=t,
        ),
        outer_execution=dict(exit_code=0, observation_utc=t, process_finished_at_utc=None),
        observed_clock_utc=t,
        exact_pins=pins,
        source_access_and_limits=scope,
        counts_and_gates=dict(
            finite_ordinary_completed_count_in_this_receipt=1,
            qualified_paired_or_calibration_credit=0,
            production_credit=0,
            new_scientific_credit_from_registration=0,
            new_assessment_launched_by_registration=0,
        ),
    )
    link = dict(path="public.json", bytes=123, sha256=control["public_final_sha256"])
    addendum = dict(
        visibility="PUBLIC_STATUS_ONLY",
        recorded_utc=t,
        root_readback=dict(all_listed_public_hashes_verified=True),
        source_receipts=[dict(link)],
        prior=dict(
            status="EXISTING_TASK3_SOURCE_POINTER_REUSED_NO_NEW_ALLOCATION",
            existing_public_completion=link,
            new_registration_or_duplicate_allocation=False,
            existing_completion=dict(status=status, native_completion_utc=t),
            original_assessor_source_extent=dict(scope),
        ),
    )
    return control, owner, addendum, row, 123, "public.json"


def test_legacy_rule_assigns_authored_with_separate_physical_identity(bundle):
    result = recovered_prior(*bundle)
    assert result["role"] == "authored" and result["physical_identity"]["ordinal"] == 17
    assert result["outer_execution"]["process_finished_at_utc"] is None
    assert result["source_extent_by_reader"]["m5_abstract_text_read"] is False


@pytest.mark.parametrize(
    ("index", "keys", "value"),
    [
        (1, ("original",), 17.0),
        (1, ("ordinary_completion", "assessed_axes"), 5),
        (1, ("native_completion", "saved_final_and_native_response_equal"), False),
        (1, ("exact_pins", "accepted_source_review_sha256"), "a" * 64),
        (1, ("counts_and_gates", "new_scientific_credit_from_registration"), 1),
        (2, ("source_receipts", 0, "bytes"), 123.0),
        (2, ("prior", "existing_public_completion", "sha256"), "9" * 64),
        (2, ("prior", "existing_completion", "native_completion_utc"), "2026-01-02T12:00:00Z"),
        (2, ("prior", "original_assessor_source_extent", "m5_abstract_text_read"), 0),
    ],
)
def test_refuse_disagreement_or_insufficient_evidence(bundle, index, keys, value):
    changed = deepcopy(bundle)
    selected = changed[index]
    for key in keys[:-1]:
        selected = selected[key]
    selected[keys[-1]] = value
    with pytest.raises(ValueError):
        recovered_prior(*changed)
