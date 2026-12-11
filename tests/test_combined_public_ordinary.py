"""Synthetic single-case returns with separate administrative receipts, 2026-12-11."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_one_public_ordinary_20261211 import (  # noqa: E402
    HEADER,
    combined_case_terminal,
    combined_source_notes,
)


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


@pytest.fixture
def conditional(packet):
    owner, _, _, control = packet
    case = owner["case"]
    owner["disposition"] = "ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_OPERATOR_REGISTRATIONS_COMPLETE_SAME_SLOT_AWAITING_M1_NEUTRALS"
    owner["boundaries"].update(additional_comparator_or_case_allocation=False, new_conditional_slot=False)
    owner["operator_registration"] = {
        "task": 7, "classification": "PUBLIC_TASK7_OPERATOR_REGISTRATION_CONSOLIDATED",
        "disposition": "DATED_OPERATOR_REGISTRATIONS_COMPLETE_SAME_CONDITIONAL_SLOT_SELECTED_FOR_M1_HANDOFF_ONLY",
        "increments_from_operator_registration": dict(scientific_assessments=0, formal=0, census=0,
                                                     new_source_GET=0, new_slot=0, scheduling_mutation=0),
    }
    control["public_return_profile"] = "combined_conditional_slot_terminal"
    control["source_roles"] = {"selected_subject": "A", "canonical_subject": "B", "target": "C", "assembly": "D",
                               "meta_configured_taxonomy": "E", "separately_hashed_native_numeric_release": "unknown",
                               "literal_release_and_producer_publications": ""}
    control["neutral_groups"][0]["source_bytes"] = 5
    case["source_roles"] = dict(control["source_roles"])
    case["traits_evaluated"] = False
    del case["new_direct_field_paper_binding"], case["immediate_field_source"]
    case["self_readback_limit"] = dict(stock_tools_reopened_parsed_compared_saved_artifacts=True,
                                       independent_saved_schema_and_hash_verification=True,
                                       later_whole_store_redisplay_observed=False,
                                       whole_six_axes_and_19_detail_values_model_redisplay_established=False,
                                       whole_report_model_redisplay_established=False,
                                       whole_assessment_model_redisplay_established=False)
    delivery = case["actual_source_delivery"]
    del delivery["paper_bytes_independently_verified"]
    delivery.update(input_bytes=[5], trait_or_genome_analysis=False, source_review_repeated_extraction=False)
    audit = case["operational_boundaries"]["command_audit"]
    del audit["all_exit_codes_zero"], audit["source_acquisition_requests"]
    audit.update(all_decoded_exit_codes_zero=True, scientific_source_acquisition_requests=0,
                 original_source_truncation_observed=False, public_calls=1, public_results=1, decoded_results=2,
                 additional_explicit_exit0_summaries=0, additional_selected_projections_without_exit_metadata=1)
    case["independent_runtime_readback"] = receipt("PUBLIC-TASK7-ACTUAL-TERMINAL-3-INDEPENDENT-01.json")
    return packet


def test_preserves_source_and_command_scope_on_conditional_registration(conditional):
    result = combined_case_terminal(*conditional)
    assert result["command_audit"]["additional_selected_projections_without_exit_metadata"] == 1
    assert result["source_roles"] == conditional[3]["source_roles"]
    assert "new_direct_field_paper_binding" not in result
    assert "operator_registration" not in result


@pytest.mark.parametrize(("path", "replacement"), [
    (("boundaries", "new_conditional_slot"), True),
    (("operator_registration", "increments_from_operator_registration", "scientific_assessments"), False),
    (("case", "actual_source_delivery", "input_bytes"), [5.0]),
    (("case", "operational_boundaries", "command_audit", "decoded_results"), True),
    (("case", "self_readback_limit", "whole_report_model_redisplay_established"), True),
    (("case", "source_roles", "assembly"), "other"),
    (("case", "actual_source_delivery", "publication_body_read"), True),
])
def test_rejects_conflicting_conditional_metadata(conditional, path, replacement):
    value = conditional[0]
    for key in path[:-1]:
        value = value[key]
    value[path[-1]] = replacement
    with pytest.raises(ValueError):
        combined_case_terminal(*conditional)


@pytest.fixture
def source_notes(packet):
    owner, task, row, control = packet
    case = owner["case"]
    case["independent_result"] = "SOURCE_ARTIFACT_AND_RUNTIME_CHECKS_PASS_WITH_RECORDED_LIMITS"
    control["neutral_manifest_sha256"] = case["neutral_manifest_sha256"] = "f" * 64
    case["neutral_release_file_sha256"] = control["neutral_groups"][0]["sha256"]
    fields = {b"subject": b"one", b"object": b"two", b"publications": b"", b"primary_knowledge_source": b"source"}
    case["source_roles"] = dict(primary_source="source", selected_taxon="one", retained_property="two",
                                release_and_producer_publications="", M1_notes_in_assessor_positive_inputs=False)
    control["source_roles"] = dict(case["source_roles"])
    owner.update(disposition="ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_TWO_OPERATOR_SOURCE_NOTES_REGISTERED",
                 saved_utc=case["root_accepted_utc"])
    owner["boundaries"].update(new_ordinary_completions=1, other_case_or_comparator_allocation=False, blind_input_or_contact=False)
    clocks = case["native_clocks"]
    for new, old in (("acceptance_write_result_utc", "exclusive_acceptance_write_result_utc"),
                     ("acceptance_reopen_result_utc", "acceptance_parse_hash_reopen_result_utc"),
                     ("first_source_call_utc", "first_scientific_source_call_utc"),
                     ("seven_source_results_utc", "first_scientific_source_result_utc"),
                     ("whole_assessment_report_self_readback_result_utc", "saved_completion_measured_utc"),
                     ("root_outer_exit_observed_utc", "root_outer_completion_receipt_recorded_utc")):
        clocks[new] = clocks[old]
    case["self_readback_limit"] = dict(whole_assessment_json_equal=True, whole_report_numbered_text_equal=True,
                                     whole_readback_json_equal=True, whole_completion_json_equal=True,
                                     full_axes_and_19_detail_values_delivered=True, original_truncation_observed=False,
                                     model_visible_whole_readback_result_utc=clocks["whole_assessment_report_self_readback_result_utc"])
    case["actual_source_delivery"].update(source_bytes=17, assembly_analysis=False, source_review_repeated_extraction=False)
    case["operational_boundaries"]["terminal"].update(native_final_links_saved_completion=True, native_final_quotes_completion_hash=False)
    case["operational_boundaries"]["command_audit"].update(stock_commands_and_literal_writes_only=True,
                    all_decoded_exit_codes_zero=True, scientific_source_acquisition_requests=0,
                    original_source_or_self_readback_truncation_observed=False, public_calls=2, public_results=2, decoded_results=4)
    case["independent_runtime_readback"] = receipt("PUBLIC-TASK7-ACTUAL-TERMINAL-3-INDEPENDENT-01.json")
    control["operator_notes"], owner["operator_source_uptakes"] = [], []
    for original in (row["ordinal"], row["ordinal"] + 1):
        pin = receipt(f"PUBLIC-TASK{task}-NOTE-{original}.json")
        record = dict(original=original, task=task, visibility="PUBLIC_OPERATOR_METADATA_ONLY",
                      disposition="ADDITIVE_M1_SOURCE_NOTE_REGISTERED_TO_EXISTING_SOURCE_OWNER",
                      owner=dict(new_case_allocation=False), credits_added=dict(scientific=0, formal=0, calibration=0, production=0),
                      preservation=dict(existing_science_unchanged=True, operator_note_in_assessor_inputs=False,
                                        new_positive_sources_added=0, new_assessments_from_this_uptake=0))
        owner["operator_source_uptakes"].append(dict(owner_record=record, receipt=pin))
        control["operator_notes"].append(dict(original=original, filename=pin["path"], sha256=pin["sha256"]))
    return *packet, fields


def test_two_notes_count_as_a_single_ordinary_terminal(source_notes):
    result = combined_source_notes(*source_notes)
    assert result["ordinary_completion_delta"] == 1
    assert len(result["operator_note_receipts"]) == 2
    assert result["terminal"]["native_final_quotes_completion_hash"] is False
    assert result["exact_outer_exit_utc"] == "UNKNOWN"


@pytest.mark.parametrize(("path", "replacement"), [
    (("operator_source_uptakes", 1, "owner_record", "credits_added", "scientific"), 1),
    (("operator_source_uptakes", 1, "owner_record", "original"), 3),
    (("operator_source_uptakes", 0, "owner_record", "preservation", "operator_note_in_assessor_inputs"), True),
    (("case", "actual_source_delivery", "source_bytes"), 17.0),
    (("case", "actual_source_delivery", "assembly_analysis"), True),
    (("case", "operational_boundaries", "command_audit", "stock_commands_and_literal_writes_only"), False),
    (("case", "operational_boundaries", "terminal", "native_final_quotes_completion_hash"), True),
    (("case", "independent_runtime_readback", "sha256"), "short"),
    (("case", "source_roles", "retained_property"), "different"),
    (("boundaries", "new_ordinary_completions"), 2),
])
def test_rejects_inconsistent_source_note_return(source_notes, path, replacement):
    value = source_notes[0]
    for key in path[:-1]:
        value = value[key]
    value[path[-1]] = replacement
    with pytest.raises(ValueError):
        combined_source_notes(*source_notes)


def test_requires_explicit_stock_command_attestation(source_notes):
    del source_notes[0]["case"]["operational_boundaries"]["command_audit"]["stock_commands_and_literal_writes_only"]
    with pytest.raises(ValueError, match="stock_commands"):
        combined_source_notes(*source_notes)


@pytest.fixture
def grouped(source_notes):
    owner, task, row, control, fields = source_notes
    case = owner["case"]
    fields[b"predicate"] = b"relation"
    control["public_return_profile"] = "grouped_source_scopes_terminal"
    owner["disposition"] = "ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_THREE_OPERATOR_SOURCE_SCOPES_REGISTERED"
    roles = dict(primary_source="source", released_relation="one relation two", release_and_producer_publications="",
                 retained_paper_locator_is_personal_reading=False, M1_operator_notes_in_assessor_inputs=False,
                 extra_PDF_or_model_added=False)
    control["source_roles"], case["source_roles"] = dict(roles), dict(roles)
    case["assessment_scope"].update(nonempty_detail_values=19, strict_model_project_convention_and_primary_relation_fields_separate=True)
    names = list("abcdef")
    files = {k: receipt(k) for k in names}
    control.update(neutral_files=files, neutral_release_filename="a")
    case["neutral_release_file_sha256"] = files["a"]["sha256"]
    clocks = case["native_clocks"]
    clocks.update(first_two_source_results_utc=clocks["seven_source_results_utc"],
                  remaining_four_source_results_utc=clocks["seven_source_results_utc"],
                  stored_assessment_report_reopen_summary_result_utc=clocks["saved_completion_measured_utc"],
                  model_visible_access_rights_and_report_suffix_result_utc=clocks["saved_completion_measured_utc"],
                  separately_measured_root_outer_poll_utc="UNKNOWN")
    groups = [dict(files=names[:2], source_bytes=34, whole_exact=True, call_utc=clocks["first_source_call_utc"],
                   result_utc=clocks["first_two_source_results_utc"]),
              dict(files=names[2:], source_bytes=68, whole_exact=True, call_utc=clocks["first_two_source_results_utc"],
                   result_utc=clocks["remaining_four_source_results_utc"])]
    case["actual_source_delivery"] = dict(groups=groups, source_truncations=0, source_recovery_required=False,
            article_abstract_pdf_image_read=False, upstream_whole_tables_generator_model_authorities_read=False, additional_positive_sources=0)
    case["self_readback_limit"] = dict(whole_assessment_and_report_successfully_reopened_into_tool_storage=True,
            whole_assessment_or_report_redisplayed_to_model_by_that_call=False,
            compact_reopen_summaries_equal_saved_representations=True, later_actual_access_rights_and_report_lines23_to_end_equal_saved=True,
            later_raw_text_bytes=20, later_raw_text_sha256="7" * 64, later_raw_text_result_utc=clocks["saved_completion_measured_utc"],
            assessment_19_detail_values_full_redisplay_established=False, whole_completion_reopened_to_model=True,
            independent_post_terminal_saved_json_parsed_and_checked=True, original_truncation_observed=False)
    case["operational_boundaries"]["terminal"]["native_final_quotes_completion_hash"] = True
    case["operational_boundaries"]["command_audit"].update(decoded_full_result_objects=2, all2_numeric_exit_codes_zero=True,
            additional_compact_exit0_summaries=1, additional_raw_text_result_exit0_branch=1, underlying_command_invocations=4)
    boundary = dict(neutral_files=6, all_neutral_bytes_preserved=True, operator_supplement_added_to_assessor_inputs=False,
            extra_PDF_or_model_added=False, M1_reading_inherited_by_preparer_or_assessor=False, scientific_categories_prescribed=False,
            reservation_or_dispatch_performed=False)
    administrative = dict(task=task, classification="EXPLICITLY_PUBLIC_OPERATOR_SOURCE_ACCOUNTING_REGISTRATION",
            status="REGISTERED_SAVED_METADATA_WITH_STATED_LIMITS", external_delivery_performed=False,
            increments=dict(source_acquisitions=0, source_field_mappings=0, scientific_reviews=0, census=0, formal=0,
                            calibration=0, production=0, scheduler_mutations=0))
    records = [dict(task=task, original=row["ordinal"], status="ADDITIVE_M1_OPERATOR_NOTE_REGISTERED",
                    visibility="PUBLIC_OPERATOR_SOURCE_UPTAKE_ONLY", credits_added=dict(scientific=0, formal=0, calibration=0, production=0),
                    frozen_scientific_boundary=boundary), dict(administrative), dict(administrative)]
    owner["operator_source_uptakes"], control["operator_notes"] = [], []
    for i, record in enumerate(records):
        pins = {key: receipt(f"{i}-{key}.json") for key in ("receipt", "owner_readback")}
        owner["operator_source_uptakes"].append(dict(owner_record=record, **pins))
        control["operator_notes"].append({k: dict(filename=v["path"], sha256=v["sha256"]) for k, v in pins.items()})
    return source_notes


def test_grouped_delivery_preserves_attribution_and_three_registrations(grouped):
    result = combined_source_notes(*grouped)
    assert result["ordinary_completion_delta"] == 1
    assert len(result["operator_note_receipts"]) == 3
    assert result["self_readback_limit"]["assessment_19_detail_values_full_redisplay_established"] is False


@pytest.mark.parametrize("index", [1, 2])
@pytest.mark.parametrize("classification", [None, "PRIVATE"])
def test_both_administrative_records_must_be_expressly_public(grouped, index, classification):
    record = grouped[0]["operator_source_uptakes"][index]["owner_record"]
    if classification is None:
        del record["classification"]
    else:
        record["classification"] = classification
    with pytest.raises(ValueError, match="classification"):
        combined_source_notes(*grouped)


@pytest.mark.parametrize(("path", "value"), [
    (("case", "actual_source_delivery", "groups", 1, "files"), list("cdee")),
    (("case", "actual_source_delivery", "groups", 0, "source_bytes"), 34.0),
    (("case", "actual_source_delivery", "article_abstract_pdf_image_read"), True),
    (("case", "self_readback_limit", "assessment_19_detail_values_full_redisplay_established"), True),
    (("case", "operational_boundaries", "command_audit", "underlying_command_invocations"), 3),
    (("case", "native_clocks", "separately_measured_root_outer_poll_utc"), "known"),
    (("operator_source_uptakes", 0, "owner_record", "frozen_scientific_boundary", "M1_reading_inherited_by_preparer_or_assessor"), True),
    (("operator_source_uptakes", 1, "owner_record", "increments", "scientific_reviews"), 1),
    (("operator_source_uptakes", 2, "owner_readback", "bytes"), True),
])
def test_grouped_delivery_rejects_contradictory_extent(grouped, path, value):
    data = grouped[0]
    for key in path[:-1]:
        data = data[key]
    data[path[-1]] = value
    with pytest.raises(ValueError):
        combined_source_notes(*grouped)


@pytest.fixture
def direct(grouped):
    owner, task, row, control, fields = grouped
    case = owner["case"]
    control["public_return_profile"] = "direct_source_scopes_terminal"
    owner["disposition"] = "ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_TWO_OPERATOR_SCOPES_REGISTERED"
    control["neutral_files"] = {chr(97 + i): receipt(str(i)) for i in range(14)}
    control["neutral_header_filename"] = "b"
    control["neutral_files"]["b"]["sha256"] = HEADER
    entries = [f"{pin['sha256']}  neutral/{name}\n" for name, pin in control["neutral_files"].items()]
    case["neutral_manifest_sha256"] = control["neutral_manifest_sha256"] = hashlib.sha256("".join(entries).encode()).hexdigest()
    case["neutral_release_file_sha256"] = control["neutral_files"]["a"]["sha256"]
    control["source_roles"].update(operator_paper_access_separate_from_assessor=True, M1_or_operator_notes_in_assessor_inputs=False)
    case["source_roles"] = control["source_roles"].copy()
    extent = {"preparation-worker-01": dict(whole_files=14, source_bytes=238, all_exact=True, original_source_truncation=False),
              "preparation_operator_paper": dict(whole_column_or_page=False, rendered_page=False, abstract=False, whole_article=False,
              in_assessor_inputs=False, source_object_sha256="d" * 64, matched_text_lines=1)}
    case["source_extent_by_reader"] = control["reading_attribution"] = extent
    clocks = case["native_clocks"]
    clocks.update(fourteen_source_results_utc=clocks["seven_source_results_utc"],
                  completion_reopen_hash_result_utc=clocks["completion_parse_hash_reopen_result_utc"],
                  whole_assessment_and_report_self_readback_result_utc=clocks["saved_completion_measured_utc"],
                  measured_completion_clock_utc=case["saved_completion_utc"],
                  root_outer_receipt_utc=clocks["root_outer_completion_receipt_recorded_utc"], exact_outer_exit_utc="UNKNOWN")
    case["actual_source_delivery"] = dict(scope="Selected originals,238 source bytes.", direct_cat_results=14,
            whole_exact_file_comparisons=14, source_truncations=0, source_recovery_required=False, article_abstract_pdf_image_read=False,
            external_source_targets_accessed=0, additional_positive_sources=0, call_utc=clocks["first_source_call_utc"],
            result_utc=clocks["fourteen_source_results_utc"])
    case["self_readback_limit"] = dict(whole_assessment_json_equals_saved=True, whole_numbered_report_equals_saved=True,
            whole_readback_json_equals_saved=True, whole_completion_json_equals_saved=True,
            all_six_axes_nineteen_details_in_delivered_assessment=True, original_truncation=False, native_final_links_completion_path=True,
            native_final_has_completion_hash=False, assessment_report_result_utc=clocks["whole_assessment_and_report_self_readback_result_utc"])
    case["operational_boundaries"] = dict(acceptance_before_source=True, full_operational_compliance=True,
            terminal=dict(native_task_complete_observed=True, root_outer_exit_code=0, events_turn_completed=1, events_turn_failed=0,
                          exact_outer_exit_utc="UNKNOWN", native_final_saved_and_matches_actual_final=True),
            command_counts=dict(calls=1, numeric_results=2, public_results=1, exit0=2, inputs=14, axes=6, details=19,
                                nonempty_details=19, output_files=len(case["artifact_pins"])))
    owner["operator_source_uptakes"] = []
    control["operator_notes"] = []
    for i, (classification, credits) in enumerate((
            ("EXPLICITLY_PUBLIC_OPERATOR_REGISTRATION", "scientific_reviews formal_credit calibration production source_acquisition scheduler_mutations"),
            ("EXPLICITLY_PUBLIC_OPERATOR_SOURCE_IDENTITY_REGISTRATION",
             "source_acquisitions new_physical_originals field_paper_bindings scientific_reviews formal calibration production census scheduler_mutations"))):
        record = dict(task=task, classification=classification, increments=dict.fromkeys(credits.split(), 0))
        pins = {k: receipt(f"PUBLIC-TASK{task}-DEMO-{i}-{k}.json") for k in (("receipt", "owner_readback") if i else ("receipt",))}
        owner["operator_source_uptakes"].append(dict(owner_record=record, **pins))
        control["operator_notes"].append({k: dict(filename=p["path"], sha256=p["sha256"]) for k, p in pins.items()})
    return grouped


def test_direct_public_delivery_preserves_limits(direct):
    result = combined_source_notes(*direct)
    assert result["terminal"]["root_outer_exit_code"] == 0
    assert "outer_receipt" not in result
    assert result["command_audit"]["numeric_results"] == 2
    assert result["actual_source_delivery"]["article_abstract_pdf_image_read"] is False
    assert "owner_readback" not in result["operator_note_receipts"][0]


def test_direct_checks_every_member_even_when_its_size_matches(direct):
    direct[3]["neutral_files"]["m"]["sha256"] = "3" * 64
    with pytest.raises(ValueError, match="neutral_manifest_sha256"):
        combined_source_notes(*direct)


@pytest.mark.parametrize(("path", "value"), [
    (("case", "actual_source_delivery", "scope"), "Selected originals,2238 source bytes."),
    (("case", "actual_source_delivery", "whole_exact_file_comparisons"), 14.0),
    (("case", "actual_source_delivery", "article_abstract_pdf_image_read"), True),
    (("case", "source_extent_by_reader", "preparation_operator_paper", "in_assessor_inputs"), True),
    (("case", "self_readback_limit", "native_final_has_completion_hash"), True),
    (("case", "operational_boundaries", "terminal", "events_turn_failed"), False),
    (("case", "native_clocks", "root_outer_receipt_utc"), "1999-01-01T00:00:00Z"),
    (("operator_source_uptakes", 0, "owner_record", "classification"), "PRIVATE"),
    (("operator_source_uptakes", 1, "owner_record", "increments", "field_paper_bindings"), 1),
    (("operator_source_uptakes", 1, "owner_readback", "bytes"), 0),
])
def test_direct_excludes_contradictory_source_or_administrative_claims(direct, path, value):
    parent = direct[0]
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    with pytest.raises(ValueError):
        combined_source_notes(*direct)
