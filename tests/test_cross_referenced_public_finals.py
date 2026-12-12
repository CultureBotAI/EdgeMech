"""Protect a previously completed source from reassignment at redelivery, 2026-12-12."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_cross_referenced_public_finals_20261212 import (  # noqa: E402
    CASE_RECEIPT_NAMES,
    REGISTRATION_IDENTITIES,
    bounded_readback,
    check_locator,
    component_readback,
    conditional_slot,
    current_members,
    editor_readback,
    independent_pair,
    projection_readback,
    qualified_case_receipts,
    qualified_registration_pairs,
    sha,
)


@pytest.mark.parametrize(("section", "key", "replacement"), [
    ("operational_exception", "final_digest", "f" * 64),
    ("operational_exception", "input_or_control_mutation", True),
    ("operational_exception", "scientific_axes_and_nineteen_detail_values_unchanged", False),
    ("source_contract", "raw_row_and_header_serializations_supplied", True),
    ("self_readback", "original_exclusive_literal_artifacts_unchanged", True),
    ("independent_dispositions", "runtime", "PASS"),
])
def test_corrected_projection_preserves_the_initial_edit_and_reader_limits(section, key, replacement):
    disposition = "BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_DISCLOSED_EDITOR_OPERATION"
    source = {"native_summary": {"complete_line_sha256": "a" * 64}}
    case = dict(nonempty_detail_count=19, literal_blank_detail_count=0,
                scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY", unqualified_operational_compliance_asserted=False,
                independent_dispositions=dict(source=disposition, runtime=disposition),
                output_pins={"ASSESSMENT.json": {"sha256": "b" * 64}},
                operational_exception=dict(affected_json_pointer="/source_projection/native_summary/complete_line_sha256",
                    initial_digest_characters=80, final_digest_characters=64, final_digest="a"*64, initial_digest="a"*80,
                    initial_assessment_sha256="c"*64, final_assessment_sha256="b"*64, only_one_json_field_changed=True,
                    scientific_axes_and_nineteen_detail_values_unchanged=True, three_interpretation_context_objects_unchanged=True,
                    input_or_control_mutation=False, final_persisted_projections_equal_sources=True, literal_only_no_editor_rule_satisfied=False),
                source_contract=dict(raw_row_and_header_serializations_supplied=False, released_endpoint_rows_supplied=False,
                                     producer_object_node_supplied=False, shared_values_equal=True),
                self_readback=dict(whole_assessment_model_visible_json_equals_saved=True, all_nineteen_detail_values_model_visible=True,
                    complete_report_model_visible_equal_saved=True, original_exclusive_literal_artifacts_unchanged=False,
                    four_other_initial_literal_artifacts_unchanged=True))
    projection_readback(case, source)
    case[section][key] = replacement
    with pytest.raises(ValueError, match=key):
        projection_readback(case, source)


@pytest.mark.parametrize(("section", "field", "replacement"), [
    ("self_readback", "whole_assessment_model_visible_json_equals_saved", False),
    ("source_operational_qualification", "assessor_editor_operation_observed", True),
    ("source_contract", "relation_node_supplied", True),
    ("independent_dispositions", "source", "PASS_FULL_CHAPTER_READING"),
    ("actual_reader_extent", "M1", "Whole chapter read"),
    ("assessor", "external_article_abstract_or_full_upstream_reads", True),
    ("preparation", "article_body_read", True),
])
def test_complete_readback_does_not_expand_bounded_case_sources(section, field, replacement):
    case = dict(nonempty_detail_count=19, literal_blank_detail_count=0, unqualified_operational_compliance_asserted=True,
                scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY")
    case["independent_dispositions"] = dict(source="PASS_PERSISTED_CONTRACT_AND_BOUNDED_SOURCE_CORRESPONDENCE",
        runtime="PASS_ACTUAL_TERMINAL_PERSISTED_SIX_AXIS_CONTRACT_AND_FULL_SELF_READBACK")
    case["source_operational_qualification"] = dict(failed_source_row_comparisons=0, assessor_editor_operation_observed=False,
        five_initial_literal_artifacts_equal_final_bytes=True, scientific_artifacts_modified_by_checker=False,
        checker_repair_or_rerating=False, unqualified_operational_compliance=True)
    case["self_readback"] = dict(whole_assessment_model_visible_json_equals_saved=True,
        all_nineteen_detail_values_model_visible=True, complete_report_model_visible_equal_saved=True,
        whole_readback_model_visible_json_equals_saved=True, whole_completion_model_visible_json_equals_saved=True,
        original_exclusive_literal_artifacts_unchanged=True, native_final_links_completion_path=True, native_final_has_completion_hash=False)
    case["actual_reader_extent"] = dict(M1="No chapter-page passage or strain-specific manual statement is attested.",
        preparation=dict(abstract_text_read=False, article_body_read=False, original_source_truncation=False),
        assessor=dict(source_call_count=2, source_command_result_count=7, numeric_exit_metadata_in_source_results=True,
                      observed_source_truncation=False, external_article_abstract_or_full_upstream_reads=False, source_GET=False))
    case["source_contract"] = dict(supplied_node_rows=2, relation_node_supplied=False, producer_fields=17,
                                   release_fields=30, shared_producer_release_columns=17, shared_values_equal=True)
    bounded_readback(case)
    container = case["actual_reader_extent"] if section in ("preparation", "assessor") else case
    container[section][field] = replacement
    with pytest.raises(ValueError, match=field):
        bounded_readback(case)


@pytest.mark.parametrize(("section", "field", "replacement"), [
    ("operational_exception", "unqualified_operational_compliance", True),
    ("operational_exception", "scientific_axes_unchanged", False),
    ("source_operational_qualification", "editor_result_utc", "2026-12-12T03:01:00Z"),
    ("self_readback", "whole_assessment_model_visible_json_equals_saved", True),
    ("actual_reader_extent", "M1", None),
])
def test_disclosed_editor_exception_preserves_qualification(section, field, replacement):
    named = ["ASSESSMENT.json", "REPORT.md"]
    disposition = "BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_DISCLOSED_EDITOR_OPERATION"
    edited_at = "2026-12-12T01:01:00Z"
    case = dict(nonempty_detail_count=19, literal_blank_detail_count=0,
                scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY", unqualified_operational_compliance_asserted=False,
                independent_dispositions={"source": disposition, "runtime": disposition},
                saved_completion_utc="2026-12-12T01:02:00Z", output_pins={n: {"sha256": sha(n.encode())} for n in named})
    case["operational_exception"] = dict(
        kind="FOUR_SED_IN_PLACE_SUBSTITUTIONS_AFTER_TWO_FAILED_COMPARISONS", command_count=4,
        affected_artifact_basenames=named, source_artifacts_modified=False, exact_observed_substitutions_explain_final_bytes=True,
        scientific_axes_unchanged=True, scientific_context_objects_unchanged=True, final_persisted_rows_equal_sources=True,
        final_row_comparison_results_zero=10, unqualified_operational_compliance=False, waiver_or_repair_by_checker=False,
        initial_literal_pins={n: {"sha256": sha(("initial " + n).encode()), "bytes": 20} for n in named}, result_utc=edited_at)
    case["source_operational_qualification"] = dict(failed_source_row_comparisons=2, assessor_editor_operation_observed=True,
        editor_result_utc=edited_at, source_row_comparison_results_exit_zero_after_correction=10,
        unqualified_operational_compliance=False)
    case["actual_reader_extent"] = dict(M1="M1 read Cibrario in an earlier review",
        preparation=dict(abstract_text_read=False, article_body_read=False),
        assessor=dict(source_GET=False, numeric_exit_metadata_in_source_results=False,
                      external_article_abstract_or_full_upstream_reads=False, last_whole_source_result_utc="2026-12-12T01:00:00Z"))
    case["self_readback"] = dict(whole_assessment_model_visible_json_equals_saved=False,
        eight_of_nine_assessment_top_level_values_model_visible_equal_saved=True, unredisplayed_top_level_component="exact_tsv",
        all_nineteen_detail_values_model_visible=True, original_exclusive_literal_artifacts_unchanged=False,
        native_final_links_completion_path=True, native_final_has_completion_hash=False)
    editor_readback(case)
    case[section][field] = replacement
    with pytest.raises(ValueError):
        editor_readback(case)


@pytest.mark.parametrize(("section", "field", "value"), [
    ("self_readback", "whole_assessment_model_visible_json_equals_saved", True),
    ("self_readback", "all_eight_assessment_top_level_values_model_visible_equal_saved", False),
    ("operator_only_cached_paper_access", "reader", "assessor"),
    ("operator_only_cached_paper_access", "whole_article_read", True),
])
def test_component_readback_preserves_reader_and_scope(section, field, value):
    case = {
        "ordinal": 7094954, "nonempty_detail_count": 19, "literal_blank_detail_count": 0,
        "unqualified_operational_compliance_asserted": False,
        "scientific_approval": "NOT_INFERRED_FROM_PROCESS_VALIDITY",
        "independent_dispositions": {
            "source": "PASS_WITH_DISCLOSED_NODE_SUMMARIES_AND_COMPONENT_READBACK",
            "runtime": "PASS_ACTUAL_TERMINAL_PERSISTED_CONTRACT_AND_COMPLETE_COMPONENT_READBACK",
        },
        "self_readback": {
            "whole_assessment_model_visible_json_equals_saved": False,
            "all_eight_assessment_top_level_values_model_visible_equal_saved": True,
            "all_nineteen_detail_values_model_visible": True,
            "complete_report_model_visible_equal_saved": True,
            "whole_readback_model_visible_json_equals_saved": True,
            "whole_completion_model_visible_json_equals_saved": True,
            "native_final_links_completion_path": False, "native_final_has_completion_hash": True,
        },
        "actual_reader_extent": {"assessor": {
            "source_call_count": 5, "source_command_result_count": 13,
            "numeric_exit_metadata_in_source_results": True,
            "observed_source_truncation": False, "source_GET": False,
        }},
        "operator_only_cached_paper_access": {
            "reader": "preparation-worker-01", "physical_page_read": 2, "printed_page": 1483,
            "context_line_count": 20, "text_layer_only": True, "rendered_view": False,
            "whole_article_read": False, "not_in_assessor_inputs": True, "no_reading_depth_transfer": True,
        },
    }
    component_readback(case)
    case[section][field] = value
    with pytest.raises(ValueError, match=field):
        component_readback(case)


@pytest.mark.parametrize(("section", "field", "value"), [
    ("same_slot", "new_slot_created", True),
    ("self_readback", "whole_readback_model_visible_json_equals_saved", True),
    ("source_contract", "publisher_abstract_text_supplied", True),
])
def test_conditional_slot_retains_original_authority_and_reader_limits(section, field, value):
    case = dict(ordinal=16814951, nonempty_detail_count=19, literal_blank_detail_count=0,
                scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY",
                independent_dispositions=dict(source="PASS_WITH_DISCLOSED_SELF_READBACK_LIMITS",
                    runtime="BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_SELECTED_SELF_READBACK_ONLY"),
                self_readback=dict(whole_assessment_model_visible_json_equals_saved=False,
                    whole_readback_model_visible_json_equals_saved=False, all_nineteen_detail_values_model_visible=True,
                    selected_readback_fields_model_visible_equal_saved=True, whole_completion_model_visible_json_equals_saved=True,
                    independent_post_terminal_whole_saved_reopens=True),
                actual_reader_extent={"assessor": dict(source_call_count=2, source_command_result_count=6,
                    numeric_exit_metadata_in_source_results=True, observed_source_truncation=False, source_GET=False)},
                source_contract=dict(publication_pmid=None, release_and_producer_publications="EMPTY",
                    publisher_abstract_text_supplied=False))
    owner = dict(task=165, case=case, state="EXISTING_CONDITIONAL_SLOT_SOLE_ORIGINAL_COMPLETE",
                 operator_registration="NONE_REQUESTED_BY_THIS_DELIVERY", other_case_allocation=False,
                 new_source_GET=False, same_slot=dict(original=16814951, state="USED_ONCE_FOR_SELECTED_ORIGINAL",
                 new_slot_created=False))
    conditional_slot(owner)
    target = owner["same_slot"] if section == "same_slot" else case[section]
    target[field] = value
    with pytest.raises(ValueError, match=field):
        conditional_slot(owner)


@pytest.mark.parametrize("fault", ["swapped", "path_missing", "wrong_ordinal", "duplicate_hash"])
def test_qualified_case_receipts_bind_five_distinct_public_roles(fault):
    case = {role: dict(path=f"PUBLIC-TASK164-{label}-01.json", sha256=sha(role.encode()), bytes=30)
            for role, label in CASE_RECEIPT_NAMES.items()}
    qualified_case_receipts(case)
    caller, prep = case["caller_admission"], case["preparation_independent"]
    if fault == "swapped":
        case["caller_admission"], case["preparation_independent"] = prep, caller
    elif fault == "path_missing":
        del caller["path"]
    elif fault == "wrong_ordinal":
        caller["path"] = caller["path"].replace("649141", "649142")
    else:
        caller["sha256"] = prep["sha256"]
    with pytest.raises(ValueError):
        qualified_case_receipts(case)


def registration_pin(name, value):
    data = (json.dumps(value, indent=2) + "\n").encode()
    return dict(path=name, bytes=len(data), sha256=sha(data))


def registration_owner(fault=None):
    entries = []
    for i, (series, revision, scope, status) in enumerate(REGISTRATION_IDENTITIES):
        base = f"PUBLIC-TASK164-MICROBEDECODER-{series}-321"
        amounts = dict.fromkeys(["scientific_assessments", "scientific_credit", "census", "live_scheduler_edits", "new_acquisition"], 0)
        reg = dict(status=status, owner="incumbent source-accounting #321", manifest=dict(scope=scope, file="HANDOFF.sha256"),
                   increments=amounts, actual_opened_utc=dict(first="2026-12-12T04:50:00Z", last="2026-12-12T04:51:00Z"),
                   registration_utc="2026-12-12T04:57:00Z")
        if i == 0 and fault == "credited_registration":
            reg["increments"]["census"] = 1
        elif fault == "rejected_registrations":
            reg["status"] = "REJECTED"
        elif i == 0 and fault == "wrong_scope":
            reg["manifest"]["scope"] = "overlap"
        pin = registration_pin(f"{base}-UPTAKE-{revision}.json", reg)
        entries.append({"pin": pin, "receipt": reg})
        target = dict(file=pin["path"], bytes=pin["bytes"], sha256=pin["sha256"])
        proof = dict(status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED", owner="same incumbent #321",
                     whole_bytes_and_JSON_reopened=True, independent_review=False, limits_preserved=True,
                     target=target, readback_utc="2026-12-12T04:58:00Z")
        if i == 0 and fault == "early_readback":
            proof["readback_utc"] = "2026-12-12T04:56:00Z"
        if i == 0 and fault in ("independent_review", "limits_preserved"):
            proof[fault] = not proof[fault]
        if i == 0 and fault in ("missing_independent_review", "missing_limits_preserved"):
            del proof[fault.removeprefix("missing_")]
        entries.append({"pin": registration_pin(f"{base}-OWNER-READBACK-{revision}.json", proof), "receipt": proof})
    return dict(operator_registrations=entries, operator_receipt_pins=[e["pin"] for e in entries],
                recorded_utc="2026-12-12T05:18:00Z")


@pytest.mark.parametrize("fault", ["swapped_readbacks", "repeated_pin", "credited_registration", "wrong_pin_index",
                                   "rejected_registrations", "wrong_scope", "early_readback", "substituted_pairs",
                                   "independent_review", "limits_preserved", "missing_independent_review", "missing_limits_preserved"])
def test_qualified_registration_and_readback_pairs(fault):
    qualified_registration_pairs(registration_owner())
    owner = registration_owner(fault)
    entries = owner["operator_registrations"]
    if fault == "swapped_readbacks":
        entries[1], entries[3] = entries[3], entries[1]
        owner["operator_receipt_pins"] = [e["pin"] for e in entries]
    elif fault == "repeated_pin":
        entries[1]["pin"] = entries[0]["pin"]
    elif fault == "substituted_pairs":
        entries[:4] = entries[2:4] + entries[:2]
        owner["operator_receipt_pins"] = [e["pin"] for e in entries]
    elif fault == "wrong_pin_index":
        owner["operator_receipt_pins"] = owner["operator_receipt_pins"][::-1]
    with pytest.raises(ValueError):
        qualified_registration_pairs(owner)


@pytest.mark.parametrize("change", ["equal-size", "missing", "extra", "different-name"])
def test_current_public_input_map_binds_exactly_the_staged_source_contents(change):
    staged = {"neutral/source.tsv": b"one", "neutral/header.tsv": b"name"}
    case = {"input_sha256": {"source.tsv": sha(b"one"), "header.tsv": sha(b"name")}}
    current_members(case, staged)
    if change == "equal-size":
        staged["neutral/source.tsv"] = b"two"
    elif change == "missing":
        del case["input_sha256"]["source.tsv"]
    elif change == "extra":
        case["input_sha256"]["additional.tsv"] = sha(b"unused")
    else:
        staged["neutral/renamed.tsv"] = staged.pop("neutral/source.tsv")
    with pytest.raises(ValueError, match="input_sha256"):
        current_members(case, staged)


def test_independent_descriptors_cannot_collapse_or_use_boolean_byte_count():
    source = {"bytes": 1, "sha256": "a" * 64}
    runtime = {"bytes": 2, "sha256": "b" * 64}
    independent_pair(source, runtime)
    with pytest.raises(ValueError):
        independent_pair(source, source)
    with pytest.raises(ValueError):
        independent_pair(source, dict(runtime, bytes=True))


@pytest.mark.parametrize("mutation", ["original", "reissued", "public_hash", "native_clock", "delivery", "limits"])
def test_cross_reference_requires_historical_file_identity_clock_and_reader(mutation):
    raw = b"sample public export"
    source, runtime = {"sha256": "a"*64, "bytes": 4}, {"sha256": "b"*64, "bytes": 5}
    case = dict(original=3, status="recorded", source_artifact_readback=source, independent_runtime_readback=runtime,
                actual_source_delivery={"whole": False}, source_limits=["selected pages"],
                native_completion_utc="t4", root_accepted_utc="t5", saved_completion_utc="t3", scientific_start_utc="t1")
    owner = {"saved_utc": "t6"}
    locator = dict(original=3, reissued=False, status="recorded", delivered_public_final=dict(bytes=len(raw), sha256=sha(raw)),
                   locator_authentication=dict(bytes=10, sha256="c"*64), actual_source_delivery=case["actual_source_delivery"],
                   source_artifact_readback=source, runtime_readback=runtime, limits=case["source_limits"],
                   published_dates=dict(final_saved_utc="t6", native_terminal_utc="t4", root_accepted_utc="t5",
                                        saved_completion_utc="t3", scientific_start_utc="t1", exact_outer_exit_utc="UNKNOWN"))
    check_locator(locator, case, owner, raw)
    if mutation == "public_hash":
        locator["delivered_public_final"]["sha256"] = "d"*64
    elif mutation == "native_clock":
        locator["published_dates"]["native_terminal_utc"] = "t5"
    elif mutation == "delivery":
        locator["actual_source_delivery"] = {"whole": True}
    else:
        locator[mutation] = {"original": 3.0, "reissued": True, "limits": []}[mutation]
    with pytest.raises(ValueError):
        check_locator(locator, case, owner, raw)
