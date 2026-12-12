"""Retain case-specific detail, redisplay, and operational bounds when enrolling Task154, 2026-12-12."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_task154_four_20261212 import QUALIFICATIONS, check_case_qualifications  # noqa: E402


@pytest.mark.parametrize("ordinal", [7611, 7614, 7625, 14818637])
def test_case_keeps_its_own_detail_count_and_runtime_qualification(ordinal):
    nonempty, operational, source, runtime = QUALIFICATIONS[ordinal]
    whole = ordinal != 7614
    case = {"unqualified_full_operational_compliance_asserted": operational,
            "assessment_scope": dict(axes=6, required_details=19, nonempty_detail_values=nonempty,
                                     literal_blank_detail_values=19-nonempty, all_category_values_permitted=True),
            "independent_dispositions": dict(source_artifact=source, native_runtime=runtime),
            "self_readback_scope": dict(whole_assessment_model_visible_json_equals_saved=whole,
                                        all_six_axes_nineteen_details_model_visible=whole, seven_saved_hash_links_verified=True,
                                        native_final_matches_saved=True, native_final_has_completion_hash=whole)}
    check_case_qualifications(case, ordinal)
    for other in (7611, 7614, 7625, 14818637):
        if ordinal != other:
            with pytest.raises(ValueError):
                check_case_qualifications(case, other)
    if ordinal == 7611:
        case["assessment_scope"].update(nonempty_detail_values=19, literal_blank_detail_values=0)
        with pytest.raises(ValueError):
            check_case_qualifications(case, ordinal)
