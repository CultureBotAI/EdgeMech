"""Check public receipt roles and single-original accounting on synthetic submissions."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from enroll_one_public_ordinary_20261211 import check_final  # noqa: E402


@pytest.fixture
def public_return():
    receipts = [dict(path=f"receipt-{i}", bytes=1, sha256=f"{i:064x}") for i in range(10)]
    reviews = ("admission", "prep_startup", "prep_terminal", "source", "startup", "terminal")
    returns = ("registration_receipt", "same_owner_readback_receipt", "root_acceptance_receipt")
    public = dict(visibility="PUBLIC_STATUS_ONLY", task=9)
    case = dict(
        **public,
        private_ratings_prose_native_ids_and_raw_sources_included=False,
        disposition="ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_BOUNDED_INDEPENDENT_READBACK",
        independent_source_disposition="PASS_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE",
        independent_runtime_disposition="PASS_ACTUAL_NATIVE_TERMINAL_AND_SAVED_ARTIFACT_INTEGRITY",
        identity={"ordinal": 123},
        screen={"only_scientific_ordinal_allocated": 123},
        completed_ordinary_originals_this_intake=1,
        six_saved_categories_verified=6,
        required_nonempty_details_verified=19,
        input_count=3,
        control_count=1,
        milestones={
            "native_started_utc": "2026-01-01T11:55:00Z",
            "native_task_complete_utc": "2026-01-01T12:00:00Z",
        },
        accepted_utc="2026-01-01T12:05:00Z",
        source_extent_by_reader={"M5_assessor": "Source metadata"},
        outer_result={
            "exit_code": 0,
            "invocation_count_as_attributed": 1,
            "root_receipt_recorded_utc": "2026-01-01T12:01:00Z",
        },
        credits_added=dict.fromkeys(
            ("scientific", "formal", "calibration", "production", "quoted_words"), 0
        ),
        public_reviews=dict(zip(reviews, receipts[:6], strict=True)),
    )
    registration = dict(zip(returns, receipts[7:], strict=True))
    registration["boundaries"] = dict.fromkeys(
        (
            "new_case_allocations",
            "new_assessments",
            "new_scientific_calibration_production_credit",
            "scheduling_mutations",
        ),
        0,
    )
    return dict(
        **public,
        state="ONE_ORDINARY_CASE_COMPLETED_WITH_INDEPENDENT_READBACK_AND_SEPARATE_DEMO_REGISTRATION",
        case=case,
        source_receipts=receipts,
        root_acceptance_receipt=receipts[6],
        demo_registration=registration,
        preservation=dict(
            one_original_counted_once=True, no_cumulative_census_increment_claimed=True
        ),
    )


def test_one_ordinary_and_separate_zero_credit(public_return):
    assert check_final(public_return, 9, 123, "demo_registration") is public_return["case"]
    public_return["demo_registration"]["boundaries"]["new_assessments"] = 1
    with pytest.raises(ValueError, match="Nonzero"):
        check_final(public_return, 9, 123, "demo_registration")


@pytest.mark.parametrize("field", ["sha256", "bytes", "path"])
def test_invalid_pinned_public_member(public_return, field):
    public_return["source_receipts"][2][field] = ""
    with pytest.raises(ValueError, match="receipt index"):
        check_final(public_return, 9, 123, "demo_registration")


def test_repeated_registration_receipt(public_return):
    public_return["demo_registration"]["registration_receipt"] = public_return[
        "root_acceptance_receipt"
    ]
    with pytest.raises(ValueError, match="receipt index"):
        check_final(public_return, 9, 123, "demo_registration")


def test_rejected_or_wrong_original(public_return):
    with pytest.raises(ValueError, match="Incomplete"):
        check_final(public_return, 9, 456, "demo_registration")
    public_return["case"]["completed_ordinary_originals_this_intake"] = True
    with pytest.raises(ValueError, match="Incomplete"):
        check_final(public_return, 9, 123, "demo_registration")


def test_reported_native_order(public_return):
    public_return["case"]["milestones"]["native_task_complete_utc"] = "2026-01-01T13:00:00Z"
    with pytest.raises(ValueError, match="Incomplete"):
        check_final(public_return, 9, 123, "demo_registration")


@pytest.mark.parametrize("flag", [True, None, 0])
def test_private_content_disclosure(public_return, flag):
    public_return["case"]["private_ratings_prose_native_ids_and_raw_sources_included"] = flag
    with pytest.raises(ValueError, match="Incomplete"):
        check_final(public_return, 9, 123, "demo_registration")


@pytest.mark.parametrize("size", [True, 1.0])
def test_index_member_needs_integer_size_independently(public_return, size):
    public_return["source_receipts"][0] = dict(public_return["source_receipts"][0], bytes=size)
    with pytest.raises(ValueError, match="receipt index"):
        check_final(public_return, 9, 123, "demo_registration")


@pytest.fixture
def structured(public_return):
    case = public_return["case"]
    case["independent_source_disposition"] = "BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE_PASS"
    case["identity"].update(
        occurrence_id="example", row_sha256="a" * 64, release="20260929", physical_line=124
    )
    case["screen"] = {
        "only_original_allocated": 123,
        "completed_original_not_reassessed": 120,
        "comparator_only_not_allocated": [121, 122],
    }
    outer = case["outer_result"]
    outer["observed_utc"] = outer.pop("root_receipt_recorded_utc")
    case["source_extent_by_reader"]["M5_assessor"] = {
        "access": "Archived source fields",
        "intact_source_groups": 2,
        "positive_files_whole_bytes_matched": 3,
        "source_group_tokens": [12, 13],
        "original_numeric_source_exits": [0, 0],
        "original_source_truncation_markers": 0,
        "paper_text_or_visual_reading": False,
        "new_acquisition": False,
    }
    reg = public_return["demo_registration"]
    del reg["boundaries"]
    reg["preservation"] = dict(
        prior_registers_unchanged=True,
        scheduling_mutation=False,
        external_delivery_by_this_owner=False,
        new_scientific_assessments=0,
        new_production_or_calibration_credit=0,
        new_GETs=0,
        new_source_producer_or_census_runs=0,
    )
    return public_return


def test_structured_return_preserves_qualified_source_and_extra_identity(structured):
    case = check_final(structured, 9, 123, "demo_registration", "structured")
    assert case is structured["case"] and case["identity"]["physical_line"] == 124
    assert case["source_extent_by_reader"]["M5_assessor"]["paper_text_or_visual_reading"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("positive_files_whole_bytes_matched", True),
        ("intact_source_groups", 1),
        ("original_numeric_source_exits", [0, 1]),
        ("source_group_tokens", [12]),
        ("paper_text_or_visual_reading", True),
        ("original_source_truncation_markers", False),
    ],
)
def test_structured_finite_access_boundaries(structured, field, value):
    structured["case"]["source_extent_by_reader"]["M5_assessor"][field] = value
    with pytest.raises(ValueError):
        check_final(structured, 9, 123, "demo_registration", "structured")


def test_structured_conflicting_identity_and_report_clock(structured):
    case = structured["case"]
    case["identity"]["physical_line"] = 125
    with pytest.raises(ValueError):
        check_final(structured, 9, 123, "demo_registration", "structured")
    case["identity"]["physical_line"] = 124
    case["outer_result"]["root_receipt_recorded_utc"] = case["accepted_utc"]
    with pytest.raises(ValueError):
        check_final(structured, 9, 123, "demo_registration", "structured")


def test_structured_separate_source_registration(structured):
    structured["demo_registration"]["preservation"]["new_scientific_assessments"] = 1
    with pytest.raises(ValueError, match="Nonzero"):
        check_final(structured, 9, 123, "demo_registration", "structured")


def test_structured_comparator_cannot_be_selected(structured):
    structured["case"]["screen"]["comparator_only_not_allocated"].append(123)
    with pytest.raises(ValueError):
        check_final(structured, 9, 123, "demo_registration", "structured")


@pytest.mark.parametrize(
    "profile,fixture,allocation",
    [
        ("text", "public_return", "only_scientific_ordinal_allocated"),
        ("structured", "structured", "only_original_allocated"),
    ],
)
@pytest.mark.parametrize("field", ["task", "case_task", "ordinal", "allocation"])
def test_reported_json_identifiers_must_be_integers(request, profile, fixture, allocation, field):
    owner = request.getfixturevalue(fixture)
    case = owner["case"]
    obj, key = {
        "task": (owner, "task"),
        "case_task": (case, "task"),
        "ordinal": (case["identity"], "ordinal"),
        "allocation": (case["screen"], allocation),
    }[field]
    obj[key] = float(obj[key])
    with pytest.raises(ValueError):
        check_final(owner, 9, 123, "demo_registration", profile)
