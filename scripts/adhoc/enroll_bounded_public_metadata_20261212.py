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


def checked_receipts(owner, task, ordinal):
    case = owner["case"]
    evidence = owner["case_public_evidence"]
    names = ("preparation", "admission", "startup", "source_artifact", "runtime")
    require(
        [item["pin"] for item in evidence] == [case[name + "_public"] for name in names],
        "Source and runtime receipt identities differ",
    )
    administrative = owner["operator_registrations"]
    require(
        len(administrative) == 2
        and [a["pin"] for a in administrative] == owner["operator_receipt_pins"],
        "Expected one separate registration and readback",
    )
    for item in administrative:
        public_readback(item["receipt"], item["pin"])
        require_fields(item["receipt"], task=task)
    for position, item in enumerate(evidence):
        public_readback(item["receipt"], item["pin"], ascii_escaped=True)
        field = "original_ordinal" if position == 3 else "original"
        require_fields(item["receipt"], task=task, **{field: ordinal})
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
    return source, runtime


def check_completion(case, source, runtime):
    require_fields(
        case,
        status="BOUNDED_ORDINARY_COMPLETION_WITH_RECORDED_SELF_READBACK_LIMIT",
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
        complete_report_model_visible_equal_saved=True,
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
    require_fields(
        runtime["chronology"],
        native_task_started_utc=case["native_start_utc"],
        native_task_complete_utc=case["native_terminal_utc"],
        root_outer_receipt_utc=outer,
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


def check_runtime_inputs(case, runtime, members):
    """Bind both public observers' digests and the assessor's dated delivery to the packet."""
    digests = {name.removeprefix("neutral/"): sha(data) for name, data in members.items()}
    require_fields(runtime, input_sha256=digests)
    results = runtime["chronology"]["source_results_utc"]
    require(isinstance(results, list) and results, "Missing observed source-result times")
    times = [utc(value) for value in results]
    require(times == sorted(times), "Source-result observations out of order")
    require_fields(
        case["reading_extent"]["assessor"],
        source_command_result_count=len(results),
        first_whole_source_result_utc=results[0],
        last_whole_source_result_utc=results[-1],
        total_original_lines=sum(len(data.splitlines()) for data in members.values()),
    )


def checked_case(root, public_path, profile):
    task, ordinal = profile["task"], profile["ordinal"]
    public = pinned(public_path, profile["public_sha256"])
    require(len(public) == profile["public_bytes"], "Wrong public receipt size")
    owner = json.loads(public)
    require_fields(owner, visibility="PUBLIC", task=task)
    require_fields(
        owner["increments"],
        ordinary_scientific_originals_completed=1,
        census_enrollment=0,
        formal_credit=0,
        production_credit=0,
        new_article_or_library_retrieval=0,
        operator_review_increment=0,
    )
    case = owner["case"]
    require_fields(case, original=ordinal, physical_release_line=ordinal + 1)
    source, runtime = checked_receipts(owner, task, ordinal)
    check_completion(case, source, runtime)

    directory = root / profile["source_directory"]
    manifest = pinned(directory / "NEUTRAL.sha256", profile["neutral_sha256"])
    members = manifest_members(directory, manifest)
    require(
        {name: sha(data) for name, data in members.items()}
        == {"neutral/" + name: digest for name, digest in case["input_sha256"].items()},
        "Neutral packet and public reader inputs differ",
    )
    check_runtime_inputs(case, runtime, members)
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
        administrative_receipt_entries=2,
        source_operational_qualification=source["operational_qualification"],
        source_runtime_receipt_pins=[r["pin"] for r in owner["case_public_evidence"][-2:]],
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
    parser.add_argument("phase", choices=("physical-pilot", "physical-full"))
    for key in ("root", "public", "profile"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--profile-sha256", required=True)
    args = parser.parse_args()
    profile = json.loads(pinned(args.profile, args.profile_sha256))
    require_fields(profile, format="bounded-public-metadata-enrollment/v1")
    pilot, files = checked_case(args.root, args.public, profile)
    publish_enrollment(args.root, args.phase == "physical-full", profile, pilot, files)


if __name__ == "__main__":
    main()
