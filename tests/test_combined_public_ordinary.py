"""Synthetic single-case returns with separate administrative receipts, 2026-12-11."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_one_public_ordinary_20261211 import combined_case_terminal  # noqa: E402


def receipt(name):
    return {"bytes": 17, "sha256": hashlib.sha256(name.encode()).hexdigest(), "path": name}


@pytest.fixture
def packet():
    task, n = 7, 3
    row = {"ordinal": n, "row_sha256": "1" * 64, "occurrence_id": "demo"}
    clock_fields = (
        "native_task_started_utc actual_prompt_utc exclusive_acceptance_write_result_utc "
        "acceptance_parse_hash_reopen_result_utc first_scientific_source_call_utc first_scientific_source_result_utc "
        "saved_completion_measured_utc completion_write_result_utc completion_parse_hash_reopen_result_utc "
        "native_task_complete_utc root_outer_completion_receipt_recorded_utc"
    ).split()
    clocks = {name: f"2020-01-01T00:00:{i:02d}Z" for i, name in enumerate(clock_fields)}
    clocks["exact_outer_process_exit_utc"] = "UNKNOWN"
    control = {
        "source_packet_sha256": "3" * 64,
        "neutral_groups": [receipt("source")],
        "reading_attribution": {"M1": "Attributed", "scientific_assessor": "Metadata only"},
    }
    body = dict(
        original=n,
        occurrence="demo",
        release_row_sha256=row["row_sha256"],
        physical_release_line=n + 1,
        status="ACCEPTED_ORDINARY_COMPLETION_WITH_SOURCE_LIMITS",
        preflight="ELIGIBLE_NO_COLLISION_IDENTIFIED_IN_DOCUMENTED_FINITE_SCOPE",
        reservation="EXCLUSIVE_PREPARATION_RESERVATION_SAVED",
        scientific_native_start="ACTUAL_NATIVE_START_VERIFIED",
        scientific_terminal="COMPLETE",
        independent_scientific_result="SOURCE_ARTIFACT_AND_RUNTIME_CHECKS_PASS_WITH_RECORDED_SOURCE_LIMITS",
        outer_exit_code=0,
        exact_outer_exit_utc="UNKNOWN",
        ordinary_completion_delta=1,
        formal_credit_delta=0,
        production_credit_delta=0,
        new_direct_field_paper_binding=0,
        scientific_categories_or_private_prose_exported=False,
        case_handoff_sha256=control["source_packet_sha256"],
        assessment_scope=dict(
            axes=6,
            required_details=19,
            nonempty_required_details=19,
            all_category_values_permitted=True,
            all_required_detail_keys_present=True,
            reasons_evidence_and_uncertainty_present=True,
            explicit_literal_empty_details=0,
            literal_source_blanks_preserved=True,
            strict_project_primary_fields_separate=True,
        ),
        actual_source_delivery=dict(
            text_originals_delivered_whole=1,
            source_groups=1,
            group_bytes=[17],
            group_sha256=[receipt("source")["sha256"]],
            exact_group_bytes_compared=True,
            original_truncation_observed=False,
            recovery_required=False,
            publication_body_read=False,
            abstract_text_read=False,
            rendered_page_read=False,
            paper_bytes_independently_verified=False,
            source_result_utc=clocks["first_scientific_source_result_utc"],
        ),
        native_clocks=clocks,
        native_completion_utc=clocks["native_task_complete_utc"],
        saved_completion_utc=clocks["saved_completion_measured_utc"],
        root_accepted_utc="2020-01-01T00:01:00Z",
        artifact_pins={
            name: receipt(name)
            for name in (
                "ACCEPTANCE.json",
                "ASSESSMENT.json",
                "COMPLETION.json",
                "ISSUANCE.md",
                "NATIVE-FINAL.md",
                "READBACK.json",
                "REPORT.md",
                "cli.stderr",
                "events.jsonl",
            )
        },
        root_acceptance_pin=receipt("root"),
        source_artifact_readback=receipt("PUBLIC-TASK7-SOURCE-ARTIFACT-COMPLETION-3-01.json"),
        independent_runtime_readback=receipt("PUBLIC-TASK7-ACTUAL-TERMINAL-3-INDEPENDENT-02.json"),
        source_extent_by_reader=control["reading_attribution"],
        source_limits=["Metadata only"],
        immediate_field_source="Catalogue",
        retained_runtime_limits={"limits": ["Bounded scope"]},
        operational_boundaries=dict(
            terminal=dict(
                same_native_session_and_turn=True,
                native_task_complete_observed=True,
                outer_exit_code=0,
                turn_completed_count=1,
                turn_failed_count=0,
                native_final_equals_task_complete_last_agent_message=True,
                native_final_binds_saved_completion_hash=True,
                root_outer_receipt=receipt("outer"),
            ),
            command_audit=dict(
                all_exit_codes_zero=True,
                case_only_scope=True,
                assessor_read_or_modified_runner_streams_or_final=False,
                extra_sources_or_sessions=False,
                source_acquisition_requests=0,
            ),
        ),
    )
    owner = dict(
        task=task,
        classification="PUBLIC_TASK7_COMBINED_FINAL_OWNER_RETURN",
        disposition="ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_OPERATOR_REGISTRATIONS_COMPLETE",
        case=body,
        boundaries=dict(
            ordinary_scientific_completions_this_case=1,
            formal_qualified_pair_increment=0,
            new_paper_GET=False,
        ),
        operator_registration=dict(
            task=task,
            visibility="PUBLIC_STATUS_ONLY",
            operator_delta=dict(
                new_case_allocations=0,
                new_scientific_reviews=0,
                formal_credit=0,
                calibration_credit=0,
                production_credit=0,
                GET_or_holdings_query=False,
                live_scheduler_mutation=False,
            ),
        ),
        operator_consolidated_receipt=receipt(
            "PUBLIC-TASK7-OPERATOR-REGISTRATION-CONSOLIDATED-01.json"
        ),
    )
    return owner, task, row, control


def test_saves_only_public_ordinary_projection(packet):
    output = combined_case_terminal(*packet)
    assert output["physical_identity"] == packet[2]
    assert output["formal_credit_delta"] == 0
    assert "operator_registration" not in output


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("case", "ordinary_completion_delta"), True),
        (("case", "actual_source_delivery", "publication_body_read"), True),
        (("case", "actual_source_delivery", "group_sha256"), ["9" * 64]),
        (("case", "operational_boundaries", "terminal", "outer_exit_code"), 1),
        (("case", "assessment_scope", "nonempty_required_details"), 18),
        (("case", "scientific_categories_or_private_prose_exported"), True),
        (
            ("case", "independent_runtime_readback", "path"),
            "PUBLIC-TASK7-ACTUAL-TERMINAL-4-INDEPENDENT-02.json",
        ),
        (
            ("case", "native_clocks", "exclusive_acceptance_write_result_utc"),
            "2020-01-01T00:02:00Z",
        ),
        (("operator_registration", "operator_delta", "new_scientific_reviews"), 1),
    ],
)
def test_inconsistent_public_completion_is_rejected(packet, path, replacement):
    value = packet[0]
    for field in path[:-1]:
        value = value[field]
    value[path[-1]] = replacement
    with pytest.raises(ValueError):
        combined_case_terminal(*packet)


@pytest.mark.parametrize("bad", [None, "", "same bad token", "A" * 64])
def test_matching_malformed_packet_identifiers_are_rejected(packet, bad):
    packet[0]["case"]["case_handoff_sha256"] = packet[3]["source_packet_sha256"] = bad
    with pytest.raises(ValueError, match="Invalid source packet digest"):
        combined_case_terminal(*packet)
