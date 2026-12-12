"""Exercise the independent close, source omission and dated registration boundaries."""

import sys
from pathlib import Path

import pytest
from test_bounded_public_metadata_enrollment import full_redisplay_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_qualified_catalogue_return_20261212 import (  # noqa: E402
    QUALIFIED,
    registrations,
    source_omission,
    terminal,
)


def qualified_terminal():
    case, source, runtime = full_redisplay_fixture()
    case.update(
        source_disposition=QUALIFIED,
        runtime_disposition=QUALIFIED,
        reading_extent={"assessor": {}},
        artifact_pins={},
        control_sha256={},
        source_representation={},
        unqualified_operational_compliance_asserted=False,
    )
    stamp = case["native_terminal_utc"]
    case["outer_exit"]["observed_utc"] = stamp
    source.update(
        owner="source197",
        status=QUALIFIED,
        actual_source_extent={},
        artifact_pins=[],
        control_pins=[],
        reassessment_performed=False,
        scientific_artifacts_modified=False,
        unqualified_operational_compliance=False,
    )
    source["actual_terminal"]["one_turn_completed_zero_turn_failed"] = True
    source["saved_artifact_readback"].update(
        assessment_top_level_components_covered=15,
        assessment_top_level_components_total=15,
        saved_supplied_source_metadata_exact_with_pointer_limits=False,
    )
    runtime.update(
        owner="independent-runtime-checker179",
        disposition=QUALIFIED,
        ordinary_completion_observed=True,
        self_readback=case["self_readback"],
        source_representation={},
        outputs={},
        control_sha256={},
        unqualified_operational_compliance_asserted=False,
    )
    runtime["chronology"]["root_observed_outer_exit_utc"] = stamp
    return case, source, runtime


def test_qualified_terminal_with_unknown_process_finish():
    terminal(*qualified_terminal())


def test_consistently_early_outer_receipt_rejected():
    case, source, runtime = qualified_terminal()
    early = "2026-12-11T00:00:00Z"
    case["outer_exit"]["receipt_saved_utc"] = early
    source["actual_terminal"]["outer_receipt_saved_utc"] = early
    runtime["chronology"]["root_outer_receipt_utc"] = early
    with pytest.raises(ValueError, match="out of order"):
        terminal(case, source, runtime)


def test_source_observer_must_report_all_components():
    case, source, runtime = qualified_terminal()
    source["saved_artifact_readback"]["assessor_model_visible_all_nineteen_details_established"] = (
        False
    )
    with pytest.raises(ValueError):
        terminal(case, source, runtime)


def test_complete_neutral_xref_and_disclosed_missing_output_token_are_distinct():
    case = {
        "source_representation": dict(
            literal_saved_node_fields=62,
            incomplete_node_xref_fields=1,
            description_scope_summaries=2,
            complete_node_description_transcription=False,
            selected_reference_bibliography_projection=True,
            object_xref_omitted_token="test:12",
            whole_original_xref_delivered=True,
            source_omission_repaired=False,
        )
    }
    source = {
        "source_correspondence_exceptions": [
            dict(
                source_file="NODES.tsv",
                source_column="xref",
                source_line=2,
                json_pointer="/node_review/object/xref",
                missing_tokens=["test:12"],
                unexpected_tokens=[],
                all_other_tokens_in_original_order=True,
            )
        ]
    }
    source_omission(case, source, b"id\txref\nobject\ttest:12|other\n")
    with pytest.raises(ValueError, match="neutral object xref"):
        source_omission(case, source, b"id\txref\nobject\ttest:120|other\n")


def test_repeated_registration_path_is_not_another_receipt():
    pin = {"path": "same.json"}
    regs = [{"pin": pin} for _ in range(16)]
    with pytest.raises(ValueError, match="Repeated registration path"):
        registrations(
            dict(
                operator_registrations=regs,
                operator_receipt_pins=[pin] * 16,
                operator_scopes_by_owner={"224": 1, "321": 7},
            )
        )
