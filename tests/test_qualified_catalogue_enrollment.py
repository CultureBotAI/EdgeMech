"""Exercise the independent close, source omission and dated registration boundaries."""

import sys
from pathlib import Path

import pytest
from test_bounded_public_metadata_enrollment import full_redisplay_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_qualified_catalogue_return_20261212 import (  # noqa: E402
    NEUTRAL,
    OUTPUTS,
    QUALIFIED,
    SCOPES,
    census_alias,
    initial_phases,
    named_pins,
    neutral_members,
    registrations,
    require_output_parents,
    require_separate_output,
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
    case["original"] = 17
    pin = {"sha256": "a" * 64, "bytes": 123}
    case["artifact_pins"] = {name: dict(pin) for name in OUTPUTS}
    case["control_sha256"] = {
        name: pin["sha256"]
        for name in ("INPUTS.sha256", "REGISTRATION-17-01.json", "TASK-17-01.md")
    }
    runtime.update(outputs=case["artifact_pins"], control_sha256=case["control_sha256"])
    source["artifact_pins"] = [dict(name=name, **pin) for name in OUTPUTS]
    source["control_pins"] = [dict(name=name, **pin) for name in case["control_sha256"]]
    return case, source, runtime


def test_census_alias_identifies_the_primary_manifest_and_size():
    manifests = {
        scope: {"sha256": str(i) * 64, "sealed_members": i + 1} for i, scope in enumerate(SCOPES)
    }
    correct = {
        "sha256": manifests["primary"]["sha256"],
        "members_verified": manifests["primary"]["sealed_members"],
    }
    census_alias(manifests, correct)
    for bad in (
        {**correct, "members_verified": 99},
        {**correct, "sha256": manifests["journal"]["sha256"]},
    ):
        with pytest.raises(ValueError):
            census_alias(manifests, bad)
    manifests["coverage"] = manifests["journal"]
    with pytest.raises(ValueError, match="Repeated"):
        census_alias(manifests, correct)


def test_actual_evidence_names_sizes_and_digests_are_required():
    case, source, _ = qualified_terminal()
    named_pins(case, source)
    case["artifact_pins"]["NATIVE-FINAL.md"]["bytes"] = 0
    with pytest.raises(ValueError, match="size"):
        named_pins(case, source)
    case["artifact_pins"]["NATIVE-FINAL.md"]["bytes"] = 1
    case["artifact_pins"]["NATIVE-FINAL.md"]["sha256"] = "Invalid"
    with pytest.raises(ValueError, match="digest"):
        named_pins(case, source)
    case["artifact_pins"]["unknown"] = case["artifact_pins"].pop("NATIVE-FINAL.md")
    with pytest.raises(ValueError, match="names"):
        named_pins(case, source)


def test_another_preparation_receipt_cannot_stand_for_admission():
    prep = dict(
        disposition="PASS_ACTUAL_PREPARATION_TERMINAL_AND_EXACT_EIGHT_INPUT_BOUNDARY",
        owner="existing independent179",
        classification="PUBLIC_STATUS_ONLY",
        scientific_completion_increment=0,
        input_sha256={},
        control_sha256={},
    )
    records = [prep, prep.copy(), {}, {}, {"owner": "independent-runtime-checker179"}]
    evidence = [
        {"pin": {"path": str(i), "sha256": str(i) * 64}, "receipt": r}
        for i, r in enumerate(records)
    ]
    with pytest.raises(ValueError):
        initial_phases(evidence, {"control_sha256": {}}, {}, 0)
    evidence[1]["pin"] = evidence[0]["pin"]
    with pytest.raises(ValueError, match="Duplicate public phase"):
        initial_phases(evidence, {"control_sha256": {}}, {}, 0)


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
    source_omission(case, source, b"id\txref\nobject\ttest:12|other\n", "object")
    with pytest.raises(ValueError, match="neutral object xref"):
        source_omission(case, source, b"id\txref\nobject\ttest:120|other\n", "object")
    with pytest.raises(ValueError):
        source_omission(case, source, b"id\txref\nother\ttest:12|other\n", "object")


def test_output_is_disjoint_after_resolving_aliases(tmp_path):
    protected = tmp_path / "source"
    protected.mkdir()
    alias = tmp_path / "indirect"
    alias.symlink_to(protected, target_is_directory=True)
    require_separate_output(tmp_path, tmp_path / "new", protected)
    for out, source in (
        (protected, protected),
        (protected / "new", protected),
        (protected, protected / "nested"),
        (alias / "new", protected),
        (tmp_path, protected),
        (tmp_path / ".." / "elsewhere", protected),
        (tmp_path / "new", tmp_path.parent),
    ):
        with pytest.raises(ValueError):
            require_separate_output(tmp_path, out, source)


def test_eight_neutral_members_are_required_in_their_original_role():
    members = {name: b"x" for name in NEUTRAL}
    assert len(neutral_members(members)) == 8
    members.pop("neutral/RECORD-BIBLIOGRAPHY.json")
    with pytest.raises(ValueError, match="Eight named"):
        neutral_members(members)
    members["operator/RECORD-BIBLIOGRAPHY.json"] = b"x"
    with pytest.raises(ValueError, match="Eight named"):
        neutral_members(members)


def test_protect_nested_packet_write_directories(tmp_path):
    output = tmp_path / "out"
    output.mkdir()
    require_output_parents(output, "handoff", "workflow", "predecessor")
    (output / "handoff").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="Nested output"):
        require_output_parents(output, "workflow", "handoff")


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
