"""Enroll a qualified single completion or paired current and historical completions, EdgeMech #321.

2026-12-12. A pinned private contract identifies two public finals, the current
return's historical locator, September rows, neutral files and previous ledgers.
The saved current-case pilot must reproduce before updating the predecessor ledger.
"""
import argparse
import json
from pathlib import Path

from enroll_historical_public_group_20261211 import encoded
from enroll_one_public_ordinary_20261211 import public_readback, require_fields, utc, valid_digest
from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from extend_task110_physical_census_20261211 import HEADER
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import save_once
from review_coverage_by_source_20261211 import IDENTITY


def chronology(*values):
    times = list(map(utc, values))
    require(times == sorted(times), "Out-of-order terminal evidence")


def receipt(pin):
    require(valid_digest(pin["sha256"]) and type(pin["bytes"]) is int and pin["bytes"] > 0,
            "Malformed public receipt descriptor")


def independent_pair(source, runtime):
    receipt(source)
    receipt(runtime)
    require(source["sha256"] != runtime["sha256"], "Source and runtime share one receipt")


def check_locator(locator, case, owner, raw):
    """Tie an administrative redelivery to the historical file and its own case."""
    require_fields(locator["delivered_public_final"], bytes=len(raw), sha256=sha(raw))
    receipt(locator["locator_authentication"])
    require_fields(locator, original=case["original"], reissued=False, status=case["status"],
                   source_artifact_readback=case["source_artifact_readback"], runtime_readback=case["independent_runtime_readback"],
                   actual_source_delivery=case["actual_source_delivery"], limits=case["source_limits"])
    require_fields(locator["published_dates"], final_saved_utc=owner["saved_utc"], native_terminal_utc=case["native_completion_utc"],
                   root_accepted_utc=case["root_accepted_utc"], saved_completion_utc=case["saved_completion_utc"],
                   scientific_start_utc=case["scientific_start_utc"], exact_outer_exit_utc="UNKNOWN")


def current_members(case, files):
    require_fields(case, input_sha256={Path(name).name: sha(data) for name, data in files.items()})


CONDITIONAL_PROFILE = "conditional_single_165"
CONDITIONAL_RETURN = "6c55a01a241908f908994f959bc54dead6e852a799080e386e13fa92d3e0cc22"
COMPONENT_PROFILE = "component_single_166"
COMPONENT_RETURN = "09cf92f9f0ee52e1e434f92ed0e88a9f573512b3fc32b9ccd069177a6f6e1c57"
EDITOR_PROFILE = "editor_qualified_single_169"
EDITOR_RETURN = "5f31e90a7986fa368c3320a6187d72ffd9795002321b7116f8d97c7dafcee184"
EDITOR_INPUT_MANIFEST = "328e7b29f4161e06b6aea644d07dd28a5a4a234cfd494fd72264f6e820366bec"
BOUNDED_PROFILE = "bounded_full_readback_170"
BOUNDED_RETURN = "800fcd56136b9f96f064676fda25ee3d3aa6b5339954d3ce618053f096172a25"
BOUNDED_INPUT_MANIFEST = "75d543662a2111a6862ee6523291f22cc192fc366589a3fb47c0c9113d515422"
PROJECTION_PROFILE = "qualified_projection_171"
PROJECTION_RETURN = "9ca97bda1713c72ae3cd3fa29ddf232c61a5066dc033186d989e622af82a0984"
PROJECTION_MANIFEST = "9ae7a9e5b13edeee564cd39f40f98629103d0571818f40e8d48e47496b94162c"


def projection_readback(case, source):
    """Bind the corrected assessment digest to the one delivered native summary projection."""
    disposition = "BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_DISCLOSED_EDITOR_OPERATION"
    require_fields(case["independent_dispositions"], source=disposition, runtime=disposition)
    require_fields(case, nonempty_detail_count=19, literal_blank_detail_count=0,
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY", unqualified_operational_compliance_asserted=False)
    edit = case["operational_exception"]
    require_fields(edit, affected_json_pointer="/source_projection/native_summary/complete_line_sha256",
                   initial_digest_characters=80, final_digest_characters=64, final_digest=source["native_summary"]["complete_line_sha256"],
                   final_assessment_sha256=case["output_pins"]["ASSESSMENT.json"]["sha256"], only_one_json_field_changed=True,
                   scientific_axes_and_nineteen_detail_values_unchanged=True, three_interpretation_context_objects_unchanged=True,
                   input_or_control_mutation=False, final_persisted_projections_equal_sources=True, literal_only_no_editor_rule_satisfied=False)
    require(len(edit["initial_digest"]) == 80 and len(edit["final_digest"]) == 64
            and edit["initial_assessment_sha256"] != edit["final_assessment_sha256"], "Missing initial assessment mismatch")
    require_fields(case["source_contract"], raw_row_and_header_serializations_supplied=False, released_endpoint_rows_supplied=False,
                   producer_object_node_supplied=False, shared_values_equal=True)
    require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=True,
                   all_nineteen_detail_values_model_visible=True, complete_report_model_visible_equal_saved=True,
                   original_exclusive_literal_artifacts_unchanged=False, four_other_initial_literal_artifacts_unchanged=True)


def projection_registrations(owner):
    """Authenticate the three administrative uptakes and their separate owner readbacks."""
    entries = owner["operator_registrations"]
    require_fields(owner, census_enrollment_this_intake=False, live_scheduler_mutated=False, new_source_GET=False,
                   other_case_allocation=False, operator_receipt_pins=[entry["pin"] for entry in entries])
    names = ("DOI-CENSUS753-COVERAGE-321", "COMPENDIUM-BIBLIOGRAPHIC-PATHS-321", "DOI-CENSUS753-IDENTITY-224")
    require(len(entries) == 2 * len(names), "Different registration count")
    for i, name in enumerate(names):
        reg, check = entries[2*i:2*i+2]
        for entry, suffix in ((reg, "UPTAKE"), (check, "OWNER-READBACK")):
            named_receipt(entry["pin"], f"PUBLIC-TASK171-{name}-{suffix}-01.json")
            require_fields(entry["receipt"], task=171)
            public_readback(entry["receipt"], entry["pin"])
        record, readback = reg["receipt"], check["receipt"]
        if i < 2:
            require_fields(record, status="REGISTERED_BOUNDED_SAVED_METADATA")
            require_fields(readback, whole_byte_and_JSON_reopen="PASS")
            require_fields(readback["uptake"], basename=Path(reg["pin"]["path"]).name, bytes=reg["pin"]["bytes"], sha256=reg["pin"]["sha256"])
            chronology(record["registration_utc"], readback["uptake"]["whole_reopened_utc"], readback["readback_utc"], owner["recorded_utc"])
        else:
            require_fields(record, status="REGISTERED_DATED_COHORT_IDENTITY_CONTEXT_WITH_LIMITS")
            require_fields(readback, status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED", target=reg["pin"])
            chronology(record["registered_utc"], readback["read_utc"], owner["recorded_utc"])


def bounded_readback(case):
    """Distinguish a complete assessment readback from the limited underlying source."""
    require_fields(case, nonempty_detail_count=19, literal_blank_detail_count=0,
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY", unqualified_operational_compliance_asserted=True)
    require_fields(case["independent_dispositions"], source="PASS_PERSISTED_CONTRACT_AND_BOUNDED_SOURCE_CORRESPONDENCE",
                   runtime="PASS_ACTUAL_TERMINAL_PERSISTED_SIX_AXIS_CONTRACT_AND_FULL_SELF_READBACK")
    require_fields(case["source_operational_qualification"], failed_source_row_comparisons=0,
                   assessor_editor_operation_observed=False, five_initial_literal_artifacts_equal_final_bytes=True,
                   scientific_artifacts_modified_by_checker=False, checker_repair_or_rerating=False,
                   unqualified_operational_compliance=True)
    require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=True,
                   all_nineteen_detail_values_model_visible=True, complete_report_model_visible_equal_saved=True,
                   whole_readback_model_visible_json_equals_saved=True, whole_completion_model_visible_json_equals_saved=True,
                   original_exclusive_literal_artifacts_unchanged=True, native_final_links_completion_path=True,
                   native_final_has_completion_hash=False)
    extent = case["actual_reader_extent"]
    require_fields(extent["preparation"], abstract_text_read=False, article_body_read=False, original_source_truncation=False)
    require_fields(extent["assessor"], source_call_count=2, source_command_result_count=7,
                   numeric_exit_metadata_in_source_results=True, observed_source_truncation=False,
                   external_article_abstract_or_full_upstream_reads=False, source_GET=False)
    require(isinstance(extent.get("M1"), str) and "No chapter-page passage or strain-specific manual statement is attested." in extent["M1"],
            "Missing M1 chapter reading limit")
    require_fields(case["source_contract"], supplied_node_rows=2, relation_node_supplied=False,
                   producer_fields=17, release_fields=30, shared_producer_release_columns=17, shared_values_equal=True)


def bounded_registration(owner):
    """Authenticate the single separate administrative registration and its owner's readback."""
    entries = owner["operator_registrations"]
    require(len(entries) == 2, "Different administrative receipt count")
    require_fields(owner, state="SOLE_CASE_AND_ADDITIVE_SOURCE_REGISTRATION_COMPLETE_WITH_RECORDED_LIMITS",
                   census_enrollment_this_intake=False, live_scheduler_mutated=False, other_case_allocation=False,
                   new_source_GET=False, operator_receipt_pins=[e["pin"] for e in entries])
    reg, check = entries
    for entry, suffix in ((reg, "UPTAKE"), (check, "OWNER-READBACK")):
        named_receipt(entry["pin"], f"PUBLIC-TASK170-DATACITE7-ADDITIVE-PUBLICATION-321-{suffix}-01.json")
        require_fields(entry["receipt"], visibility="PUBLIC", task=170)
        public_readback(entry["receipt"], entry["pin"])
    record, readback = reg["receipt"], check["receipt"]
    require_fields(record, owner="incumbent source-accounting #321", status="REGISTERED_ADDITIVE_DATACITE_ROLE_AND_M1_PUBLICATION_METADATA",
                   recipient_acknowledgement="UNKNOWN")
    require_fields(record["actions"], new_scientific_credit=0, scientific_action=False, census_or_scheduling_mutation=False)
    require_fields(readback, owner="same incumbent #321", whole_byte_and_JSON_reopen="PASS")
    pin = reg["pin"]
    require_fields(readback["uptake"], basename=Path(pin["path"]).name, bytes=pin["bytes"], sha256=pin["sha256"])
    chronology(record["registration_utc"], readback["uptake"]["whole_reopened_utc"], readback["readback_utc"], owner["recorded_utc"])


def editor_readback(case):
    """Retain Task169's corrected initial outputs and qualified independent conclusions."""
    require_fields(case, nonempty_detail_count=19, literal_blank_detail_count=0,
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY", unqualified_operational_compliance_asserted=False)
    disposition = "BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_DISCLOSED_EDITOR_OPERATION"
    require_fields(case["independent_dispositions"], source=disposition, runtime=disposition)
    edit = case["operational_exception"]
    require_fields(edit, kind="FOUR_SED_IN_PLACE_SUBSTITUTIONS_AFTER_TWO_FAILED_COMPARISONS", command_count=4,
                   affected_artifact_basenames=["ASSESSMENT.json", "REPORT.md"], source_artifacts_modified=False,
                   exact_observed_substitutions_explain_final_bytes=True, scientific_axes_unchanged=True,
                   scientific_context_objects_unchanged=True, final_persisted_rows_equal_sources=True,
                   final_row_comparison_results_zero=10, unqualified_operational_compliance=False, waiver_or_repair_by_checker=False)
    for name in edit["affected_artifact_basenames"]:
        receipt(edit["initial_literal_pins"][name])
        require(edit["initial_literal_pins"][name]["sha256"] != case["output_pins"][name]["sha256"],
                "Initial and corrected artifact have identical digests")
    require_fields(case["source_operational_qualification"], failed_source_row_comparisons=2,
                   assessor_editor_operation_observed=True, editor_result_utc=edit["result_utc"],
                   source_row_comparison_results_exit_zero_after_correction=10, unqualified_operational_compliance=False)
    extent = case["actual_reader_extent"]
    require_fields(extent["preparation"], abstract_text_read=False, article_body_read=False)
    require_fields(extent["assessor"], source_GET=False, numeric_exit_metadata_in_source_results=False,
                   external_article_abstract_or_full_upstream_reads=False)
    require(isinstance(extent.get("M1"), str) and "M1 read Cibrario" in extent["M1"], "Missing M1-only paper attribution")
    require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=False,
                   eight_of_nine_assessment_top_level_values_model_visible_equal_saved=True,
                   unredisplayed_top_level_component="exact_tsv", all_nineteen_detail_values_model_visible=True,
                   original_exclusive_literal_artifacts_unchanged=False, native_final_links_completion_path=True,
                   native_final_has_completion_hash=False)
    chronology(extent["assessor"]["last_whole_source_result_utc"], edit["result_utc"], case["saved_completion_utc"])


def editor_registrations(owner):
    entries = owner["operator_registrations"]
    require_fields(owner, state="SOLE_CASE_AND_OPERATOR_DISPOSITIONS_COMPLETE_WITH_ATTRIBUTED_HOLDINGS_LIMITS",
                   live_scheduler_mutated=False, other_case_allocation=False, new_source_GET=False,
                   operator_receipt_pins=[entry["pin"] for entry in entries])
    require(len(entries) == len({e["pin"]["sha256"] for e in entries}) == 18, "Different administrative receipt count")
    for index in range(0, len(entries), 2):
        reg, check = entries[index:index + 2]
        record, readback = reg["receipt"], check["receipt"]
        visibility = "PUBLIC" if index < 12 else "PUBLIC_STATUS_ONLY"
        for entry in (reg, check):
            require_fields(entry["receipt"], task=169, visibility=visibility)
            public_readback(entry["receipt"], entry["pin"])
        if index < 12:
            require_fields(readback, scope=record["scope"], status=record["status"], whole_saved_bytes_and_JSON="PASS")
            pin = reg["pin"]
            require_fields(readback["uptake"], basename=Path(pin["path"]).name, bytes=pin["bytes"], sha256=pin["sha256"])
            observed = readback["readback_utc"]
        else:
            require_fields(readback, owner=record["owner"], status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED", target=reg["pin"])
            observed = readback["read_utc"]
        chronology(record["registered_utc"], observed, owner["recorded_utc"])


def conditional_slot(owner):
    """Check the one previously selected slot and the reported scope of both readers."""
    n = 16814951
    case = owner["case"]
    require_fields(owner, task=165, state="EXISTING_CONDITIONAL_SLOT_SOLE_ORIGINAL_COMPLETE",
                   operator_registration="NONE_REQUESTED_BY_THIS_DELIVERY", other_case_allocation=False,
                   new_source_GET=False)
    require_fields(owner["same_slot"], original=n, state="USED_ONCE_FOR_SELECTED_ORIGINAL", new_slot_created=False)
    require_fields(case, ordinal=n, nonempty_detail_count=19, literal_blank_detail_count=0,
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY")
    require_fields(case["independent_dispositions"], source="PASS_WITH_DISCLOSED_SELF_READBACK_LIMITS",
                   runtime="BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_SELECTED_SELF_READBACK_ONLY")
    require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=False,
                   whole_readback_model_visible_json_equals_saved=False, all_nineteen_detail_values_model_visible=True,
                   selected_readback_fields_model_visible_equal_saved=True,
                   whole_completion_model_visible_json_equals_saved=True, independent_post_terminal_whole_saved_reopens=True)
    require_fields(case["actual_reader_extent"]["assessor"], source_call_count=2, source_command_result_count=6,
                   numeric_exit_metadata_in_source_results=True, observed_source_truncation=False, source_GET=False)
    require_fields(case["source_contract"], publication_pmid=None, release_and_producer_publications="EMPTY",
                   publisher_abstract_text_supplied=False)


def component_readback(case):
    """Keep the saved assessment, component redisplays and preparation-only reading distinct."""
    require_fields(case, ordinal=7094954, nonempty_detail_count=19, literal_blank_detail_count=0,
                   unqualified_operational_compliance_asserted=False,
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY")
    require_fields(case["independent_dispositions"], source="PASS_WITH_DISCLOSED_NODE_SUMMARIES_AND_COMPONENT_READBACK",
                   runtime="PASS_ACTUAL_TERMINAL_PERSISTED_CONTRACT_AND_COMPLETE_COMPONENT_READBACK")
    require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=False,
                   all_eight_assessment_top_level_values_model_visible_equal_saved=True,
                   all_nineteen_detail_values_model_visible=True, complete_report_model_visible_equal_saved=True,
                   whole_readback_model_visible_json_equals_saved=True, whole_completion_model_visible_json_equals_saved=True,
                   native_final_links_completion_path=False, native_final_has_completion_hash=True)
    require_fields(case["actual_reader_extent"]["assessor"], source_call_count=5, source_command_result_count=13,
                   numeric_exit_metadata_in_source_results=True, observed_source_truncation=False, source_GET=False)
    require_fields(case["operator_only_cached_paper_access"], reader="preparation-worker-01", physical_page_read=2,
                   printed_page=1483, context_line_count=20, text_layer_only=True, rendered_view=False,
                   whole_article_read=False, not_in_assessor_inputs=True, no_reading_depth_transfer=True)


def current_case(owner, row, files, registrations, *, qualified_single=False, conditional=False,
                 component=False, editor=False, bounded=False, projected=False):
    n = row["ordinal"]
    count, size = len(files), sum(map(len, files.values()))
    require_fields(owner, visibility="PUBLIC", new_scientific_originals_completed=1, new_formal_credit=0)
    if not (editor or bounded or projected):
        require_fields(owner, new_census_or_scheduler_mutation=False)
    if projected:
        projection_registrations(owner)
    elif bounded:
        bounded_registration(owner)
    elif editor:
        editor_registrations(owner)
    elif conditional:
        require(type(registrations) is int and registrations == 0 and "operator_registrations" not in owner,
                "Unexpected operator registrations")
        conditional_slot(owner)
    else:
        require_fields(owner, state="SOLE_CASE_AND_SOURCE_OPERATOR_REGISTRATIONS_COMPLETE")
        require(len(owner["operator_registrations"]) == registrations, "Different registration count")
        for item in owner["operator_registrations"]:
            require_fields(item["receipt"], visibility="PUBLIC", task=owner["task"])
            public_readback(item["receipt"], item["pin"])
    case = owner["case"]
    current_members(case, files)
    require_fields(case, ordinal=n, physical_release_line=n+1, ordinary_assessments_completed_this_intake=1,
                   scientific_categories_and_reasoning="PRIVATE_NOT_EXPORTED", six_axis_count=6, required_detail_count=19,
                   formal_calibration_production_credit=0,
                   status=("ORDINARY_SIX_AXIS_COMPLETED_WITH_DISCLOSED_OPERATIONAL_EXCEPTION" if editor or projected
                           else "ORDINARY_SIX_AXIS_COMPLETED_WITH_INDEPENDENT_SOURCE_AND_RUNTIME_READBACKS"))
    require_fields(case["identity"], occurrence_id=row["occurrence_id"], release_row_sha256=row["row_sha256"])
    independent_pair(case["source_independent"], case["runtime_independent"])
    for pin in case["output_pins"].values():
        receipt(pin)
    ev = case["ordinary_evidence"]
    require_fields(ev, ordinal=n, native_completion_utc=case["native_completion_utc"],
                   independent_source_artifact_sha256=case["source_independent"]["sha256"],
                   independent_native_linkage_sha256=case["runtime_independent"]["sha256"],
                   assessment_sha256=case["output_pins"]["ASSESSMENT.json"]["sha256"],
                   native_final_sha256=case["output_pins"]["NATIVE-FINAL.md"]["sha256"],
                   process="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_LIMITS",
                   source_extent=case["actual_reader_extent"])
    require_fields(case["source_contract"], allowed_positive_files=count, bytes=size)
    reader = case["actual_reader_extent"]
    require_fields(reader["preparation"], whole_files=count, source_bytes=size, all_exact=True)
    require_fields(reader["assessor"], files_read_in_full=count, total_original_bytes=size,
                   all_whole_deliveries_equal_frozen_bytes=True, external_article_abstract_or_full_upstream_reads=False)
    require_fields(case["outer"], exit_code=0, exact_process_exit_utc="UNKNOWN")
    require_fields(case["self_readback"], native_final_matches_saved=True, seven_saved_hash_links_verified=True)
    if projected:
        projection_readback(case, json.loads(files["SOURCE.json"]))
    elif bounded:
        bounded_readback(case)
    elif editor:
        editor_readback(case)
    elif qualified_single:
        qualified_single_evidence(owner)
    elif component:
        component_readback(case)
    elif not conditional:
        require_fields(case["self_readback"], raw_string_exit_code_metadata_not_returned=True, compact_exit_codes_all_zero=True)
    chronology(case["preparation_start_utc"], case["reservation_utc"], case["ready_utc"], case["preparation_terminal_utc"],
               case["actual_start_utc"], reader["assessor"]["first_whole_source_result_utc"],
               reader["assessor"]["last_whole_source_result_utc"], case["saved_completion_utc"],
               case["native_completion_utc"], case["outer"]["recorded_utc"], owner["recorded_utc"])


def qualified_single_evidence(owner):
    """Validate the public qualification and its three separate administrative receipt pairs."""
    case = owner["case"]
    require_fields(owner, task=164, new_source_GET=False)
    require_fields(case, ordinal=649141, nonempty_detail_count=18, literal_blank_detail_count=1,
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY")
    require_fields(case["independent_dispositions"], source="BOUNDED_OPERATIONAL_EXCEPTION",
                   runtime="BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_DISCLOSED_EDITOR_OPERATION")
    qualified_case_receipts(case)
    require_fields(case["self_readback"], raw_exit_metadata_not_returned=True,
                   whole_assessment_model_visible_json_equals_saved=True,
                   whole_report_model_visible_bytes_equal_saved=True, source_truncation_observed=False,
                   all_nineteen_detail_values_model_visible=True,
                   native_final_links_completion_path=False, native_final_has_completion_hash=False)
    require_fields(case["actual_reader_extent"]["assessor"], source_call_count=3, source_command_result_count=9,
                   numeric_exit_metadata_in_source_results=False, observed_source_truncation=False, source_GET=False)
    require_fields(case["source_contract"], field_publication_links=0, complete_supplied_summary_projection=True,
                   complete_species_record_or_individual_observations_supplied=False)
    qualified_registration_pairs(owner)


CASE_RECEIPT_NAMES = {
    "caller_admission": "PACKET-CALLER-649141-ADMISSION-INDEPENDENT",
    "preparation_independent": "PREPARATION-TERMINAL-INDEPENDENT",
    "startup_independent": "ACTUAL-STARTUP-649141-INDEPENDENT",
    "source_independent": "SOURCE-ARTIFACT-COMPLETION-649141",
    "runtime_independent": "ACTUAL-TERMINAL-649141-INDEPENDENT",
}

REGISTRATION_IDENTITIES = (
    ("BASELINE-INDEX", "02", "baseline", "REGISTERED_SAVED_POPULATION_AND_ROLE_TABLES"),
    ("ROSTER-OVERLAP", "01", "overlap", "REGISTERED_DATED_SAVED_OVERLAP_WITH_TRANSITIVE_LIMIT"),
    ("RECORD-CITATION-OVERLAY", "01", "overlay", "REGISTERED_SAVED_CONTEXTUAL_OVERLAY"),
)


def named_receipt(pin, basename):
    receipt(pin)
    require(isinstance(pin.get("path"), str) and Path(pin["path"]).name == basename,
            f"Different public receipt identity: {basename}")


def qualified_case_receipts(case):
    for role, label in CASE_RECEIPT_NAMES.items():
        named_receipt(case[role], f"PUBLIC-TASK164-{label}-01.json")
    require(len({case[role]["sha256"] for role in CASE_RECEIPT_NAMES}) == len(CASE_RECEIPT_NAMES),
            "The five independent roles require distinct receipts")


def qualified_registration_pairs(owner):
    entries = owner["operator_registrations"]
    require(len(entries) == len({e["pin"]["sha256"] for e in entries}) == 6, "Different registration pairs")
    require_fields(owner, operator_receipt_pins=[e["pin"] for e in entries])
    for reg, check, identity in zip(entries[::2], entries[1::2], REGISTRATION_IDENTITIES, strict=True):
        series, version, scope, status = identity
        prefix = f"PUBLIC-TASK164-MICROBEDECODER-{series}-321"
        name = f"{prefix}-UPTAKE-{version}.json"
        named_receipt(reg["pin"], name)
        named_receipt(check["pin"], f"{prefix}-OWNER-READBACK-{version}.json")
        registration, readback = reg["receipt"], check["receipt"]
        require_fields(registration, status=status, owner="incumbent source-accounting #321")
        require_fields(registration["manifest"], scope=scope, file="HANDOFF.sha256")
        require_fields(registration["increments"], scientific_assessments=0, scientific_credit=0, census=0,
                       live_scheduler_edits=0, new_acquisition=0)
        require_fields(readback, status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED", owner="same incumbent #321",
                       whole_bytes_and_JSON_reopened=True, independent_review=False, limits_preserved=True)
        pin = reg["pin"]
        require_fields(readback["target"], file=name, bytes=pin["bytes"], sha256=pin["sha256"])
        opened = registration["actual_opened_utc"]
        chronology(opened["first"], opened["last"], registration["registration_utc"],
                   readback["readback_utc"], owner["recorded_utc"])


def historical_case(owner, locator, row, count, size, raw):
    n = row["ordinal"]
    require_fields(owner, visibility="PUBLIC_STATUS_ONLY", exact_new_scientific_originals=[n])
    c = owner["case"]
    require_fields(c, original=n, physical_line=n+1, row_sha256=row["row_sha256"], scientific_terminal="COMPLETE",
                   status="ACCEPTED_ORDINARY_SIX_AXIS_COMPLETION_WITH_SOURCE_LIMITS", ordinary_original_delta=1,
                   formal_credit_delta=0, production_credit_delta=0, scientific_verdict_categories_or_prose_exported=False,
                   outer_exit_code=0, exact_outer_exit_utc="UNKNOWN")
    require_fields(c["six_axis_contract"], axes=6, required_details=19, all_required_detail_keys_present=True,
                   reasons_evidence_and_uncertainty_present=True)
    independent_pair(c["source_artifact_readback"], c["independent_runtime_readback"])
    receipt(c["root_acceptance_pin"])
    check_locator(locator, c, owner, raw)
    d = c["actual_source_delivery"]
    require_fields(d, text_originals_delivered_whole=count, exact_group_bytes_compared=True, rendered_page_read=False,
                   full_text_of_selected_pages_delivered=True, whole_paper_read=False)
    require(all(type(v) is int and v > 0 for v in d["group_bytes"]) and sum(d["group_bytes"]) == size,
            "Different source groups")
    clocks = c["native_clocks"]
    require_fields(clocks, native_task_started_utc=c["scientific_start_utc"], native_task_complete=c["native_completion_utc"],
                   saved_completion=c["saved_completion_utc"], first_scientific_source_result_utc=d["first_source_result_utc"],
                   paper_result_utc=d["paper_result_utc"], exact_outer_process_exit_utc="UNKNOWN")
    chronology(c["reservation_utc"], c["scientific_start_utc"], clocks["actual_prompt_utc"], clocks["acceptance_save_call_utc"],
               clocks["acceptance_saved_result_utc"], clocks["acceptance_reopen_result_utc"], d["first_source_result_utc"],
               d["paper_result_utc"], c["saved_completion_utc"], c["native_completion_utc"], clocks["root_outer_receipt_recorded"],
               c["root_accepted_utc"], owner["saved_utc"])


def inspect_case(out, spec, row, *, mixed=False, projected=False):
    n = spec["ordinal"]
    require_fields(row, ordinal=n, eligible=True, already_observed=False, frozen_overlap=False, historical_overlap=False)
    header = pinned(out / "workflow/release-header.tsv", HEADER)
    raw = pinned(out / f"workflow/release-{n}.tsv", row["row_sha256"])
    fields = dict(zip(header.rstrip(b"\n").split(b"\t"), raw.rstrip(b"\n").split(b"\t"), strict=True))
    base = Path(spec["neutral"])
    files = {}
    manifest_name, section = ("HANDOFF.sha256", "case") if mixed else ("NEUTRAL.sha256", "neutral")
    if projected:
        manifest_name, section = "SHA256SUMS", "."
    for line in pinned(base / manifest_name, spec["manifest"]).decode().splitlines():
        digest, path = line.split("  ")
        member = Path(path)
        if mixed and member.parent == Path("operator") and member.as_posix() == path:
            continue
        require(member.parent == Path(section) and member.as_posix() == path and path not in files,
                "Unexpected neutral member")
        files[path] = pinned(base / path, digest)
    if projected:
        source = json.loads(files["SOURCE.json"])
        release = {key.decode(): value.decode() for key, value in fields.items()}
        require_fields(source, ordinal=n, occurrence_id=row["occurrence_id"], release_line=n+1,
                       released_row_sha256=row["row_sha256"], release_fields=release)
        producer = source["producer"]
        columns = pinned(out / "operator/producer-header.tsv", "56733d5b3b6760257e2c03b67207206cb5355461150ce7cbb90762d6e19f5ace")
        data = pinned(out / "operator/producer-3407922.tsv", producer["sha256"])
        values = dict(zip(columns.decode().rstrip("\n").split("\t"), data.decode().rstrip("\n").split("\t"), strict=True))
        require_fields(producer, physical_line=3407922, fields=values)
        require(len(values) == 11 and all(release[k] == v for k, v in values.items()), "Different shared release fields")
    else:
        h = spec["separate_header"]
        require((files[h] == header and files[spec["release"]] == raw) if h else files[spec["release"]] == header + raw,
                "Neutral row differs from the physical release")
    owner_raw = pinned(Path(spec["file"]), spec["sha256"])
    require(len(owner_raw) == spec["size"], "Different public return size")
    owner = json.loads(owner_raw)
    require_fields(owner, task=spec["task"])
    facts = {"physical_identity": {key: row[key] for key in IDENTITY},
             "primary_knowledge_source": fields[b"primary_knowledge_source"].decode(),
             "predicate": fields[b"predicate"].decode(), "native_task": owner["task"],
             "public_final_sha256": sha(owner_raw), "public_case": owner["case"]}
    facts["mixed_input_manifest_sha256" if mixed else "neutral_manifest_sha256"] = spec["manifest"]
    return owner, owner_raw, facts, files, raw


def enroll(opts):
    out = opts.out
    config_bytes = pinned(opts.contract, opts.contract_sha256)
    config = json.loads(config_bytes)
    pilot_bytes = pinned(out / "physical-pilot.json", config["pilot"])
    pilot, = json.loads(pilot_bytes)["rows"]
    now = config["current"]
    profile = config.get("profile")
    editor = profile == EDITOR_PROFILE
    bounded = profile == BOUNDED_PROFILE
    projected = profile == PROJECTION_PROFILE
    single = projected or bounded or editor or profile in ("qualified_single_164", CONDITIONAL_PROFILE, COMPONENT_PROFILE)
    if projected or now["task"] == 171:
        require_fields(config, profile=PROJECTION_PROFILE, registrations=6, exact=774, authored=283,
                       prior_sha256="588bdb97d99d96efb2fa47ebc72b9aed994666cc4926b7bc1664abd296268811",
                       pilot="8be5c1f1e58cd8cb5bbfb83ce2f12920246adf8e701a98e890ef47318c02aa98")
        require_fields(now, task=171, ordinal=14595914, sha256=PROJECTION_RETURN, manifest=PROJECTION_MANIFEST)
    if bounded or now["task"] == 170:
        require_fields(config, profile=BOUNDED_PROFILE, registrations=2, exact=773, authored=282)
        require_fields(now, task=170, ordinal=7887564, sha256=BOUNDED_RETURN, manifest=BOUNDED_INPUT_MANIFEST)
    if editor or now["task"] == 169:
        require_fields(config, profile=EDITOR_PROFILE, registrations=18, exact=772, authored=281)
        require_fields(now, task=169, ordinal=295269, sha256=EDITOR_RETURN, manifest=EDITOR_INPUT_MANIFEST)
    if profile == CONDITIONAL_PROFILE:
        require_fields(now, task=165, ordinal=16814951, sha256=CONDITIONAL_RETURN)
    if profile == COMPONENT_PROFILE or now["task"] == 166:
        require_fields(config, profile=COMPONENT_PROFILE, registrations=10)
        require_fields(now, task=166, ordinal=7094954, sha256=COMPONENT_RETURN)
    if single:
        require(not {"historical", "pair", "locator"}.intersection(config), "Unexpected historical companion")
    else:
        old = config["historical"]
    owner, current_bytes, facts, members, current_row = inspect_case(out, now, pilot, mixed=editor or bounded, projected=projected)
    if profile == COMPONENT_PROFILE:
        require_fields(owner, new_source_GET=False, other_case_allocation=False,
                       operator_receipt_pins=[entry["pin"] for entry in owner["operator_registrations"]])
    if profile == CONDITIONAL_PROFILE:
        acceptance = owner["file_acceptance"]
        require_fields(acceptance["neutral_manifest"], sha256=now["manifest"])
        require_fields(acceptance, verified_members=len(members), verified_bytes=sum(map(len, members.values())))
    current_case(owner, pilot, members, config["registrations"], qualified_single=profile == "qualified_single_164",
                 conditional=profile == CONDITIONAL_PROFILE, component=profile == COMPONENT_PROFILE, editor=editor, bounded=bounded,
                 projected=projected)
    control = encoded(facts)
    path = out / "enrollment-pilot.json"
    if opts.phase == "pilot":
        save_once(path, control)
        private_readback(path, control)
        print(sha(control))
        return
    require(pinned(path, opts.pilot_sha256) == control, "Different saved enrollment pilot")
    base = Path(config["prior"])
    prior_seal = pinned(base / "HANDOFF.sha256", config["prior_sha256"])
    pins = {name: token for token, name in (line.split("  ") for line in prior_seal.decode().splitlines())}
    files = {"handoff/enrollment-contract.json": config_bytes, "predecessor/HANDOFF.sha256": prior_seal,
             "physical-pilot.json": pilot_bytes, "enrollment-pilot.json": control,
             f"handoff/PUBLIC-TASK{now['task']}-RETURN.json": current_bytes, f"release-{now['ordinal']}.tsv": current_row}
    if projected:
        source = json.loads(members["SOURCE.json"])
        files["operator/SOURCE.json"] = members["SOURCE.json"]
        files["operator/assessor-inputs.sha256"] = pinned(Path(now["neutral"]) / "SHA256SUMS", PROJECTION_MANIFEST)
        files["operator/release-header.tsv"] = pinned(out / "workflow/release-header.tsv", HEADER)
        for name, digest in (("producer-header.tsv", "56733d5b3b6760257e2c03b67207206cb5355461150ce7cbb90762d6e19f5ace"),
                             ("producer-3407922.tsv", source["producer"]["sha256"])):
            files[f"operator/{name}"] = pinned(out / "operator" / name, digest)
    rows = [pilot]
    by_original = {str(now["ordinal"]): facts}
    if not single:
        both_bytes = pinned(out / "physical-two.json", config["pair"])
        rows = json.loads(both_bytes)["rows"]
        require(len(rows) == 2 and [r for r in rows if r["ordinal"] == now["ordinal"]] == [pilot]
                and old["ordinal"] != now["ordinal"], "Different two-case pilot or group")
        other, = [r for r in rows if r["ordinal"] == old["ordinal"]]
        prior_owner, prior_bytes, other_facts, old_members, old_row = inspect_case(out, old, other)
        historical_case(prior_owner, owner[config["locator"]], other, len(old_members),
                        sum(map(len, old_members.values())), prior_bytes)
        files.update({"physical-two.json": both_bytes, f"handoff/PUBLIC-TASK{old['task']}-RETURN.json": prior_bytes,
                      f"release-{old['ordinal']}.tsv": old_row})
        by_original[str(old["ordinal"])] = other_facts
    files["handoff/public-source-runtime.json"] = encoded({"by_original": by_original})
    added_path = "handoff/added-one.tsv" if single else "handoff/added-two.tsv"
    files[added_path] = "".join("\t".join([*(str(r[k]) for k in IDENTITY), by_original[str(r["ordinal"])]["primary_knowledge_source"]])
                                            + "\n" for r in rows).encode()
    for name, role in (("exact", b"authored"), ("authored", None)):
        total = config[name]
        filename = f"{name}-{total}.tsv"
        previous = pinned(base / "handoff" / filename, pins["handoff/" + filename])
        files["predecessor/" + filename] = previous
        result = previous
        for i, row in enumerate(rows):
            result = insert_original(result, row, total+i, role)
        require(b"".join(line for line in result.splitlines(keepends=True)
                         if line.split(b"\t", 1)[0].decode() not in by_original) == previous,
                "Prior ledger did not restore byte-for-byte")
        files[f"handoff/{name}-{total+len(rows)}.tsv"] = result
    check_authored_projection(files[f"predecessor/exact-{config['exact']}.tsv"], files[f"predecessor/authored-{config['authored']}.tsv"])
    check_authored_projection(files[f"handoff/exact-{config['exact']+len(rows)}.tsv"],
                              files[f"handoff/authored-{config['authored']+len(rows)}.tsv"])
    files["handoff/READBACK.md"] = pinned(opts.note, opts.note_sha256)
    save_packet(out, files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for name in ("contract", "out", "note"):
        cli.add_argument("--"+name, type=Path, required=name != "note")
    cli.add_argument("--contract-sha256", required=True)
    cli.add_argument("--pilot-sha256")
    cli.add_argument("--note-sha256")
    arguments = cli.parse_args()
    if arguments.phase == "full":
        require(arguments.note and valid_digest(arguments.note_sha256) and valid_digest(arguments.pilot_sha256),
                "Provide pinned note and completed control")
    enroll(arguments)
