"""Check a qualified public source/runtime return and extend the dated census, #224, 2026-12-12.

Inputs are the pinned private profile, original PUBLIC JSON, neutral source seal, fresh
physical check and predecessor. Reopen the saved pilot before writing the full census.
"""

import argparse
import json
from pathlib import Path

from enroll_bounded_public_metadata_20261212 import check_runtime_inputs
from enroll_madin_public_projection_20261212 import manifest_members, publish_enrollment
from enroll_one_public_ordinary_20261211 import public_readback, require_fields, utc, valid_digest
from nonblind_six_axis_coverage_20261209 import pinned, require, sha

QUALIFIED = "BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_DISCLOSED_SOURCE_OMISSION"
SCOPES = ("journal", "portable", "coverage", "comparison", "worklist", "primary", "historical")
NEUTRAL = {
    "neutral/" + name
    for name in (
        "NATIVE-FIELD.json",
        "NODES.tsv",
        "PRODUCER-HEADER.tsv",
        "PRODUCER.tsv",
        "RECORD-BIBLIOGRAPHY.json",
        "RELEASE-HEADER.tsv",
        "RELEASE.tsv",
        "SOURCE-LOCATORS.md",
    )
}
OUTPUTS = {
    "ACCEPTANCE.json",
    "ASSESSMENT.json",
    "REPORT.md",
    "READBACK.json",
    "COMPLETION.json",
    "ISSUANCE.md",
    "NATIVE-FINAL.md",
    "events.jsonl",
    "cli.stderr",
}


def census_alias(manifests, census_manifest):
    require(
        len({m["sha256"] for m in manifests.values()}) == len(SCOPES), "Repeated source manifest"
    )
    primary = manifests["primary"]
    require_fields(
        census_manifest, sha256=primary["sha256"], members_verified=primary["sealed_members"]
    )


def registrations(owner):
    regs = owner["operator_registrations"]
    require_fields(
        owner,
        operator_scopes_by_owner={"224": 1, "321": len(SCOPES)},
        operator_receipt_pins=[r["pin"] for r in regs],
    )
    require(len(regs) == 2 * (len(SCOPES) + 1), "Unexpected administrative count")
    require(len({r["pin"]["path"] for r in regs}) == len(regs), "Repeated registration path")
    manifests = {}
    for item in regs:
        public_readback(item["receipt"], item["pin"])
        require_fields(item["receipt"], task=owner["task"])
    for scope, saved, read in zip(SCOPES, regs[:-2:2], regs[1:-2:2], strict=True):
        reg, back = saved["receipt"], read["receipt"]
        require_fields(
            reg,
            scope=scope,
            visibility="PUBLIC",
            owner="incumbent #321 source-accounting",
            status="REGISTERED_SAVED_METADATA_WITH_EXPLICIT_LIMITS",
        )
        require_fields(
            reg["credits"],
            new_scientific_assessments=0,
            formal_review_credit=0,
            census_enrollment_by_this_owner=0,
            new_direct_field_bindings=0,
        )
        digest = reg["input_manifest"]["sha256"]
        require(valid_digest(digest), "Invalid source manifest digest")
        require_fields(reg["input_manifest"], sealed_members=reg["counts"]["members"])
        require(
            type(reg["counts"]["members"]) is int and reg["counts"]["members"] > 0,
            "Empty source manifest",
        )
        manifests[scope] = reg["input_manifest"]
        require_fields(
            back,
            scope=scope,
            visibility="PUBLIC",
            owner="same " + reg["owner"],
            status=reg["status"],
            counts=reg["counts"],
            source_manifest_sha256=digest,
            whole_saved_bytes_reopened=True,
            json_value_equal=True,
            uptake={**saved["pin"], "path": Path(saved["pin"]["path"]).name},
        )
        require(
            utc(reg["registered_utc"]) <= utc(back["readback_utc"]) <= utc(owner["recorded_utc"]),
            "Source registration/readback clocks differ",
        )
    saved, read = regs[-2:]
    reg, back = saved["receipt"], read["receipt"]
    require_fields(
        reg,
        visibility="PUBLIC_STATUS_ONLY",
        owner="Original coordinator acting in incumbent #224/census lane",
        status="REGISTERED_FINITE764_CENSUS_IDENTITY_NO_INCREMENT",
    )
    require_fields(
        reg["increments"],
        census_enrollment=0,
        new_scientific_assessments=0,
        formal_credit=0,
        live_scheduling_changes=0,
        source_acquisition=0,
    )
    require_fields(
        back,
        visibility=reg["visibility"],
        owner=reg["owner"],
        status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED",
        target=saved["pin"],
    )
    require(
        utc(reg["registered_utc"]) <= utc(back["read_utc"]) <= utc(owner["recorded_utc"]),
        "Census registration/readback clocks differ",
    )
    census_alias(manifests, reg["manifest"])
    require_fields(owner, operator_packet_count=len(manifests))
    counts = regs[2 * SCOPES.index("coverage")]["receipt"]["counts"]
    require_fields(
        owner["dated_operator_snapshot"],
        new_case_included=False,
        census=counts["documented_originals_dated"],
        authored=counts["authored_originals_dated"],
        direct_originals=counts["direct_originals"],
        direct_bindings=counts["direct_bindings"],
        literal_keys=counts["direct_literal_keys"],
        indexed_works=counts["direct_works"],
    )
    require_fields(
        reg["counts"],
        census=counts["documented_originals_dated"],
        authored=counts["authored_originals_dated"],
    )


def named_pins(case, source):
    ordinal = case["original"]
    controls = {"INPUTS.sha256", f"REGISTRATION-{ordinal}-01.json", f"TASK-{ordinal}-01.md"}
    require(
        set(case["artifact_pins"]) == OUTPUTS and set(case["control_sha256"]) == controls,
        "Incomplete artifact or control names",
    )
    for pin in [*case["artifact_pins"].values(), *source["control_pins"]]:
        require(
            type(pin["bytes"]) is int and pin["bytes"] > 0 and valid_digest(pin["sha256"]),
            "Invalid named evidence digest or size",
        )


def initial_phases(evidence, case, digests, total):
    require(
        len({item["pin"]["path"] for item in evidence}) == 5
        and len({item["pin"]["sha256"] for item in evidence}) == 5,
        "Duplicate public phase receipt",
    )
    prep, admission, startup, _, runtime = (e["receipt"] for e in evidence)
    require_fields(
        prep,
        disposition="PASS_ACTUAL_PREPARATION_TERMINAL_AND_EXACT_EIGHT_INPUT_BOUNDARY",
        owner="existing independent179",
        classification="PUBLIC_STATUS_ONLY",
        scientific_completion_increment=0,
        input_sha256=digests,
        control_sha256=case["control_sha256"],
    )
    require_fields(
        admission,
        disposition="PASS_EXACT_INDIVIDUAL_PACKET_CALLER_AND_QUALIFIED_NATIVE_BOUNDARY",
        owner=runtime["owner"],
        classification="PUBLIC_STATUS_ONLY",
        scientific_completion_increment=0,
        input_hashes=digests,
        control_hashes=case["control_sha256"],
    )
    require_fields(
        startup,
        disposition="PASS_ACTUAL_STARTUP_ACCEPTANCE_REOPEN_BEFORE_SOURCE_CONTENT",
        classification="PUBLIC_STATUS_ONLY",
        owner=runtime["owner"],
        scientific_terminal_claimed=False,
    )
    acceptance = case["artifact_pins"]["ACCEPTANCE.json"]
    require_fields(
        startup["acceptance"],
        sha256=acceptance["sha256"],
        bytes=acceptance["bytes"],
        parsed_and_hashed_reopen_before_source_content=True,
    )
    require_fields(runtime, acceptance_reopen_before_source_content=True)
    chrono = startup["chronology"]
    require_fields(
        chrono,
        native_task_started_utc=case["native_start_utc"],
        source_results_utc=runtime["chronology"]["source_results_utc"],
    )
    require_fields(runtime["chronology"], **chrono)
    require(
        utc(chrono["acceptance_reopen_result_utc"]) <= utc(chrono["first_source_content_call_utc"]),
        "Source access predates startup acceptance",
    )
    delivery = startup["source_delivery"]
    require_fields(
        delivery,
        whole_file_count=len(digests),
        positive_bytes=total,
        all_original_results_exact=True,
        truncation_observed=False,
        original_source_calls=case["reading_extent"]["assessor"]["source_call_count"],
        original_source_result_segments=case["reading_extent"]["assessor"][
            "source_command_result_count"
        ],
    )
    require(
        sorted((r["name"], r["sha256"]) for r in delivery["files"]) == sorted(digests.items()),
        "Startup neutral roster differs",
    )


def terminal(case, source, runtime):
    named_pins(case, source)
    require_fields(
        case,
        status="ORDINARY_COMPLETION_WITH_RECORDED_SOURCE_AND_RUNTIME_LIMITS",
        source_disposition=QUALIFIED,
        runtime_disposition=QUALIFIED,
        six_axes=6,
        required_details=19,
        formal_credit=0,
        scientific_approval="NOT_INFERRED_FROM_TRANSPORT_OR_PROTOCOL_VALIDITY",
    )
    require_fields(
        source,
        status=QUALIFIED,
        owner="source197",
        unqualified_operational_compliance=False,
        reassessment_performed=False,
        scientific_artifacts_modified=False,
        actual_source_extent=case["reading_extent"]["assessor"],
    )
    require_fields(
        runtime,
        disposition=QUALIFIED,
        owner="independent-runtime-checker179",
        ordinary_completion_observed=True,
        self_readback=case["self_readback"],
        source_representation=case["source_representation"],
        outputs=case["artifact_pins"],
        control_sha256=case["control_sha256"],
    )
    for report in (runtime, case):
        require_fields(
            report,
            full_model_visible_assessment_redisplay_asserted=True,
            all_model_visible_assessment_components_verified=True,
            unqualified_operational_compliance_asserted=False,
        )
    require_fields(
        case["self_readback"],
        whole_assessment_model_visible_json_equals_saved=True,
        all_nineteen_detail_values_model_visible=True,
        complete_report_model_visible_equal_saved=True,
        whole_readback_model_visible_json_equals_saved=True,
        whole_completion_model_visible_json_equals_saved=True,
    )
    require_fields(
        source["saved_artifact_readback"],
        assessment_top_level_components_covered=15,
        assessment_top_level_components_total=15,
        assessor_model_visible_single_whole_assessment_JSON_established=True,
        assessor_model_visible_all_assessment_components_established=True,
        assessor_model_visible_all_nineteen_details_established=True,
        assessor_model_visible_full_report_redisplay_established=True,
        assessor_model_visible_full_readback_redisplay_established=True,
        assessor_model_visible_full_completion_redisplay_established=True,
        saved_supplied_source_metadata_exact_with_pointer_limits=False,
    )
    require(
        sorted((r["name"], r["bytes"], r["sha256"]) for r in source["artifact_pins"])
        == sorted((n, r["bytes"], r["sha256"]) for n, r in case["artifact_pins"].items()),
        "Source observer's saved artifact pins differ",
    )
    require(
        sorted((r["name"], r["sha256"]) for r in source["control_pins"])
        == sorted(case["control_sha256"].items()),
        "Source observer's control pins differ",
    )
    outer = case["outer_exit"]
    require_fields(outer, exit_code=0, exact_process_finish_utc="UNKNOWN")
    require_fields(
        source["actual_terminal"],
        native_task_complete_utc=case["native_terminal_utc"],
        outer_exit_code=0,
        outer_receipt_saved_utc=outer["receipt_saved_utc"],
        exact_outer_process_finish_utc=None,
        one_turn_completed_zero_turn_failed=True,
    )
    require_fields(
        runtime["terminal"],
        root_outer_exit_code=0,
        native_task_complete_observed=True,
        events_turn_completed=1,
        events_turn_failed=0,
        exact_outer_exit_utc="UNKNOWN",
    )
    chronology = runtime["chronology"]
    require_fields(
        chronology,
        native_task_started_utc=case["native_start_utc"],
        native_task_complete_utc=case["native_terminal_utc"],
        root_observed_outer_exit_utc=outer["observed_utc"],
        root_outer_receipt_utc=outer["receipt_saved_utc"],
        exact_outer_exit_utc="UNKNOWN",
    )
    clocks = list(
        map(
            utc,
            [
                case["native_start_utc"],
                *chronology["source_results_utc"],
                case["native_terminal_utc"],
                outer["observed_utc"],
                outer["receipt_saved_utc"],
            ],
        )
    )
    require(clocks == sorted(clocks), "Source/terminal clocks are out of order")


def source_omission(case, source, nodes, object_id):
    representation = case["source_representation"]
    require_fields(
        representation,
        literal_saved_node_fields=62,
        incomplete_node_xref_fields=1,
        description_scope_summaries=2,
        complete_node_description_transcription=False,
        selected_reference_bibliography_projection=True,
        whole_original_xref_delivered=True,
        source_omission_repaired=False,
    )
    (exception,) = source["source_correspondence_exceptions"]
    token = representation["object_xref_omitted_token"]
    require_fields(
        exception,
        source_file="NODES.tsv",
        source_column="xref",
        source_line=2,
        json_pointer="/node_review/object/xref",
        missing_tokens=[token],
        unexpected_tokens=[],
        all_other_tokens_in_original_order=True,
    )
    lines = nodes.decode().splitlines()
    header = lines[0].split("\t")
    row = dict(zip(header, lines[1].split("\t"), strict=True))
    require_fields(row, id=object_id)
    require(
        token in row["xref"].split("|"), "Reported omission missing from the neutral object xref"
    )


def require_output_parents(output, *relative_parents):
    output = output.resolve()
    for name in relative_parents:
        parent = output / name
        require(
            parent.is_relative_to(output) and parent.resolve() == parent,
            "Nested output directory is not the intended packet directory",
        )


def neutral_members(members):
    require(set(members) == NEUTRAL, "Eight named neutral members required")
    return {name.removeprefix("neutral/"): data for name, data in members.items()}


def require_separate_output(root, output, *inputs):
    """Protect both ancestor and descendant input paths after resolving directory aliases."""
    root, output = root.resolve(), output.resolve()
    paths = [path.resolve() for path in inputs]
    require(
        all(path != root and path.is_relative_to(root) for path in [output, *paths]),
        "Packet directory escapes or equals the evidence root",
    )
    require(
        all(not output.is_relative_to(path) and not path.is_relative_to(output) for path in paths),
        "Output overlaps a protected input",
    )


def checked_case(root, public_path, profile):
    ordinal, task = profile["ordinal"], profile["task"]
    public = pinned(public_path, profile["public_sha256"])
    require(len(public) == profile["public_bytes"], "Different public size")
    owner = json.loads(public)
    require_fields(
        owner,
        task=task,
        visibility="PUBLIC",
        status="ORDINARY_COMPLETION_AND_SEPARATE_224_321_REGISTRATIONS_WITH_SCOPE_LIMITS",
    )
    require_fields(
        owner["increments"],
        ordinary_scientific_originals_completed=1,
        census_enrollment=0,
        operator_review_increment=0,
        formal_credit=0,
        production_credit=0,
        new_article_or_library_retrieval=0,
    )
    case = owner["case"]
    require_fields(case, original=ordinal, physical_release_line=ordinal + 1)
    registrations(owner)
    evidence = owner["case_public_evidence"]
    expected = ("preparation", "admission", "startup", "source_artifact", "runtime")
    for name, item in zip(expected, evidence, strict=True):
        require(case[name + "_public"] == item["pin"], "Local public receipt pin differs")
        public_readback(item["receipt"], item["pin"], ascii_escaped=True)
        key = "original_ordinal" if name == "source_artifact" else "original"
        require_fields(item["receipt"], task=task, **{key: ordinal})
    source, runtime = (item["receipt"] for item in evidence[-2:])
    terminal(case, source, runtime)
    directory = root / profile["source_directory"]
    manifest = pinned(directory / "NEUTRAL.sha256", profile["neutral_sha256"])
    members = manifest_members(directory, manifest)
    names = neutral_members(members)
    digests = {name: sha(data) for name, data in names.items()}
    require_fields(case, input_sha256=digests)
    prep = case["reading_extent"]["preparer"]
    require_fields(evidence[0]["receipt"], source_access=prep, input_sha256=digests)
    order = prep["files_in_actual_order"]
    require(sorted(order) == sorted(names), "Preparer input roster differs")
    total = sum(map(len, names.values()))
    initial_phases(evidence, case, digests, total)
    require_fields(
        prep,
        joined_source_sha256=sha(b"".join(names[name] for name in order)),
        whole_files=len(names),
        source_bytes=total,
        article_body_read=False,
        abstract_text_read=False,
    )
    require(
        sorted((n, len(d), sha(d)) for n, d in names.items())
        == sorted((r["name"], r["bytes"], r["sha256"]) for r in source["source_input_pins"]),
        "Source observer's input pins differ from eight local files",
    )
    check_runtime_inputs(case, runtime, members, combined=True)
    require_fields(
        case["reading_extent"]["assessor"],
        files_read_in_full=len(names),
        total_original_bytes=total,
        all_whole_deliveries_equal_frozen_bytes=True,
        observed_source_truncation=False,
        source_GET=False,
        external_article_abstract_or_full_upstream_reads=False,
    )
    (header,) = names["RELEASE-HEADER.tsv"].splitlines(keepends=True)
    (row,) = names["RELEASE.tsv"].splitlines(keepends=True)
    cols = header.decode().rstrip("\n").split("\t")
    release = dict(zip(cols, row.decode().rstrip("\n").split("\t"), strict=True))
    source_omission(case, source, names["NODES.tsv"], release["object"])
    require_fields(
        release, primary_knowledge_source=profile["producer"], predicate=profile["predicate"]
    )
    require_fields(
        runtime["counts"],
        axes=6,
        details=19,
        nonempty_details=19,
        inputs=len(names),
        input_bytes=total,
        release_fields=len(cols),
    )
    physical = pinned(
        root / profile["physical_directory"] / "physical-pilot.json",
        profile["physical_pilot_sha256"],
    )
    (verified,) = json.loads(physical)["rows"]
    identity = case["identity"]
    require_fields(identity, ordinal=ordinal, row_sha256=sha(row))
    require_fields(
        verified,
        **identity,
        eligible=True,
        frozen_overlap=False,
        historical_overlap=False,
        already_observed=False,
    )
    pilot = dict(
        task=task,
        native_task=task,
        physical_identity=identity,
        public_case=case,
        predicate=release["predicate"],
        primary_knowledge_source=release["primary_knowledge_source"],
        public_final_sha256=sha(public),
        physical_pilot_sha256=sha(physical),
        neutral_manifest_sha256=sha(manifest),
        administrative_receipt_entries=len(owner["operator_registrations"]),
        dated_operator_snapshot=owner["dated_operator_snapshot"],
        source_operational_qualification=source["operational_qualification"],
        source_runtime_receipt_pins=[r["pin"] for r in evidence[-2:]],
        independent_receipt_owners=[source["owner"], runtime["owner"]],
    )
    return pilot, {
        "physical-pilot.json": physical,
        f"handoff/PUBLIC-TASK{task}-RETURN.json": public,
        "workflow/NEUTRAL.sha256": manifest,
        "workflow/release-header.tsv": header,
        f"workflow/release-{ordinal}.tsv": row,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--public", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--profile-sha256", required=True)
    args = parser.parse_args()
    profile = json.loads(pinned(args.profile, args.profile_sha256))
    output = (args.root / profile["physical_directory"]).resolve()
    require_output_parents(output, "handoff", "workflow", "predecessor")
    require_separate_output(
        args.root,
        output,
        args.root / profile["source_directory"],
        args.root / profile["previous_physical_directory"],
    )
    require(
        all(not path.resolve().is_relative_to(output) for path in (args.profile, args.public)),
        "Output contains the private profile or public receipt",
    )
    pilot, files = checked_case(args.root, args.public, profile)
    publish_enrollment(args.root, args.phase == "full", profile, pilot, files)


if __name__ == "__main__":
    main()
