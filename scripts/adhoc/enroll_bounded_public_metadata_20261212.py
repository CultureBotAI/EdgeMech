"""Enroll a bounded ordinary public metadata review in the physical census, #224, 2026-12-12.

Supply the original public JSON, its separately sealed operator profile, and the local
evidence root. The profile pins the physical release/eligibility pilot, neutral packet
and predecessor. Run physical-pilot, reopen its saved record, then run physical-full.
The two phases preserve the reader-specific observations and the independent receipts.
"""

import argparse
import json
from pathlib import Path

from enroll_madin_public_projection_20261212 import manifest_members, publish_enrollment
from enroll_one_public_ordinary_20261211 import public_readback, require_fields, utc
from nonblind_six_axis_coverage_20261209 import pinned, require, sha

COMMAND_FORMAT = "bounded-public-command-readback/v1"
COMBINED_FORMAT = "bounded-public-dated-registration/v1"
FULL_READBACK_FORMAT = "bounded-public-full-readback-registrations/v1"


def check_retrospective_registrations(owner):
    require_fields(owner, operator_packet_count=2, operator_scopes_by_owner={"224": 1, "321": 1})
    snapshot = owner["dated_operator_snapshot"]
    require_fields(snapshot, new_case_included=False)
    publication, first_read, correction, second_read = owner["operator_registrations"]
    published, reread = publication["receipt"], first_read["receipt"]
    require_fields(
        published,
        owner="incumbent source-accounting #321",
        status="REGISTERED_LATER_SUPPLIED_M1_PUBLICATION_POINTER",
    )
    require_fields(published["counts"], new_DOI_assignments=0, new_scientific_or_census_credit=0)
    require_fields(
        reread,
        status="SAME_OWNER_WHOLE_READBACK_PASS",
        owner=published["owner"],
        whole_bytes_and_parsed_object_reopened=True,
        registered_utc=published["registered_utc"],
        uptake={**publication["pin"], "path": Path(publication["pin"]["path"]).name},
    )
    corrected, checked = correction["receipt"], second_read["receipt"]
    require_fields(
        corrected,
        owner="Original coordinator acting in incumbent #224 scheduling lane",
        status="REGISTERED_RELAY_LINKAGE_CORRECTION_AT_RETAINED759_CUTOFF",
        census_delta=0,
        scientific_delta=0,
        live_scheduling_mutated=False,
    )
    require_fields(
        corrected["counts"], dated_census=snapshot["census"], dated_authored=snapshot["authored"]
    )
    require_fields(
        checked,
        owner="Incumbent #224",
        status="SAVED_PUBLIC_UPTAKE_REOPENED_AND_PARSED",
        target=correction["pin"],
    )
    for registered, opened in (
        (published, reread["readback_utc"]),
        (corrected, checked["read_utc"]),
    ):
        require(
            utc(registered["registered_utc"]) <= utc(opened) <= utc(owner["recorded_utc"]),
            "Registration and same-owner clocks differ",
        )


def check_full_redisplay(case, source, runtime):
    require_fields(
        case,
        status="ORDINARY_COMPLETION_WITH_RECORDED_SOURCE_AND_RUNTIME_LIMITS",
        source_disposition="PASS_COMPLETION_PERSISTED_CONTRACT_AND_FULL_SELF_READBACK_WITH_BOUNDED_SOURCE_SCOPE",
        runtime_disposition="PASS",
        six_axes=6,
        required_details=19,
        formal_credit=0,
        scientific_approval="NOT_INFERRED_FROM_TRANSPORT_OR_PROTOCOL_VALIDITY",
    )
    for record in (case, runtime):
        require_fields(
            record,
            all_model_visible_assessment_components_verified=True,
            full_model_visible_assessment_redisplay_asserted=True,
            unqualified_operational_compliance_asserted=True,
        )
    require_fields(
        case["self_readback"],
        all_nineteen_detail_values_model_visible=True,
        whole_assessment_model_visible_json_equals_saved=True,
        complete_report_model_visible_equal_saved=True,
        whole_readback_model_visible_json_equals_saved=True,
        whole_completion_model_visible_json_equals_saved=True,
        independent_post_terminal_saved_byte_reopens=True,
    )
    require_fields(source, unqualified_operational_compliance=True)
    require_fields(
        source["saved_artifact_readback"],
        assessment_top_level_components_covered=18,
        assessment_top_level_components_total=18,
        assessor_model_visible_single_whole_assessment_JSON_established=True,
        assessor_model_visible_all_assessment_components_established=True,
        assessor_model_visible_all_nineteen_details_established=True,
        assessor_model_visible_full_report_redisplay_established=True,
        assessor_model_visible_full_readback_redisplay_established=True,
        assessor_model_visible_full_completion_redisplay_established=True,
    )
    outer = case["outer_exit"]
    require_fields(outer, exit_code=0, observed_utc="UNKNOWN", exact_process_finish_utc="UNKNOWN")
    require_fields(
        source["actual_terminal"],
        native_task_complete_utc=case["native_terminal_utc"],
        outer_exit_code=0,
        outer_receipt_saved_utc=outer["receipt_saved_utc"],
        exact_outer_process_finish_utc=None,
    )
    require_fields(
        runtime["terminal"],
        events_turn_completed=1,
        events_turn_failed=0,
        native_task_complete_observed=True,
        root_outer_exit_code=0,
        exact_outer_exit_utc="UNKNOWN",
    )
    require_fields(
        runtime["chronology"],
        native_task_started_utc=case["native_start_utc"],
        native_task_complete_utc=case["native_terminal_utc"],
        root_observed_outer_exit_utc="UNKNOWN",
        exact_outer_exit_utc="UNKNOWN",
        root_outer_receipt_utc=outer["receipt_saved_utc"],
    )
    times = [
        case["native_start_utc"],
        *runtime["chronology"]["source_results_utc"],
        case["native_terminal_utc"],
        outer["receipt_saved_utc"],
    ]
    require(list(map(utc, times)) == sorted(map(utc, times)), "Source and terminal clocks differ")


def check_registration_pairs(administrative):
    require(len(administrative) == 6, "Expected three source-owner registrations and readbacks")
    paths = [item["pin"]["path"] for item in administrative]
    require(len(set(paths)) == len(paths), "Repeated administrative receipt")
    for uptake, readback in zip(administrative[::2], administrative[1::2], strict=True):
        registered, reopened = uptake["receipt"], readback["receipt"]
        require_fields(registered, status="REGISTERED_BOUNDED_SAVED_METADATA")
        require_fields(
            registered["boundaries"],
            new_scientific_reviews=0,
            formal_credit=0,
            new_DOI_assignment=0,
            census_scheduler_mutations=0,
        )
        require_fields(
            reopened,
            status="WHOLE_SAVED_OWNER_READBACK_PASS",
            owner="same " + registered["owner"],
            counts=registered["counts"],
            registration_utc=registered["registered_utc"],
            manifest_sha256=registered["manifest"]["sha256"],
            independence="Same-owner full byte/JSON readback only, not an independent review.",
        )
        require_fields(
            reopened["uptake"], **{**uptake["pin"], "path": Path(uptake["pin"]["path"]).name}
        )


def check_dated_registrations(owner, ordinal, expected_scopes):
    """Distinguish the earlier census enrollment from this ordinary completion."""
    scopes = owner["operator_scopes_by_owner"]
    require_fields(scopes, **{"224": 3, "321": 7})
    registrations = owner["operator_registrations"]
    require(len(registrations) == 2 * sum(scopes.values()), "Incorrect dated receipt count")
    require(len(expected_scopes) == sum(scopes.values()), "Incomplete registered scope profile")
    require(
        len({r["pin"]["path"] for r in registrations}) == len(registrations),
        "Repeated dated registration receipt",
    )
    snapshot = owner["dated_operator_snapshot"]
    require_fields(snapshot, new_case_included=False)
    census_scopes = (
        "REGISTERED_TASK142_CENSUS757_SNAPSHOT",
        "REGISTERED_DATED_SCHEDULING757_COMPARISON",
        "REGISTERED_DATED_SOURCE_PREDICATE757_SCOPE",
    )
    for i, (saved, read) in enumerate(zip(registrations[::2], registrations[1::2], strict=True)):
        registered, reopened = saved["receipt"], read["receipt"]
        expected = expected_scopes[i]
        require_fields(
            registered, owner=expected["owner"], scope=expected["scope"], status=expected["status"]
        )
        visibility = "PUBLIC_STATUS_ONLY" if i < scopes["224"] else "PUBLIC"
        require_fields(registered, visibility=visibility)
        require_fields(reopened, visibility=visibility)
        stamp = reopened["read_utc"] if i < scopes["224"] else reopened["readback_utc"]
        require(
            utc(registered["registered_utc"]) <= utc(stamp), "Owner readback predates registration"
        )
        if i < scopes["224"]:
            require_fields(registered, status=census_scopes[i])
            require_fields(
                reopened,
                owner=registered["owner"],
                status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED",
                target=saved["pin"],
            )
            require_fields(
                registered["increments"],
                new_scientific_assessments=0,
                formal_credit=0,
                production_credit=0,
                live_scheduling_changes=0,
                source_acquisition=0,
            )
        else:
            require_fields(
                reopened,
                owner="same " + registered["owner"],
                status="WHOLE_SAVED_OWNER_READBACK_PASS",
                counts=registered["counts"],
                registered_utc=registered["registered_utc"],
                registration_disposition=registered["status"],
                manifest_sha256=registered["manifest"]["sha256"],
            )
            require_fields(
                reopened["uptake"], **{**saved["pin"], "path": Path(saved["pin"]["path"]).name}
            )
    manifest_hashes = {entry["receipt"]["manifest"]["sha256"] for entry in registrations[::2]}
    require_fields(owner, operator_packet_count=len(manifest_hashes))
    citations = registrations[2 * scopes["224"]]["receipt"]["counts"]
    require_fields(
        citations,
        physical=snapshot["census"],
        authored=snapshot["authored"],
        direct_originals=snapshot["direct_originals"],
        direct_bindings=snapshot["direct_bindings"],
        literal_keys=snapshot["literal_keys"],
        works=snapshot["indexed_works"],
    )
    earlier = registrations[0]["receipt"]
    require_fields(earlier, status="REGISTERED_TASK142_CENSUS757_SNAPSHOT")
    require_fields(
        earlier["counts"], distinct_eligible=snapshot["census"], authored=snapshot["authored"]
    )
    previous = earlier["counts"]["newly_enrolled_existing_completion"]
    require(
        type(previous) is int and previous > 0 and previous != ordinal,
        "Dated census enrollment conflates originals",
    )
    return previous


def checked_receipts(
    owner,
    task,
    ordinal,
    *,
    command=False,
    combined=False,
    expected_scopes=None,
    full_readback=False,
):
    case = owner["case"]
    evidence = owner["case_public_evidence"]
    names = ("preparation", "admission", "startup", "source_artifact", "runtime")
    require(
        [item["pin"] for item in evidence] == [case[name + "_public"] for name in names],
        "Source and runtime receipt identities differ",
    )
    administrative = owner["operator_registrations"]
    require(
        [a["pin"] for a in administrative] == owner["operator_receipt_pins"],
        "Administrative receipt pins differ",
    )
    for item in administrative:
        public_readback(item["receipt"], item["pin"])
        require_fields(item["receipt"], task=task)
    for position, item in enumerate(evidence):
        public_readback(item["receipt"], item["pin"], ascii_escaped=True)
        field = "original_ordinal" if position == 3 else "original"
        require_fields(item["receipt"], task=task, **{field: ordinal})
    if full_readback:
        check_retrospective_registrations(owner)
    elif combined:
        check_dated_registrations(owner, ordinal, expected_scopes)
    elif command:
        check_registration_pairs(administrative)
    else:
        require(len(administrative) == 2, "Expected one registration and readback")
        registered, reopened = (a["receipt"] for a in administrative)
        require_fields(registered, status="REGISTERED_BOUNDED_SAVED_METADATA")
        require_fields(registered["actions"], new_scientific_reviews=0, new_direct_bindings=0)
        require_fields(
            reopened,
            owner=registered["owner"],
            status="PASS_BOUNDED_SAME_OWNER_READBACK",
            independent_review=False,
        )
        require_fields(reopened["counts"], new_scientific_reviews=0)
    source, runtime = (item["receipt"] for item in evidence[-2:])
    require(
        source["owner"] != runtime["owner"], "Expected independent source and runtime observations"
    )
    require_fields(
        source,
        status=case["source_disposition"],
        scientific_artifacts_modified=False,
        reassessment_performed=False,
    )
    require_fields(
        runtime, disposition=case["runtime_disposition"], self_readback=case["self_readback"]
    )
    if command and not combined and not full_readback:
        pin = case["source_artifact_public"]
        require_fields(
            runtime["complementary_source_receipt"],
            name=Path(pin["path"]).name,
            bytes=pin["bytes"],
            sha256=pin["sha256"],
        )
        require_fields(source, actual_source_extent=case["reading_extent"]["assessor"])
    if combined or full_readback:
        require_fields(source, actual_source_extent=case["reading_extent"]["assessor"])
        require_fields(
            runtime,
            ordinary_completion_observed=True,
            formal_credit=0,
            production_credit=0,
            calibration_credit=0,
        )
    return source, runtime


def check_completion(case, source, runtime, *, command=False, combined=False):
    require_fields(
        case,
        status=(
            "ORDINARY_COMPLETION_WITH_RECORDED_SOURCE_AND_RUNTIME_LIMITS"
            if command
            else "BOUNDED_ORDINARY_COMPLETION_WITH_RECORDED_SELF_READBACK_LIMIT"
        ),
        source_disposition="BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_SELECTED_SELF_READBACK",
        runtime_disposition="BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_SELECTED_SELF_READBACK_ONLY",
        six_axes=6,
        required_details=19,
        formal_credit=0,
        scientific_approval="NOT_INFERRED_FROM_TRANSPORT_OR_PROTOCOL_VALIDITY",
        full_model_visible_assessment_redisplay_asserted=False,
        unqualified_operational_compliance_asserted=False,
    )
    require_fields(
        case["self_readback"],
        complete_report_model_visible_equal_saved=not command,
        selected_readback_completion_fields_and_hashes_verified=True,
        independent_post_terminal_saved_byte_reopens=True,
        all_nineteen_detail_values_model_visible=False,
    )
    require_fields(
        runtime["terminal"],
        native_task_complete_observed=True,
        events_turn_completed=1,
        events_turn_failed=0,
        root_outer_exit_code=0,
        exact_outer_exit_utc="UNKNOWN",
    )
    require_fields(case["outer_exit"], exit_code=0, exact_process_finish_utc="UNKNOWN")
    outer = case["outer_exit"]["observed_utc"]
    require_fields(
        source["actual_terminal"],
        native_task_complete_utc=case["native_terminal_utc"],
        outer_observed_utc=outer,
        outer_exit_code=0,
    )
    if command:
        require_fields(
            case["self_readback"],
            whole_assessment_model_visible_json_equals_saved=False,
            whole_readback_model_visible_json_equals_saved=False,
            whole_completion_model_visible_json_equals_saved=combined,
            command_level_categories_keys_and_source_comparisons_verified=True,
        )
        require_fields(
            source["saved_artifact_readback"],
            assessor_model_visible_full_report_redisplay_established=False,
            assessor_model_visible_all_nineteen_details_established=False,
        )
        check_outer_receipt(case["outer_exit"], source["actual_terminal"], runtime["chronology"])
        if combined:
            require_fields(
                source["saved_artifact_readback"],
                assessor_model_visible_full_completion_redisplay_established=True,
                assessor_model_visible_full_readback_redisplay_established=False,
            )
    require_fields(
        runtime["chronology"],
        native_task_started_utc=case["native_start_utc"],
        native_task_complete_utc=case["native_terminal_utc"],
        root_outer_receipt_utc=case["outer_exit"]["receipt_saved_utc"] if command else outer,
    )
    assessor = case["reading_extent"]["assessor"]
    clocks = (
        case["native_start_utc"],
        assessor["first_whole_source_result_utc"],
        assessor["last_whole_source_result_utc"],
        case["native_terminal_utc"],
        outer,
    )
    require(sorted(map(utc, clocks)) == list(map(utc, clocks)), "Reader and terminal clocks differ")


def check_outer_receipt(outer, source, runtime):
    observed, saved = outer["observed_utc"], outer["receipt_saved_utc"]
    require_fields(source, outer_observed_utc=observed, outer_receipt_saved_utc=saved)
    require_fields(runtime, root_observed_outer_exit_utc=observed, root_outer_receipt_utc=saved)
    require(utc(observed) <= utc(saved), "Exit receipt predates observed outer exit")


def check_runtime_inputs(case, runtime, members, *, combined=False):
    """Bind both public observers' digests and the assessor's dated delivery to the packet."""
    digests = {name.removeprefix("neutral/"): sha(data) for name, data in members.items()}
    require_fields(runtime, input_sha256=digests)
    results = runtime["chronology"]["source_results_utc"]
    require(isinstance(results, list) and results, "Missing observed source-result times")
    times = [utc(value) for value in results]
    require(times == sorted(times), "Source-result observations out of order")
    result_count = len(results)
    if combined:
        delivery = runtime["source_delivery"]
        require_fields(
            delivery,
            whole_files=len(members),
            bytes=sum(map(len, members.values())),
            exact_original_delivery=True,
            truncated=False,
            paper_access=False,
            abstract_access=False,
        )
        require_fields(case["reading_extent"]["assessor"], source_call_count=len(results))
        result_count = delivery["original_source_returns"]
        require(
            type(result_count) is int and result_count >= len(results),
            "Fewer source returns than calls",
        )
    require_fields(
        case["reading_extent"]["assessor"],
        source_command_result_count=result_count,
        first_whole_source_result_utc=results[0],
        last_whole_source_result_utc=results[-1],
        total_original_lines=sum(len(data.splitlines()) for data in members.values()),
    )


def verify_earlier_enrollment(registered, dated_members, prior_authored):
    task = registered["source_task"]
    public = dated_members[f"handoff/PUBLIC-TASK{task}-RETURN.json"]
    physical = dated_members["physical-pilot.json"]
    for record, descriptor in (
        (public, registered["existing_PUBLIC_completion"]),
        (physical, registered["pilot"]),
    ):
        require_fields(descriptor, bytes=len(record), sha256=sha(record))
    earlier = json.loads(public)
    require_fields(earlier, task=task)
    case = earlier["case"]
    ordinal = registered["counts"]["newly_enrolled_existing_completion"]
    require_fields(case, original=ordinal)
    identity = dict(
        ordinal=ordinal, occurrence_id=case["occurrence"], row_sha256=case["release_row_sha256"]
    )
    (physical_row,) = json.loads(physical)["rows"]
    require_fields(physical_row, **identity, eligible=True)
    line = f"{ordinal}\t{identity['occurrence_id']}\t{identity['row_sha256']}".encode()
    require(
        prior_authored.splitlines().count(line) == 1,
        "Earlier physical identity missing from authored predecessor",
    )


def checked_case(root, public_path, profile):
    task, ordinal = profile["task"], profile["ordinal"]
    public = pinned(public_path, profile["public_sha256"])
    require(len(public) == profile["public_bytes"], "Wrong public receipt size")
    owner = json.loads(public)
    require_fields(owner, visibility="PUBLIC", task=task)
    combined = profile["format"] == COMBINED_FORMAT
    full_readback = profile["format"] == FULL_READBACK_FORMAT
    if full_readback:
        require_fields(
            profile,
            task=189,
            ordinal=12829688,
            public_sha256="9b036fc4c9927c83946ac6ab06db6ff63098ff97c98cc6bf113cde7569c96b82",
        )
    require_fields(
        owner["increments"],
        ordinary_scientific_originals_completed=1,
        census_enrollment=int(combined),
        formal_credit=0,
        production_credit=0,
        new_article_or_library_retrieval=0,
        operator_review_increment=0,
    )
    case = owner["case"]
    require_fields(case, original=ordinal, physical_release_line=ordinal + 1)
    command = profile["format"] in {COMMAND_FORMAT, COMBINED_FORMAT}
    source, runtime = checked_receipts(
        owner,
        task,
        ordinal,
        command=command,
        combined=combined,
        full_readback=full_readback,
        expected_scopes=profile.get("operator_scope_profile"),
    )
    if full_readback:
        check_full_redisplay(case, source, runtime)
    else:
        check_completion(case, source, runtime, command=command, combined=combined)

    directory = root / profile["source_directory"]
    manifest = pinned(directory / "NEUTRAL.sha256", profile["neutral_sha256"])
    members = manifest_members(directory, manifest)
    require(
        {name: sha(data) for name, data in members.items()}
        == {"neutral/" + name: digest for name, digest in case["input_sha256"].items()},
        "Neutral packet and public reader inputs differ",
    )
    check_runtime_inputs(case, runtime, members, combined=combined or full_readback)
    require(
        sorted(
            (name.removeprefix("neutral/"), len(data), sha(data)) for name, data in members.items()
        )
        == sorted((r["name"], r["bytes"], r["sha256"]) for r in source["source_input_pins"]),
        "Independent source pins differ",
    )
    total = sum(map(len, members.values()))
    require_fields(
        case["reading_extent"]["preparer"],
        whole_files=len(members),
        source_bytes=total,
        article_body_read=False,
        abstract_text_read=False,
    )
    require_fields(
        case["reading_extent"]["assessor"],
        files_read_in_full=len(members),
        total_original_bytes=total,
        all_whole_deliveries_equal_frozen_bytes=True,
        observed_source_truncation=False,
        external_article_abstract_or_full_upstream_reads=False,
        source_GET=False,
    )
    header, row = members["neutral/RELEASE.tsv"].splitlines(keepends=True)
    columns = header.decode().rstrip("\n").split("\t")
    release = dict(zip(columns, row.decode().rstrip("\n").split("\t"), strict=True))
    require_fields(
        release,
        primary_knowledge_source=profile["producer"],
        predicate=profile["predicate"],
        publications="",
        value="",
        unit="",
    )
    require_fields(
        runtime["counts"],
        axes=6,
        details=19,
        nonempty_details=19,
        inputs=len(members),
        input_bytes=total,
        release_fields=len(columns),
    )

    out = root / profile["physical_directory"]
    physical = pinned(out / "physical-pilot.json", profile["physical_pilot_sha256"])
    (physical_row,) = json.loads(physical)["rows"]
    require_fields(case["identity"], ordinal=ordinal, row_sha256=sha(row))
    require_fields(
        physical_row,
        **case["identity"],
        eligible=True,
        frozen_overlap=False,
        historical_overlap=False,
        already_observed=False,
    )
    pilot = dict(
        task=task,
        native_task=task,
        physical_identity=case["identity"],
        public_case=case,
        predicate=release["predicate"],
        primary_knowledge_source=profile["producer"],
        public_final_sha256=sha(public),
        physical_pilot_sha256=sha(physical),
        neutral_manifest_sha256=sha(manifest),
        administrative_receipt_entries=len(owner["operator_registrations"]),
        source_operational_qualification=source["operational_qualification"],
        source_runtime_receipt_pins=[r["pin"] for r in owner["case_public_evidence"][-2:]],
        independent_receipt_owners=[source["owner"], runtime["owner"]],
    )
    if combined:
        earlier = owner["operator_registrations"][0]["receipt"]["counts"][
            "newly_enrolled_existing_completion"
        ]
        previous = root / profile["previous_physical_directory"]
        members = manifest_members(
            previous, pinned(previous / "HANDOFF.sha256", profile["previous_physical_sha256"])
        )
        prior_authored = members[f"handoff/authored-{profile['previous_authored_count']}.tsv"]
        registration = owner["operator_registrations"][0]["receipt"]
        dated = root / profile["dated_physical_directory"]
        earlier_members = manifest_members(
            dated, pinned(dated / "HANDOFF.sha256", registration["manifest"]["sha256"])
        )
        verify_earlier_enrollment(registration, earlier_members, prior_authored)
        pilot["dated_operator_enrollment"] = {
            "existing_ordinal": earlier,
            "snapshot": owner["dated_operator_snapshot"],
            "reported_packet_count": owner["operator_packet_count"],
            "scopes_by_owner": owner["operator_scopes_by_owner"],
        }
    if full_readback:
        pilot["dated_operator_snapshot"] = owner["dated_operator_snapshot"]
    return pilot, {
        "physical-pilot.json": physical,
        f"handoff/PUBLIC-TASK{task}-RETURN.json": public,
        "workflow/NEUTRAL.sha256": manifest,
        "workflow/release-header.tsv": header,
        f"workflow/release-{ordinal}.tsv": row,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("physical-pilot", "physical-full"))
    for key in ("root", "public", "profile"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--profile-sha256", required=True)
    args = parser.parse_args()
    profile = json.loads(pinned(args.profile, args.profile_sha256))
    require(
        profile["format"]
        in {
            "bounded-public-metadata-enrollment/v1",
            COMMAND_FORMAT,
            COMBINED_FORMAT,
            FULL_READBACK_FORMAT,
        },
        "Unknown enrollment profile",
    )
    pilot, files = checked_case(args.root, args.public, profile)
    publish_enrollment(args.root, args.phase == "physical-full", profile, pilot, files)


if __name__ == "__main__":
    main()
