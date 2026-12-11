"""Check an inline public terminal, using synthetic roles and identifiers only."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from enroll_one_public_ordinary_20261211 import (  # noqa: E402
    indexed_terminal_completion,
    literal_detail_completion,
    revised_indexed_terminal,
)


def receipt(name):
    return dict(path=name, bytes=1, sha256=hashlib.sha256(name.encode()).hexdigest())


@pytest.fixture
def submission():
    t = "2020-01-01T10:00:00Z"
    row = dict(ordinal=3, row_sha256="1" * 64, occurrence_id="demo-occurrence")
    credits = dict.fromkeys(["scientific", "formal", "calibration", "production"], 0)
    item = dict(
        status="REGISTERED_SAVED_SOURCE_METADATA",
        uptake=receipt("DEMO-UPTAKE-01.json"),
        owner_readback=receipt("DEMO-OWNER-READBACK-01.json"),
    )
    artifacts = [item["uptake"], item["owner_readback"]]
    section = dict(
        owner="owner",
        status="ONE_REGISTRATIONS_AND_SAME_OWNER_READBACKS_COMPLETE",
        new_reviews_from_inventories=0,
        new_acquisitions=0,
        scheduler_mutation=False,
        coordinator_readback=receipt("DEMO-ROOT-ACCEPTANCE-01.json"),
        actual_registration_details=dict(
            task=9,
            visibility="PUBLIC",
            owner="owner",
            new_assessments=0,
            acquisitions=0,
            scheduler_mutation=False,
            assessor_input_changes=False,
            credits_added=credits,
            items={"item": item},
            artifacts=artifacts,
        ),
    )
    saved = (
        "ACCEPTANCE.json",
        "ASSESSMENT.json",
        "COMPLETION.json",
        "ISSUANCE.md",
        "NATIVE-FINAL.md",
        "READBACK.json",
        "REPORT.md",
        "events.jsonl",
    )
    case = dict(
        ordinal=3,
        physical_release_line=4,
        identity={k: row[k] for k in ("occurrence_id", "row_sha256")},
        scope_count=1,
        six_axis_count=6,
        required_detail_count=19,
        cumulative_totals="NOT_RECOMPUTED",
        status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_LIMITS",
        scientific_categories_and_reasoning=(
            "Remain in unchanged private case artifacts; not exported in this public return."
        ),
        scientific_approval=False,
        credits_added=dict(credits, quoted_words=0),
        source_contract=dict(
            categorical_axes=6,
            required_nonempty_details=19,
            allowed_categories_checked=True,
            saved_category_readback_matches=True,
            release_fields=30,
            saved_hash_links_verified=7,
        ),
        saved_schema_and_preservation=dict(
            six_allowed_axis_categories_and19_nonempty_named_details=True,
            category_values_exported=False,
            seven_saved_artifact_hash_entries_match=True,
            nine_expected_output_files_only=True,
            literal_saved_artifacts_match_original_write_calls=True,
        ),
        runtime_checks=dict(
            fresh_single_native_session_independently_bound=True,
            native_task_complete_count=1,
            turn_completed_count=1,
            turn_failed_count=0,
            root_outer_exit_code=0,
            exact_outer_exit_utc="UNKNOWN",
            original_truncation_observed=False,
            native_final_equals_runner_file=True,
            stderr_bytes=0,
            actual_command_results=2,
            command_exit_counts={"0": 2},
        ),
        outer=dict(
            exit_code=0, receipt_sha256="2" * 64, exact_process_exit_utc="UNKNOWN", recorded_utc=t
        ),
        actual_start_utc="2020-01-01T09:59:00Z",
        saved_completion_utc=t,
        native_completion_utc=t,
        actual_reader_extent=dict(
            preparation=dict(metadata_only=True, publication_or_genome_analysis=False),
            assessor=dict(
                abstract_characters_read=0,
                article_pages_read=0,
                tables_read=0,
                image_payloads=0,
                source_acquisitions=0,
                original_source_truncation=False,
                targeted_recovery_required=False,
                initial_source_aggregates_complete=True,
                independent_genome_analysis=False,
                pool_recomputed=False,
                staged_files_delivered_whole=2,
            ),
        ),
        source_input_preservation=dict(
            positive_files=2, all_current_pins_match=True, input_or_control_mutation=False
        ),
        runtime_independent=receipt("PUBLIC-TASK9-ACTUAL-TERMINAL-3-INDEPENDENT-01.json"),
        source_independent=receipt("PUBLIC-TASK9-SOURCE-ARTIFACT-COMPLETION-3-01.json"),
        output_pins={name: dict(bytes=1, sha256=receipt(name)["sha256"]) for name in saved},
    )
    case["output_pins"]["cli.stderr"] = dict(bytes=0, sha256=hashlib.sha256(b"").hexdigest())
    owner = dict(
        case=case,
        visibility="PUBLIC",
        task=9,
        recorded_utc=t,
        source321_registration=section,
        state="ORDINARY_CASE_COMPLETED_AND_ONE_OPERATOR_REGISTRATIONS_RECEIVED",
        root_acceptance_receipt=receipt("PUBLIC-TASK9-ROOT-ACCEPTANCE-3-01.json"),
        public_receipts={r["path"]: r for r in artifacts},
        preservation=dict(
            prior_cases_and_frozen_inputs_unchanged=True,
            additional_cases_or_comparators_assigned=0,
            global_accounting_rerun=False,
            formal_calibration_production_credits_added=0,
            new_quote_words=0,
            new_acquisitions=0,
        ),
    )
    return owner, row


def test_complete_inline_terminal(submission):
    owner, row = submission
    assert indexed_terminal_completion(owner, 9, row)["ordinary_evidence"]["ordinal"] == 3


@pytest.mark.parametrize("replacement", [None, "Categories enclosed."])
def test_inline_reasoning_must_be_withheld(submission, replacement):
    owner, row = submission
    case = owner["case"]
    del case["scientific_categories_and_reasoning"]
    if replacement is not None:
        case["scientific_categories_and_reasoning"] = replacement
    with pytest.raises(ValueError, match="scientific_categories_and_reasoning"):
        indexed_terminal_completion(owner, 9, row)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("case", "physical_release_line"), 4.0),
        (("case", "runtime_checks", "turn_completed_count"), True),
        (("case", "actual_reader_extent", "assessor", "article_pages_read"), 1),
        (
            ("case", "runtime_independent", "path"),
            "PUBLIC-TASK9-ACTUAL-TERMINAL-4-INDEPENDENT-01.json",
        ),
        (("case", "runtime_checks", "command_exit_counts"), {"1": 2}),
        (("case", "output_pins", "cli.stderr", "sha256"), "0" * 64),
        (("source321_registration", "actual_registration_details", "artifacts"), []),
    ],
)
def test_inconsistent_inline_terminal(submission, path, value):
    owner, row = submission
    obj = owner
    for component in path[:-1]:
        obj = obj[component]
    obj[path[-1]] = value
    with pytest.raises(ValueError):
        indexed_terminal_completion(owner, 9, row)


@pytest.fixture
def revision(submission):
    owner, row = submission
    case = owner["case"]
    for key in ("scope_count", "credits_added", "source_input_preservation"):
        case.pop(key)
    case.update(
        ordinary_assessments_completed_this_intake=1, formal_calibration_production_credit=0,
        status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_LIMITS",
        scientific_categories_and_reasoning="Retained in unchanged private case artifacts; not exported in this public return.",
        source_contract=dict(axes=6, required_nonempty_details=19, release_fields=30, categories_allowed=True),
        input_sha256={"input": "1" * 64}, control_sha256={"control": "2" * 64},
    )
    case["saved_schema_and_preservation"].update(
        all1_positive_inputs_and1_controls_unchanged=True, actual_axis_details_are_direct_named_fields=True)
    case["actual_reader_extent"] = {
        "assessor_limits": ["No article, abstract, publisher image, strain record or independent experiment was inspected."],
        "preparation": dict(whole_supplied_files=1, article_pages=0, abstract_characters=0, images=0,
                            source_enrichment=False, original_truncation_observed=False),
        "assessor": dict(whole_files_compared=1, source_groups=1, group_token_counts=[4],
                         numbered_source_text_matches_frozen_files=True, original_truncation_observed=False,
                         recovery_required=False, supplied_fragments_do_not_establish_full_upstream_reading=True,
                         first_source_call_utc=case["actual_start_utc"], first_source_result_utc=case["saved_completion_utc"]),
    }
    metadata = receipt("PUBLIC-TASK9-SOURCE-REGISTRATION-CONSOLIDATION-01.json")
    owner.update(revision=2, state="ONE_ORDINARY_CASE_COMPLETE_AND_SEPARATE_OPERATOR_REGISTRATIONS_COMPLETE",
                 public_receipt_correction=dict(scientific_artifacts_results_and_pins_changed=False,
                     prior_return_and_delivery_receipts_preserved=True, supersedes_sha256="3" * 64),
                 census224_registration=dict(new_originals=0, new_reviews=0), metadata_root_readback=metadata,
                 public_receipts=dict(source=case["source_independent"], runtime=case["runtime_independent"],
                                      metadata=metadata))
    owner["preservation"].update(prior_cases_frozen_inputs_and_assessor_depth_unchanged=True,
                                extra_cases_or_comparators=0, formal_calibration_production_credit=0,
                                source_maps_add_no_reviews=True, canonical_save=False)
    return owner, row


def test_revised_terminal(revision):
    owner, row = revision
    assert revised_indexed_terminal(owner, 9, row)["ordinary_evidence"]["ordinal"] == 3


@pytest.fixture
def separate(revision):
    owner, row = revision
    for name in ("revision", "public_receipt_correction", "census224_registration"):
        del owner[name]
    owner["source321_registrations"] = {
        key: {"receipts": [receipt(f"PUBLIC-TASK9-{key}-321-{role}-01.json")
                           for role in ("UPTAKE", "OWNER-READBACK")]}
        for key in ("FIRST", "SECOND")
    }
    owner["preservation"]["census_original_increment_from_source_inventories"] = 0
    extent = owner["case"]["actual_reader_extent"]
    prep, assessor = extent["preparation"], extent["assessor"]
    prep["original_scientific_source_truncation_observed"] = prep.pop("original_truncation_observed")
    assessor["original_group_bytes_match_frozen_files"] = assessor.pop("numbered_source_text_matches_frozen_files")
    assessor["supplied_files_do_not_establish_full_upstream_reading"] = assessor.pop(
        "supplied_fragments_do_not_establish_full_upstream_reading")
    assessor["group_bytes"] = [12]
    extent["assessor_limits"] = ["No publisher page, abstract transcription, index, paper body, image or linked "
                                 "catalogue was inspected by the assessor."]
    extent["M1"] = ("Complete publisher-rendered abstract reading is M1-attributed. Prep and assessor read only "
                    "supplied reading-report/concordance metadata, not abstract or article bytes.")
    return owner, row


def test_separate_registrations(separate):
    owner, row = separate
    result = revised_indexed_terminal(owner, 9, row, separate=True)
    assert result["actual_reader_extent"] == owner["case"]["actual_reader_extent"]
    assert result["ordinary_evidence"]["ordinal"] == 3


@pytest.fixture
def literal_label(separate):
    owner, row = separate
    case = owner["case"]
    owner["state"] = "ONE_ORDINARY_CASE_COMPLETE_AND_SEPARATE_SOURCE_REGISTRATION_COMPLETE"
    pair = owner.pop("source321_registrations")["FIRST"]["receipts"]
    owner["source321_registration"] = {"receipts": pair}
    owner["public_receipts"].update(metadata=pair[0], metadata_readback=pair[1])
    owner["preservation"].update(extra_cases=0, source_registration_adds_no_reviews=True, scientific_approval=False)
    case.update(status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_AND_PROCESS_LIMITS",
                source_disposition="BOUNDED_COMPLETED_SOURCE_ARTIFACT_CORRESPONDENCE_WITH_DISCLOSED_PROCESS_DEVIATION",
                literal_empty_detail="DEMO endpoint label is preserved empty with explanatory uncertainty;19 keys,18 nonempty values.",
                procedural_deviations=["Disclosed file metadata listing."],
                source_process_limits={"full_operational_compliance_claimed": False})
    del case["source_contract"]["required_nonempty_details"]
    case["source_contract"].update(required_detail_keys=19, nonempty_detail_values=18,
                                   literal_empty_label_preserved=True, required_keys_complete=True)
    saved = case["saved_schema_and_preservation"]
    del saved["six_allowed_axis_categories_and19_nonempty_named_details"]
    saved.update(six_allowed_axis_categories_and19_required_detail_keys=True,
                 eighteen_nonempty_details_and_one_literal_empty_source_label=True,
                 empty_label_has_explicit_surrounding_uncertainty_and_equal_source_field=True)
    diagnostic = {"bytes": 4, "sha256": hashlib.sha256(b"test").hexdigest()}
    case["output_pins"]["cli.stderr"] = dict(diagnostic)
    case["runtime_checks"]["stderr_bytes"] = 4
    source = case["actual_reader_extent"]
    control = {"diagnostic_stderr": diagnostic,
               "reading_attribution": {"M1": source["M1"], "assessor_limit": source["assessor_limits"][0]}}
    return owner, row, control


def test_literal_empty_label_and_diagnostic_are_retained(literal_label):
    owner, row, control = literal_label
    result = literal_detail_completion(owner, 9, row, control, "demo:123")
    assert result["ordinary_evidence"]["ordinal"] == 3
    assert result["source_contract"]["nonempty_detail_values"] == 18
    assert result["output_pins"]["cli.stderr"] == control["diagnostic_stderr"]


@pytest.mark.parametrize(("path", "value"), [
    (("case", "source_contract", "nonempty_detail_values"), 19),
    (("case", "source_contract", "required_nonempty_details"), 19),
    (("case", "source_contract", "nonempty_detail_values"), 18.0),
    (("case", "source_process_limits", "full_operational_compliance_claimed"), True),
    (("case", "actual_reader_extent", "assessor_limits"), ["Different source extent"]),
    (("case", "runtime_checks", "stderr_bytes"), 0),
    (("case", "output_pins", "cli.stderr", "sha256"), "0" * 64),
    (("case", "private_example_field"), "unexpected"),
    (("case", "literal_empty_detail"), "The missing label was inferred."),
    (("source321_registration", "receipts"), []),
])
def test_literal_label_qualified_completion(literal_label, path, value):
    owner, row, control = literal_label
    target = owner
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValueError):
        literal_detail_completion(owner, 9, row, control, "demo:123")


def test_literal_label_explanation_pinned_to_released_endpoint(literal_label):
    owner, row, control = literal_label
    with pytest.raises(ValueError, match="literal_empty_detail"):
        literal_detail_completion(owner, 9, row, control, "another:123")
    del owner["case"]["literal_empty_detail"]
    with pytest.raises(ValueError, match="literal_empty_detail"):
        literal_detail_completion(owner, 9, row, control, "demo:123")


def test_separate_registrations_cannot_reuse_paths(separate):
    owner, row = separate
    sections = owner["source321_registrations"]
    for a, b in zip(sections["FIRST"]["receipts"], sections["SECOND"]["receipts"], strict=True):
        b["path"] = a["path"]
        assert b["sha256"] != a["sha256"]
    with pytest.raises(ValueError, match="descriptor"):
        revised_indexed_terminal(owner, 9, row, separate=True)


def test_separate_registrations_require_attributed_reading(separate):
    owner, row = separate
    del owner["case"]["actual_reader_extent"]["M1"]
    with pytest.raises(ValueError, match="M1"):
        revised_indexed_terminal(owner, 9, row, separate=True)


@pytest.mark.parametrize(("path", "value"), [
    (("revision",), 2),
    (("preservation", "census_original_increment_from_source_inventories"), False),
    (("case", "actual_reader_extent", "assessor", "group_bytes"), [True]),
    (("case", "actual_reader_extent", "assessor_limits"), ["Unspecified"]),
    (("case", "actual_reader_extent", "M1"), "An operator read the full paper."),
    (("case", "actual_reader_extent", "preparation", "original_scientific_source_truncation_observed"), True),
    (("source321_registrations", "FIRST", "receipts", 0, "bytes"), 1.0),
    (("source321_registrations", "FIRST", "receipts", 1, "path"), "PUBLIC-TASK9-OTHER-321-OWNER-READBACK-01.json"),
])
def test_separate_reading_and_receipts(separate, path, value):
    owner, row = separate
    obj = owner
    for field in path[:-1]:
        obj = obj[field]
    obj[path[-1]] = value
    with pytest.raises(ValueError):
        revised_indexed_terminal(owner, 9, row, separate=True)


@pytest.mark.parametrize("replacement", [None, {}, {"bytes": False}, {"bytes": 0}, {"sha256": "bad"}, {"path": "wrong"}])
def test_both_admin_metadata_receipts_must_identify_an_artifact(revision, replacement):
    owner, row = revision
    descriptor = owner["metadata_root_readback"]
    changed = {**descriptor, **replacement} if replacement else replacement
    owner["metadata_root_readback"] = owner["public_receipts"]["metadata"] = changed
    with pytest.raises(ValueError, match="administrative readback receipt"):
        revised_indexed_terminal(owner, 9, row)


@pytest.mark.parametrize(("path", "value"), [
    (("public_receipt_correction", "scientific_artifacts_results_and_pins_changed"), True),
    (("case", "output_directory"), "unexpected"),
    (("case", "scientific_categories_and_reasoning"), "unexpected"),
    (("case", "actual_reader_extent", "assessor_limits"), []),
    (("case", "actual_reader_extent", "preparation", "article_pages"), False),
    (("case", "actual_reader_extent", "assessor", "whole_files_compared"), 1.0),
    (("case", "actual_reader_extent", "assessor", "group_token_counts"), [True]),
    (("census224_registration", "new_reviews"), 1),
    (("public_receipts", "runtime", "sha256"), "f" * 64),
])
def test_revised_terminal_rejects_inconsistent_evidence(revision, path, value):
    import copy

    owner, row = revision
    owner["public_receipts"] = copy.deepcopy(owner["public_receipts"])
    obj = owner
    for field in path[:-1]:
        obj = obj[field]
    obj[path[-1]] = value
    with pytest.raises(ValueError):
        revised_indexed_terminal(owner, 9, row)
