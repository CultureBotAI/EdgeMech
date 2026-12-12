"""Check exact receipt serialization and attribution for a bounded local census entry."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_bounded_public_metadata_20261212 import (  # noqa: E402
    check_full_redisplay,
    check_retrospective_registrations,
    check_runtime_inputs,
    checked_receipts,
)


def full_redisplay_fixture():
    stamp = "2026-12-12T01:00:00Z"
    flags = dict(
        full_model_visible_assessment_redisplay_asserted=True,
        all_model_visible_assessment_components_verified=True,
        unqualified_operational_compliance_asserted=True,
    )
    case = dict(
        **flags,
        status="ORDINARY_COMPLETION_WITH_RECORDED_SOURCE_AND_RUNTIME_LIMITS",
        source_disposition="PASS_COMPLETION_PERSISTED_CONTRACT_AND_FULL_SELF_READBACK_WITH_BOUNDED_SOURCE_SCOPE",
        runtime_disposition="PASS",
        six_axes=6,
        required_details=19,
        formal_credit=0,
        scientific_approval="NOT_INFERRED_FROM_TRANSPORT_OR_PROTOCOL_VALIDITY",
        self_readback=dict(
            all_nineteen_detail_values_model_visible=True,
            whole_assessment_model_visible_json_equals_saved=True,
            complete_report_model_visible_equal_saved=True,
            whole_readback_model_visible_json_equals_saved=True,
            whole_completion_model_visible_json_equals_saved=True,
            independent_post_terminal_saved_byte_reopens=True,
        ),
        outer_exit=dict(
            exit_code=0,
            observed_utc="UNKNOWN",
            exact_process_finish_utc="UNKNOWN",
            receipt_saved_utc=stamp,
        ),
        native_start_utc=stamp,
        native_terminal_utc=stamp,
    )
    source = dict(
        unqualified_operational_compliance=True,
        saved_artifact_readback=dict(
            assessment_top_level_components_covered=18,
            assessment_top_level_components_total=18,
            assessor_model_visible_all_nineteen_details_established=True,
            assessor_model_visible_single_whole_assessment_JSON_established=True,
            assessor_model_visible_all_assessment_components_established=True,
            assessor_model_visible_full_report_redisplay_established=True,
            assessor_model_visible_full_readback_redisplay_established=True,
            assessor_model_visible_full_completion_redisplay_established=True,
        ),
        actual_terminal=dict(
            native_task_complete_utc=stamp,
            outer_exit_code=0,
            outer_receipt_saved_utc=stamp,
            exact_outer_process_finish_utc=None,
        ),
    )
    runtime = dict(
        **flags,
        terminal=dict(
            events_turn_completed=1,
            events_turn_failed=0,
            native_task_complete_observed=True,
            root_outer_exit_code=0,
            exact_outer_exit_utc="UNKNOWN",
        ),
        chronology=dict(
            native_task_started_utc=stamp,
            native_task_complete_utc=stamp,
            root_observed_outer_exit_utc="UNKNOWN",
            exact_outer_exit_utc="UNKNOWN",
            root_outer_receipt_utc=stamp,
            source_results_utc=[stamp],
        ),
    )
    return case, source, runtime


def test_selected_report_readback_cannot_qualify_as_full_redisplay():
    case, source, runtime = full_redisplay_fixture()
    check_full_redisplay(case, source, runtime)
    case["self_readback"]["all_nineteen_detail_values_model_visible"] = False
    with pytest.raises(ValueError, match="all_nineteen_detail_values_model_visible"):
        check_full_redisplay(case, source, runtime)


def test_runtime_chronology_cannot_invent_a_finish_time():
    case, source, runtime = full_redisplay_fixture()
    runtime["chronology"]["exact_outer_exit_utc"] = case["outer_exit"]["receipt_saved_utc"]
    with pytest.raises(ValueError, match="exact_outer_exit_utc"):
        check_full_redisplay(case, source, runtime)


@pytest.mark.parametrize(
    "field",
    [
        "assessor_model_visible_single_whole_assessment_JSON_established",
        "assessor_model_visible_all_assessment_components_established",
    ],
)
def test_component_counts_alone_cannot_establish_whole_redisplay(field):
    case, source, runtime = full_redisplay_fixture()
    source["saved_artifact_readback"][field] = False
    with pytest.raises(ValueError, match=field):
        check_full_redisplay(case, source, runtime)


def retrospective_registration_fixture():
    stamp = "2026-12-12T01:00:00Z"
    publication = observe(
        "first",
        dict(
            status="REGISTERED_LATER_SUPPLIED_M1_PUBLICATION_POINTER",
            owner="incumbent source-accounting #321",
            counts={"new_DOI_assignments": 0, "new_scientific_or_census_credit": 0},
            registered_utc=stamp,
        ),
        escaped=False,
    )
    correction = observe(
        "second",
        dict(
            status="REGISTERED_RELAY_LINKAGE_CORRECTION_AT_RETAINED759_CUTOFF",
            owner="Original coordinator acting in incumbent #224 scheduling lane",
            census_delta=0,
            scientific_delta=0,
            live_scheduling_mutated=False,
            counts={"dated_census": 759, "dated_authored": 268},
            registered_utc=stamp,
        ),
        escaped=False,
    )
    first = {
        "receipt": dict(
            status="SAME_OWNER_WHOLE_READBACK_PASS",
            owner="incumbent source-accounting #321",
            whole_bytes_and_parsed_object_reopened=True,
            uptake=publication["pin"],
            registered_utc=stamp,
            readback_utc=stamp,
        )
    }
    second = {
        "receipt": dict(
            status="SAVED_PUBLIC_UPTAKE_REOPENED_AND_PARSED",
            owner="Incumbent #224",
            target=correction["pin"],
            read_utc=stamp,
        )
    }
    return dict(
        operator_packet_count=2,
        operator_scopes_by_owner={"224": 1, "321": 1},
        dated_operator_snapshot={"census": 759, "authored": 268, "new_case_included": False},
        operator_registrations=[publication, first, correction, second],
        recorded_utc=stamp,
    )


def test_excluded_ordinary_case_and_retrospective_registrations():
    owner = retrospective_registration_fixture()
    check_retrospective_registrations(owner)
    owner["dated_operator_snapshot"]["new_case_included"] = True
    with pytest.raises(ValueError, match="new_case_included"):
        check_retrospective_registrations(owner)


@pytest.mark.parametrize(
    "position,key,value",
    [
        (0, "status", "REJECTED"),
        (1, "whole_bytes_and_parsed_object_reopened", False),
        (2, "census_delta", 1),
        (2, "owner", "incumbent source-accounting #321"),
        (3, "owner", "incumbent source-accounting #321"),
        (3, "target", {}),
        (3, "read_utc", "2026-12-11T23:59:59Z"),
    ],
)
def test_dated_registration_contradictions(position, key, value):
    owner = retrospective_registration_fixture()
    owner["operator_registrations"][position]["receipt"][key] = value
    with pytest.raises(ValueError):
        check_retrospective_registrations(owner)


def test_consistent_substitution_of_publication_owner_is_rejected():
    owner = retrospective_registration_fixture()
    for entry in owner["operator_registrations"][:2]:
        entry["receipt"]["owner"] = "Incumbent #224"
    with pytest.raises(ValueError, match="owner"):
        check_retrospective_registrations(owner)


def observe(name, record, *, escaped):
    data = (json.dumps(record, ensure_ascii=escaped, indent=2) + "\n").encode()
    return {
        "receipt": record,
        "pin": {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()},
    }


def receipt_set(*, source_owner="source", runtime_readback=False, credited_reviews=0):
    task, ordinal = 7, 11
    case = {
        "source_disposition": "bounded",
        "runtime_disposition": "selected",
        "self_readback": {"all_details_visible": False},
    }
    evidence = []
    for name in ("preparation", "admission", "startup", "source_artifact", "runtime"):
        record = {"task": task, "original": ordinal, "label": "résumé"}
        if name == "source_artifact":
            record["original_ordinal"] = record.pop("original")
            record.update(
                owner=source_owner,
                status="bounded",
                scientific_artifacts_modified=False,
                reassessment_performed=False,
            )
        elif name == "runtime":
            record.update(
                owner="runtime",
                disposition="selected",
                self_readback={"all_details_visible": runtime_readback},
            )
        evidence.append(observe(name, record, escaped=True))
        case[name + "_public"] = evidence[-1]["pin"]
    registration = dict(
        task=task,
        owner="café",
        status="REGISTERED_BOUNDED_SAVED_METADATA",
        actions={"new_scientific_reviews": credited_reviews, "new_direct_bindings": 0},
    )
    readback = dict(
        task=task,
        owner="café",
        status="PASS_BOUNDED_SAME_OWNER_READBACK",
        independent_review=False,
        counts={"new_scientific_reviews": 0},
    )
    admin = [
        observe("registration", registration, escaped=False),
        observe("readback", readback, escaped=False),
    ]
    return {
        "case": case,
        "case_public_evidence": evidence,
        "operator_registrations": admin,
        "operator_receipt_pins": [row["pin"] for row in admin],
    }


def test_mixed_receipt_encodings_verify_and_preserve_independent_observers():
    source, runtime = checked_receipts(receipt_set(), 7, 11)
    assert (source["owner"], runtime["owner"]) == ("source", "runtime")


@pytest.mark.parametrize(
    "change",
    [
        {"source_owner": "runtime"},
        {"runtime_readback": True},
        {"credited_reviews": 1},
    ],
)
def test_conflicting_or_inflated_receipts_are_rejected_even_if_signed(change):
    with pytest.raises(ValueError):
        checked_receipts(receipt_set(**change), 7, 11)


def test_embedded_bytes_must_equal_the_named_receipt():
    owner = receipt_set()
    owner["case_public_evidence"][0]["receipt"]["label"] = "another"
    with pytest.raises(ValueError):
        checked_receipts(owner, 7, 11)


@pytest.mark.parametrize("change", ("none", "equal_length_input", "different_time", "line_count"))
def test_runtime_and_assessor_observations_match_the_actual_files(change):
    raw = b"one\ntwo\n"
    first, last = "2026-01-01T01:00:00Z", "2026-01-01T01:00:01Z"
    runtime = {
        "input_sha256": {"example": hashlib.sha256(raw).hexdigest()},
        "chronology": {"source_results_utc": [first, last]},
    }
    assessor = {
        "source_command_result_count": 2,
        "first_whole_source_result_utc": first,
        "last_whole_source_result_utc": last,
        "total_original_lines": 2,
    }
    case = {"reading_extent": {"assessor": assessor}}
    files = {"neutral/example": raw}
    if change == "none":
        check_runtime_inputs(case, runtime, files)
        return
    if change == "equal_length_input":
        files["neutral/example"] = b"one\nten\n"
    elif change == "different_time":
        assessor["last_whole_source_result_utc"] = first
    else:
        assessor["total_original_lines"] = 1
    with pytest.raises(ValueError):
        check_runtime_inputs(case, runtime, files)
