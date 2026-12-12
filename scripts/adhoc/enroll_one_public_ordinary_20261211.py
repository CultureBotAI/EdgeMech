"""Join one pinned, independently accepted public ordinary return to its physical census.

2026-12-11. Inputs are a verified single-row physical pilot, the September row and
header, a previously sealed census, the public final, and a private operator note.
The output is a private additive census packet. Receipt references in a public
final are checked as an index; their underlying remote files are not opened.
"""

import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from extend_ordinary_census_208_20261211 import evidence, ordinary_records
from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from extend_task110_physical_census_20261211 import HEADER
from nonblind_six_axis_coverage_20261209 import pinned, require
from prepare_bacdive_citation_20261208 import save_once
from review_coverage_by_source_20261211 import IDENTITY


def valid_digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def utc(value):
    stamp = datetime.fromisoformat(value)
    require(stamp.utcoffset() == timedelta(0), "Expected a UTC timestamp")
    return stamp


def required_reported_fields(case, ordinal, structured):
    screen = case["screen"]
    outer = case["outer_result"]
    extent = case["source_extent_by_reader"]["M5_assessor"]
    if structured:
        require(isinstance(extent, dict), "Structured assessor extent required")
        groups = extent["intact_source_groups"]
        prior = screen["completed_original_not_reassessed"]
        comparators = screen["comparator_only_not_allocated"]
        require(
            case["independent_source_disposition"] == "BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE_PASS"
            and set(case["identity"]) == {*IDENTITY, "physical_line", "release"}
            and type(case["identity"]["physical_line"]) is int
            and case["identity"]["physical_line"] == ordinal + 1
            and case["identity"]["release"] == "20260929"
            and type(screen["only_original_allocated"]) is int
            and screen["only_original_allocated"] == ordinal
            and type(prior) is int
            and prior > 0
            and prior != ordinal
            and isinstance(comparators, list)
            and all(type(n) is int and n > 0 and n not in (prior, ordinal) for n in comparators)
            and len(comparators) == len(set(comparators))
            and "only_scientific_ordinal_allocated" not in screen
            and "root_receipt_recorded_utc" not in outer
            and isinstance(extent["access"], str)
            and extent["access"].strip()
            and type(extent["positive_files_whole_bytes_matched"]) is int
            and extent["positive_files_whole_bytes_matched"] == case["input_count"]
            and type(groups) is int
            and groups > 0
            and len(extent["source_group_tokens"])
            == len(extent["original_numeric_source_exits"])
            == groups
            and all(type(n) is int and n > 0 for n in extent["source_group_tokens"])
            and all(type(n) is int and n == 0 for n in extent["original_numeric_source_exits"])
            and type(extent["original_source_truncation_markers"]) is int
            and extent["original_source_truncation_markers"] == 0
            and extent["paper_text_or_visual_reading"] is False
            and extent["new_acquisition"] is False,
            "Different structured source or identity",
        )
        return outer["observed_utc"]
    require(
        case["independent_source_disposition"] == "PASS_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and type(screen["only_scientific_ordinal_allocated"]) is int
        and screen["only_scientific_ordinal_allocated"] == ordinal
        and isinstance(extent, str)
        and extent.strip(),
        "Incomplete ordinary acceptance",
    )
    return outer["root_receipt_recorded_utc"]


def check_final(owner, task, ordinal, registration_key, profile="text"):
    case = owner["case"]
    require(profile in ("text", "structured"), "Unknown public return profile")
    observed = required_reported_fields(case, ordinal, profile == "structured")
    section = registration_key.removesuffix("_registration").upper()
    count_keys = (
        "completed_ordinary_originals_this_intake",
        "six_saved_categories_verified",
        "required_nonempty_details_verified",
        "input_count",
        "control_count",
    )
    require(
        owner["visibility"] == case["visibility"] == "PUBLIC_STATUS_ONLY"
        and case.get("private_ratings_prose_native_ids_and_raw_sources_included") is False
        and type(owner["task"]) is int
        and type(case["task"]) is int
        and owner["task"] == case["task"] == task
        and owner["state"]
        == f"ONE_ORDINARY_CASE_COMPLETED_WITH_INDEPENDENT_READBACK_AND_SEPARATE_{section}_REGISTRATION"
        and case["disposition"]
        == "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_BOUNDED_INDEPENDENT_READBACK"
        and case["independent_runtime_disposition"]
        == "PASS_ACTUAL_NATIVE_TERMINAL_AND_SAVED_ARTIFACT_INTEGRITY"
        and type(case["identity"]["ordinal"]) is int
        and case["identity"]["ordinal"] == ordinal
        and all(type(case[k]) is int for k in count_keys)
        and case["completed_ordinary_originals_this_intake"] == 1
        and case["six_saved_categories_verified"] == 6
        and case["required_nonempty_details_verified"] == 19
        and case["input_count"] > 0
        and case["control_count"] > 0
        and utc(case["milestones"]["native_started_utc"])
        < utc(case["milestones"]["native_task_complete_utc"])
        <= utc(observed)
        <= utc(case["accepted_utc"])
        and type(case["outer_result"]["exit_code"]) is int
        and case["outer_result"]["exit_code"] == 0
        and type(case["outer_result"]["invocation_count_as_attributed"]) is int
        and case["outer_result"]["invocation_count_as_attributed"] == 1
        and case["credits_added"]
        == dict.fromkeys(("scientific", "formal", "calibration", "production", "quoted_words"), 0)
        and all(type(n) is int for n in case["credits_added"].values())
        and owner["preservation"]["one_original_counted_once"] is True
        and owner["preservation"]["no_cumulative_census_increment_claimed"] is True,
        "Incomplete ordinary acceptance",
    )
    registration = owner[registration_key]
    if profile == "structured":
        require("boundaries" not in registration, "Conflicting registration boundary")
        boundary = registration["preservation"]
        require(
            boundary["prior_registers_unchanged"] is True
            and boundary["scheduling_mutation"] is False
            and boundary["external_delivery_by_this_owner"] is False,
            "Different separate registration preservation",
        )
        zero_fields = (
            "new_scientific_assessments",
            "new_production_or_calibration_credit",
            "new_GETs",
            "new_source_producer_or_census_runs",
        )
    else:
        boundary = registration["boundaries"]
        zero_fields = (
            "new_case_allocations",
            "new_assessments",
            "new_scientific_calibration_production_credit",
            "scheduling_mutations",
        )
    require(
        all(type(boundary[k]) is int and boundary[k] == 0 for k in zero_fields),
        "Nonzero separate registration",
    )
    reviews = case["public_reviews"]
    require(
        set(reviews)
        == {
            "admission",
            "prep_startup",
            "prep_terminal",
            "source",
            "startup",
            "terminal",
        },
        "Public review roles differ",
    )
    receipts = [*reviews.values(), owner["root_acceptance_receipt"]]
    receipts.extend(
        registration[k]
        for k in ("registration_receipt", "same_owner_readback_receipt", "root_acceptance_receipt")
    )
    index = owner["source_receipts"]
    require(
        all(
            isinstance(r["path"], str)
            and r["path"]
            and valid_digest(r["sha256"])
            and type(r["bytes"]) is int
            and r["bytes"] > 0
            for r in (*receipts, *index)
        )
        and len({r["path"] for r in receipts}) == len(receipts) == len(index)
        and sorted(receipts, key=lambda r: r["path"]) == sorted(index, key=lambda r: r["path"]),
        "Public receipt index differs",
    )
    return case


def enroll(args):
    contract = pinned(args.contract, args.contract_sha256)
    control = json.loads(contract)
    task, ordinal = control["task"], control["ordinal"]
    require(
        type(task) is int and task > 0 and type(ordinal) is int and ordinal > 0,
        "Invalid enrolled task or ordinal",
    )
    final_bytes = pinned(args.owner_return, control["public_final_sha256"])
    owner = json.loads(final_bytes)
    profile = control.get("public_return_profile", "text")
    if getattr(args, "source_pilot_only", False) or getattr(args, "verified_source_pilot_sha256", None):
        require(profile in {"single_json_source_runtime", "catalogue_deposit_terminal"}, "Unexpected source pilot options")
    pilot = pinned(args.out / "physical-pilot.json", control["physical_pilot_sha256"])
    (row,) = json.loads(pilot)["rows"]
    require(
        type(row["ordinal"]) is int
        and row["ordinal"] == ordinal
        and row["eligible"] is True
        and all(
            row[k] is False for k in ("already_observed", "frozen_overlap", "historical_overlap")
        ),
        "Public identity or physical eligibility differs",
    )
    raw = pinned(args.release_row, row["row_sha256"])
    header = pinned(args.release_header, HEADER)
    fields = dict(
        zip(header.rstrip(b"\n").split(b"\t"), raw.rstrip(b"\n").split(b"\t"), strict=True)
    )
    source = fields[b"primary_knowledge_source"].decode()
    require(
        len(fields) == 30 and source == control["primary_knowledge_source"] and source,
        "Different physical producer",
    )
    extra_files = {}
    if profile in {"indexed_terminal", "revised_indexed_terminal", "separate_registrations_terminal"}:
        require(args.public_addendum is None, "Unexpected public addendum")
        if profile == "indexed_terminal":
            details = indexed_terminal_completion(owner, task, row)
        else:
            details = revised_indexed_terminal(owner, task, row,
                                               separate=profile == "separate_registrations_terminal")
    elif profile in {"combined_source_notes_terminal", "grouped_source_scopes_terminal", "direct_source_scopes_terminal"}:
        require(args.public_addendum is None, "Unexpected public addendum")
        release_file = raw if profile == "direct_source_scopes_terminal" else header + raw
        require_fields(owner["case"], neutral_release_file_sha256=hashlib.sha256(release_file).hexdigest())
        details = combined_source_notes(owner, task, row, control, fields)
    elif profile in {"combined_case_terminal", "combined_conditional_slot_terminal"}:
        require(args.public_addendum is None, "Unexpected public addendum")
        details = combined_case_terminal(owner, task, row, control)
        if profile == "combined_conditional_slot_terminal":
            require_fields(details["source_roles"], selected_subject=fields[b"subject"].decode(),
                           target=fields[b"object"].decode(),
                           literal_release_and_producer_publications=fields[b"publications"].decode())
    elif profile in {"single_json_source_runtime", "catalogue_deposit_terminal"}:
        require(args.public_addendum is None and args.case_source, "Public case source required")
        if profile == "catalogue_deposit_terminal":
            details = catalogue_deposit_terminal(owner, control, row, header, raw, fields, args.case_source)
        else:
            details = single_json_source_runtime(owner, control, row, fields, args.case_source)
        report = (json.dumps(details, indent=2) + "\n").encode()
        pilot_path = args.out / "enrollment-pilot.json"
        if args.source_pilot_only:
            save_once(pilot_path, report)
            return
        require(valid_digest(args.verified_source_pilot_sha256)
                and pinned(pilot_path, args.verified_source_pilot_sha256) == report,
                "Saved source-runtime control differs")
        extra_files["enrollment-pilot.json"] = report
    elif profile in {"qualified_source_runtime", "whole_source_runtime", "selected_source_runtime"}:
        require(args.public_addendum is None, "Unexpected public addendum")
        details = qualified_source_runtime(owner, task, row, control, header, raw, fields)
    elif profile == "literal_empty_source_label":
        require(args.public_addendum is None, "Unexpected public addendum")
        details = literal_detail_completion(owner, task, row, control, fields[b"object"].decode())
    elif profile in {"source_owner", "source_owner_indexed"}:
        require(args.public_addendum is None, "Unexpected public addendum")
        details = source_owner_completion(
            owner, task, row, indexed=profile == "source_owner_indexed"
        )
    elif profile == "finite_prior":
        require(args.public_addendum is not None, "Missing public addendum")
        addendum = pinned(args.public_addendum, control["public_addendum_sha256"])
        details = recovered_prior(
            control, owner, json.loads(addendum), row, len(final_bytes), args.owner_return.name
        )
        extra_files["handoff/PUBLIC-ADDITIVE-READBACK.json"] = addendum
    else:
        require(args.public_addendum is None, "Unexpected public addendum")
        case = check_final(owner, task, ordinal, control["registration_key"], profile)
        require(
            {k: row[k] for k in IDENTITY} == {k: case["identity"][k] for k in IDENTITY}
            and (profile == "structured" or set(case["identity"]) == set(IDENTITY)),
            "Public identity or physical eligibility differs",
        )
        details = dict(case, root_acceptance_receipt=owner["root_acceptance_receipt"])
    if profile == "source_owner":
        require(owner["case"]["identity"]["bytes"] == str(len(raw)), "Physical length differs")

    seal = pinned(args.prior / "HANDOFF.sha256", control["predecessor_seal_sha256"])
    members = [line.split("  ", 1) for line in seal.decode().splitlines()]
    require(all(valid_digest(token) for token, _ in members), "Invalid predecessor member digest")
    pins = {name: token for token, name in members}
    require(len(pins) == len(members), "Repeated predecessor member")
    n, m = control["previous_exact"], control["previous_authored"]
    require(type(n) is int and type(m) is int and n >= m >= 0, "Invalid predecessor counts")
    exact_name, authored_name = f"exact-{n}.tsv", f"authored-{m}.tsv"
    old_exact, old_authored = (
        pinned(args.prior / "handoff" / name, pins["handoff/" + name])
        for name in (exact_name, authored_name)
    )
    check_authored_projection(old_exact, old_authored)
    exact = insert_original(old_exact, row, n, b"authored")
    authored = insert_original(old_authored, row, m)
    check_authored_projection(exact, authored)
    added = "\t".join([str(row[k]) for k in IDENTITY] + [source]) + "\n"
    save_packet(
        args.out,
        {
            "physical-pilot.json": pilot,
            f"release-{ordinal}.tsv": raw,
            "predecessor/HANDOFF.sha256": seal,
            "predecessor/" + exact_name: old_exact,
            "predecessor/" + authored_name: old_authored,
            "handoff/enrollment-contract.json": contract,
            f"handoff/PUBLIC-TASK{task}-RETURN.json": final_bytes,
            "handoff/added-one.tsv": added.encode(),
            f"handoff/exact-{n + 1}.tsv": exact,
            f"handoff/authored-{m + 1}.tsv": authored,
            "handoff/public-source-runtime.json": (json.dumps(details, indent=2) + "\n").encode(),
            "handoff/READBACK.md": pinned(args.note, control["private_note_sha256"]),
            **extra_files,
        },
    )


def check_registration_count(owner, indexed=False):
    """Bind the completion label to independently indexed administrative receipt pairs."""
    (section,) = [v for k, v in owner.items() if k.endswith("_registration")]
    pairs = [
        v
        for v in section.values()
        if isinstance(v, dict) and ("registration" in v or "owner_readback" in v)
    ]
    if indexed:
        require(not pairs and isinstance(section["items"], dict), "Mixed registration forms")
        pairs = list(section["items"].values())
        require(
            all(
                isinstance(pair, dict) and set(pair) == {"registration", "owner_readback"}
                for pair in pairs
            ),
            "Different indexed registration pair",
        )
    count = len(pairs)
    words = ("ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN")
    label = words[count] if count < len(words) else str(count)
    require(
        count > 0
        and owner["state"] == f"ORDINARY_CASE_COMPLETED_AND_{label}_OPERATOR_REGISTRATIONS_RECEIVED"
        and section["status"] == f"{label}_REGISTRATIONS_AND_SAME_OWNER_READBACKS_COMPLETE",
        "Different administrative registration count",
    )
    for key in ("new_reviews_from_inventories", "new_acquisitions"):
        if key in section:
            require(
                type(section[key]) is int and section[key] == 0, "Unexpected inventory activity"
            )
    require(section.get("scheduler_mutation", False) is False, "Unexpected scheduling change")
    registration_suffix = "-UPTAKE-01.json"
    readback_suffix = "-OWNER-READBACK-01.json"
    root_suffix = "-ROOT-ACCEPTANCE-01.json"
    receipts = [section["coordinator_readback"]]
    require(receipts[0]["path"].endswith(root_suffix), "Different coordinator receipt")
    for pair in pairs:
        require("registration" in pair and "owner_readback" in pair, "Incomplete registration pair")
        registration, readback = pair["registration"], pair["owner_readback"]
        path = registration["path"]
        require(
            path.endswith(registration_suffix)
            and readback["path"] == path.removesuffix(registration_suffix) + readback_suffix,
            "Registration and owner readback roles differ",
        )
        receipts.extend((registration, readback))
    index = owner["public_receipts"]
    indexed_receipts = receipts[1:] if indexed else receipts
    require(
        {k for k in index if k.endswith((registration_suffix, readback_suffix, root_suffix))}
        == {Path(r["path"]).name for r in indexed_receipts},
        "Unaccounted registration receipts",
    )
    if indexed:
        details = section["actual_registration_details"]
        require(
            type(details["task"]) is int
            and details["task"] == owner["task"]
            and details["visibility"] == "PUBLIC"
            and details["owner"] == section["owner"]
            and details["scheduler_mutation"] is False
            and all(
                type(details[k]) is int and details[k] == 0
                for k in ("formal_credit", "new_acquisitions")
            )
            and sorted(json.dumps(r, sort_keys=True) for r in details["artifacts"])
            == sorted(json.dumps(r, sort_keys=True) for r in indexed_receipts),
            "Different coordinator registration details",
        )
    independent = [
        owner["root_acceptance_receipt"],
        owner["case"]["runtime_independent"],
        owner["case"]["source_independent"],
    ]
    names = {Path(r["path"]).name for r in independent}
    digests = {r["sha256"] for r in independent}
    for r in receipts:
        path = r["path"]
        require(isinstance(path, str) and bool(path), "Invalid public registration path")
        name = Path(path).name
        require(
            type(r["bytes"]) is int
            and r["bytes"] > 0
            and valid_digest(r["sha256"])
            and name not in names
            and r["sha256"] not in digests,
            "Invalid or repeated public registration receipt",
        )
        names.add(name)
        digests.add(r["sha256"])
    for receipt in indexed_receipts:
        matched = index.get(Path(receipt["path"]).name)
        require(
            isinstance(matched, dict) and type(matched.get("bytes")) is int and receipt == matched,
            "Missing or different public registration receipt",
        )


def source_owner_completion(owner, task, row, *, indexed=False):
    """Verify a public case with a separate source owner's saved artifact inventory."""
    case = owner["case"]
    source = case["source_owner_public_readback"]
    ident = case["identity"]
    counts = source["contract"]
    boundary = source["public_boundary"]
    zero_keys = {"scientific", "formal", "calibration", "production"}
    check_registration_count(owner, indexed)
    category_key = (
        "saved_category_readback_matches" if indexed else "saved_category_detail_readback_matches"
    )
    require(
        owner["visibility"] == "PUBLIC"
        and case["status"] == "SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_LIMITS"
        and case["cumulative_totals"] == "NOT_RECOMPUTED"
        and source["classification"] == "PUBLIC_FINITE_SOURCE_ARTIFACT_COMPLETION_NO_RATINGS"
        and source["disposition"] == "PASS_BOUNDED_COMPLETED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and owner["preservation"]["additional_cases_or_comparators_assigned"] == 0
        and type(owner["preservation"]["additional_cases_or_comparators_assigned"]) is int
        and owner["preservation"]["global_accounting_rerun"] is False
        and case["scientific_approval"] is False
        and boundary["ratings_included"] is False
        and boundary["private_scientific_prose_included"] is False
        and set(case["credits_added"]) == zero_keys | {"quoted_words"}
        and set(source["credits"]) == zero_keys
        and all(
            type(v) is int and v == 0
            for v in (*case["credits_added"].values(), *source["credits"].values())
        )
        and counts["allowed_categories_checked"] is True
        and counts[category_key] is True,
        "Different public ordinary acceptance or credit",
    )
    for actual, expected in (
        (owner["task"], task),
        (source["task"], task),
        (case["ordinal"], row["ordinal"]),
        (source["original"], row["ordinal"]),
        (case["scope_count"], 1),
        (case["six_axis_count"], 6),
        (counts["categorical_axes"], 6),
        (case["required_detail_count"], 19),
        (counts["required_nonempty_details"], 19),
    ):
        require(type(actual) is int and actual == expected, "Public case or count differs")
    require(
        ident["occurrence_id"] == row["occurrence_id"]
        and ident["row_sha256"] == row["row_sha256"]
        and (
            set(ident) == {"occurrence_id", "row_sha256"}
            if indexed
            else (
                ident["row_number"] == str(row["ordinal"])
                and ident["physical_sha"] == row["row_sha256"]
            )
        ),
        "Different physical identity",
    )

    extent = case["actual_reader_extent"]
    access = source["actual_source_access"]
    if indexed:
        require(
            "article_or_abstract_contents_read" not in access
            and "saved_category_detail_readback_matches" not in counts,
            "Mixed source reporting conventions",
        )
        for count_name, extent_name in (
            ("abstract_characters_read", "abstract_characters"),
            ("article_pages_read", "article_pages"),
            ("tables_read", "tables"),
        ):
            reported, verified = extent[extent_name], access[count_name]
            require(
                type(reported) is int and type(verified) is int and reported == verified >= 0,
                "Different independent publication extent",
            )
        publications = extent["abstract_characters"] + extent["article_pages"] + extent["tables"]
    else:
        publications = access["article_or_abstract_contents_read"]
    images = access["image_payloads"]
    require(
        type(publications) is int
        and publications >= 0
        and extent["publication_content_access"] is (publications > 0)
        and type(images) is int
        and images >= 0
        and type(extent["images_viewed"]) is int
        and extent["images_viewed"] == images,
        "Public and independent source extents differ",
    )
    outer = case["outer"]
    measured, alternative = (
        ("root_receipt_recorded_utc", "pinned_receipt_observed_utc")
        if indexed
        else ("pinned_receipt_observed_utc", "root_receipt_recorded_utc")
    )
    require(alternative not in outer, "Conflicting outer observation fields")
    clock = source["times"]
    require(
        type(outer["exit_code"]) is int
        and outer["exit_code"] == 0
        and valid_digest(outer.get("root_receipt_sha256"))
        and type(outer["invocation_count_as_attributed"]) is int
        and outer["invocation_count_as_attributed"] == 1
        and outer["exact_exit_utc"] == "UNKNOWN"
        and clock["exact_outer_exit_utc"] is None
        and clock["actual_native_completion_utc_attributed_to_independent_runtime"]
        == case["native_completion_utc"]
        and clock["saved_completion_measurement_utc"] == case["saved_completion_utc"]
        and utc(case["actual_start_utc"])
        < utc(case["saved_completion_utc"])
        <= utc(case["native_completion_utc"])
        <= utc(outer[measured])
        <= utc(source["recorded_at_utc"])
        <= utc(owner["recorded_utc"]),
        "Different native or outer observation",
    )
    runtime = case["runtime_independent"]
    linked = source["independent_runtime_receipt"]
    receipts = [runtime, case["source_independent"], owner["root_acceptance_receipt"]]
    require(
        all(
            isinstance(r["path"], str)
            and r["path"]
            and type(r["bytes"]) is int
            and r["bytes"] > 0
            and valid_digest(r["sha256"])
            for r in receipts
        )
        and len({r["path"] for r in receipts}) == len({r["sha256"] for r in receipts}) == 3
        and linked["file"] == Path(runtime["path"]).name
        and linked["sha256"] == runtime["sha256"]
        and type(linked["bytes"]) is int
        and linked["bytes"] == runtime["bytes"],
        "Independent receipt link differs",
    )
    pins = case["output_pins"]
    entries = source["artifacts"]
    names = {a["file"] for a in entries}
    require(
        {"ASSESSMENT.json", "COMPLETION.json", "NATIVE-FINAL.md"} <= names
        and len(names) == len(entries)
        and names == set(pins),
        "Saved inventory differs",
    )
    for a in entries:
        r = pins[a["file"]]
        require(
            type(a["bytes"]) is int
            and type(r["bytes"]) is int
            and a["bytes"] == r["bytes"]
            and a["bytes"] >= (0 if a["file"] == "cli.stderr" else 1)
            and valid_digest(a["sha256"])
            and a["sha256"] == r["sha256"],
            "Independent artifact pin differs",
        )
    ordinary = evidence(
        row["ordinal"],
        {
            "assessment_sha256": pins["ASSESSMENT.json"]["sha256"],
            "native_final_sha256": pins["NATIVE-FINAL.md"]["sha256"],
            "independent_source_artifact_sha256": case["source_independent"]["sha256"],
            "independent_native_linkage_sha256": runtime["sha256"],
        },
        "independent_source_artifact_sha256",
        "independent_native_linkage_sha256",
        case["native_completion_utc"],
        case["actual_reader_extent"],
        case["status"],
    )
    return dict(
        case,
        physical_identity={k: row[k] for k in IDENTITY},
        ordinary_evidence=ordinary,
        root_acceptance_receipt=owner["root_acceptance_receipt"],
    )


def require_fields(record, **expected):
    """Check the value and JSON type of each named public observation."""
    for key, value in expected.items():
        require(
            key in record
            and json.dumps(record[key], sort_keys=True) == json.dumps(value, sort_keys=True),
            f"Different public field: {key}",
        )


def public_readback(record, receipt, *, ascii_escaped=False):
    """Authenticate an embedded public record using its original JSON serialization."""
    payload = (json.dumps(record, ensure_ascii=ascii_escaped, indent=2) + "\n").encode()
    require_fields(receipt, bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())


def structured_source_clocks(case, reader, observed):
    times = [case["preparation_start_utc"], case["reservation_utc"], case["ready_utc"],
             case["preparation_terminal_utc"], case["actual_start_utc"], reader["first_keys_result_utc"],
             reader["selected_identity_release_mapping_result_utc"], reader["whole_case_result_utc"],
             case["saved_completion_utc"], case["native_completion_utc"], case["outer"]["recorded_utc"],
             observed]
    require(list(map(utc, times)) == sorted(map(utc, times)), "Different public assessment chronology")


def single_json_source_runtime(owner, control, row, fields, source_path):
    """Verify one public terminal whose sole supplied source is a structured release projection."""
    task, ordinal = control["task"], row["ordinal"]
    require_fields(owner, task=task, visibility="PUBLIC", new_scientific_originals_completed=1,
                   new_formal_credit=0, new_census_or_scheduler_mutation=False, new_source_GET=False,
                   state="IMMEDIATE_CASE_AND_OPERATOR_REGISTRATIONS_COMPLETE")
    case = owner["case"]
    require_fields(case, ordinal=ordinal, physical_release_line=ordinal + 1,
                   identity={k: row[k] for k in ("occurrence_id", "row_sha256")}, six_axis_count=6,
                   required_detail_count=19, ordinary_assessments_completed_this_intake=1,
                   formal_calibration_production_credit=0, scientific_categories_and_reasoning="PRIVATE_NOT_EXPORTED",
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY",
                   status="ORDINARY_SIX_AXIS_COMPLETED_WITH_INDEPENDENT_SOURCE_AND_RUNTIME_READBACKS")
    require_fields(case["outer"], exit_code=0, exact_process_exit_utc="UNKNOWN")
    require(set(case["input_sha256"]) == {source_path.name}, "Different single source")
    data = pinned(source_path, case["input_sha256"][source_path.name])
    source = json.loads(data)
    require_fields(source, ordinal=ordinal, occurrence_id=row["occurrence_id"],
                   release_physical_line=ordinal + 1, release_row_sha256=row["row_sha256"],
                   release={key.decode(): value.decode() for key, value in fields.items()})
    require_fields(case["source_contract"], allowed_positive_files=1, bytes=len(data),
                   release_publications="EMPTY", record_references=control["record_reference_scope"])
    require(fields[b"publications"] == b"", "Different released publication cell")
    prep = case["actual_reader_extent"]["preparation"]
    reader = case["actual_reader_extent"]["assessor"]
    require_fields(prep, whole_files=1, source_bytes=len(data), original_groups=1,
                   original_calls_delivering_sources=1, all_exact=True, original_source_truncation=False)
    require_fields(reader, files_read_in_full=1, total_original_bytes=len(data), source_call_count=3,
                   source_command_result_count=3, whole_file_delivery_count=1, all_whole_deliveries_equal_frozen_bytes=True,
                   observed_source_truncation=False, source_recovery_required=False, source_GET=False,
                   external_article_abstract_or_full_upstream_reads=False)
    structured_source_clocks(case, reader, owner["recorded_utc"])
    require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=False,
                   all_other_assessment_top_level_fields_model_visible_equal_saved=True,
                   embedded_supplied_case_sorted_json_cmp_exit0=True, embedded_supplied_case_independent_object_equality=True,
                   all_nineteen_detail_values_model_visible=True, whole_report_model_visible_bytes_equal_saved=True,
                   whole_readback_model_visible_json_equals_saved=True, whole_completion_model_visible_json_equals_saved=True,
                   seven_saved_hash_links_verified=True, native_final_matches_saved=True,
                   native_final_links_completion_path=True, native_final_has_completion_hash=False,
                   source_truncation_observed=False)
    indexed_terminal_evidence(case, task, ordinal)
    registrations = owner["operator_registrations"]
    require(type(control["registration_count"]) is int and len(registrations) == len({r["pin"]["sha256"] for r in registrations})
            == control["registration_count"], "Different administrative registration count")
    for entry in registrations:
        require_fields(entry["receipt"], task=task)
        public_readback(entry["receipt"], entry["pin"])
    follow = owner["conditional_followons"]
    require(all(type(n) is int and n > 0 and n != ordinal for n in control["unissued"])
            and len(set(control["unissued"])) == len(control["unissued"]), "Invalid conditional original identities")
    require_fields(follow, pilot=ordinal, no_whole_group_assignment=True, unissued_originals=control["unissued"],
                   state="AVAILABLE_FOR_SEPARATE_FUTURE_INTAKE_CHECKS_NOT_RESERVED_OR_DISPATCHED")
    return dict(case, physical_identity={k: row[k] for k in IDENTITY},
                primary_knowledge_source=fields[b"primary_knowledge_source"].decode())


def catalogue_deposit_terminal(owner, control, row, header, raw, fields, source_dir):
    """Reopen the supplied catalogue files and check the public ordinary assessment receipt."""
    task, ordinal = control["task"], row["ordinal"]
    require_fields(owner, task=task, visibility="PUBLIC", state="SOLE_CASE_AND_THREE_OPERATOR_REGISTRATIONS_COMPLETE",
                   new_scientific_originals_completed=1, new_formal_credit=0, new_source_GET=False,
                   new_census_or_scheduler_mutation=False, other_case_allocation=False)
    case = owner["case"]
    ident = dict(occurrence_id=row["occurrence_id"], release_row_sha256=row["row_sha256"])
    require_fields(case, ordinal=ordinal, physical_release_line=ordinal + 1, identity=ident, six_axis_count=6,
                   required_detail_count=19, ordinary_assessments_completed_this_intake=1,
                   formal_calibration_production_credit=0, scientific_categories_and_reasoning="PRIVATE_NOT_EXPORTED",
                   scientific_approval="NOT_INFERRED_FROM_PROCESS_VALIDITY",
                   status="ORDINARY_SIX_AXIS_COMPLETED_WITH_INDEPENDENT_SOURCE_AND_RUNTIME_READBACKS")
    require_fields(case["outer"], exit_code=0, exact_process_exit_utc="UNKNOWN")
    expected = {"ENDPOINTS.tsv", "FIELD-SOURCE.json", "IDENTITY.json", "NATIVE-LOCATORS.json",
                "PRODUCER.tsv", "PUBLISHER-CONCORDANCE.json", "RECORD-DOI-ROLES.tsv", "RELEASE.tsv", "SOURCE-LOCATORS.md"}
    require(set(case["input_sha256"]) == expected, "Different catalogue source inventory")
    files = {name: pinned(source_dir / name, case["input_sha256"][name]) for name in expected}
    total = sum(map(len, files.values()))
    require(files["RELEASE.tsv"] == header + raw, "Release wrapper differs")
    ph, p = files["PRODUCER.tsv"].splitlines()
    projection = [fields[k] for k in ph.split(b"\t")]
    require(len(projection) == 13 and p == b"\t".join(projection), "Producer projection differs")
    eh, *endpoints = files["ENDPOINTS.tsv"].splitlines()
    require(len(eh.split(b"\t")) == 13 and len(endpoints) == 2
            and {line.split(b"\t")[0] for line in endpoints} == {fields[b"subject"], fields[b"object"]},
            "Different release endpoints")
    require_fields(json.loads(files["IDENTITY.json"]), ordinal=ordinal, **ident)
    link = json.loads(files["FIELD-SOURCE.json"])
    require_fields(link, ordinal=ordinal, occurrence_id=row["occurrence_id"], row_sha256=row["row_sha256"], direct_dois=[])
    require(fields[b"publications"] == f'https://bacdive.dsmz.de/strain/{link["bacdive_id"]}'.encode(),
            "Different record URL")
    require_fields(case["source_contract"], allowed_positive_files=len(files), bytes=total,
                   collection_reference_role="Immediate DSMZ catalogue source, no direct paper DOI",
                   separate_paper_DOI=json.loads(files["PUBLISHER-CONCORDANCE.json"])["doi"])
    prep, reader = (case["actual_reader_extent"][key] for key in ("preparation", "assessor"))
    require_fields(prep, whole_files=len(files), source_bytes=total, original_calls_delivering_sources=1,
                   original_groups=1, ordered_cat_commands=2, all_exact=True, original_source_truncation=False)
    require_fields(reader, files_read_in_full=len(files), total_original_bytes=total, source_call_count=2,
                   source_command_result_count=2, all_whole_deliveries_equal_frozen_bytes=True,
                   observed_source_truncation=False, source_recovery_required=False, source_GET=False,
                   external_article_abstract_or_full_upstream_reads=False)
    stamps = [case[k] for k in ("preparation_start_utc", "reservation_utc", "ready_utc",
                                "preparation_terminal_utc", "actual_start_utc")]
    stamps.extend([reader["first_whole_source_result_utc"], reader["last_whole_source_result_utc"],
                   case["saved_completion_utc"], case["native_completion_utc"], case["outer"]["recorded_utc"],
                   owner["recorded_utc"]])
    require(list(map(utc, stamps)) == sorted(map(utc, stamps)), "Unordered catalogue assessment chronology")
    require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=True,
                   whole_report_model_visible_bytes_equal_saved=True, all_nineteen_detail_values_model_visible=True,
                   whole_readback_model_visible_json_equals_saved=True, whole_completion_model_visible_json_equals_saved=True,
                   seven_saved_hash_links_verified=True, native_final_matches_saved=True,
                   native_final_links_completion_path=True, native_final_has_completion_hash=True, source_truncation_observed=False)
    indexed_terminal_evidence(case, task, ordinal)
    registrations = owner["operator_registrations"]
    pins = [r["pin"] for r in registrations]
    require(pins == owner["operator_receipt_pins"] and len(pins) == len({p["sha256"] for p in pins}) == 6,
            "Different operator receipt index")
    require_fields(owner["operator_summary"], registrations=3)
    for uptake, readback in zip(registrations[::2], registrations[1::2], strict=True):
        for entry in (uptake, readback):
            require_fields(entry["receipt"], task=task)
            public_readback(entry["receipt"], entry["pin"])
        require_fields(readback["receipt"]["uptake"], sha256=uptake["pin"]["sha256"], bytes=uptake["pin"]["bytes"])
    return dict(case, physical_identity={k: row[k] for k in IDENTITY},
                primary_knowledge_source=fields[b"primary_knowledge_source"].decode())


def indexed_terminal_evidence(case, task, ordinal):
    """Bind indexed receipts to the author, terminal and preserved reading limits."""
    expected = {"ASSESSMENT.json", "NATIVE-FINAL.md", "COMPLETION.json", "ACCEPTANCE.json", "REPORT.md",
                "ISSUANCE.md", "READBACK.json", "events.jsonl", "cli.stderr"}
    outputs = case["output_pins"]
    require(set(outputs) == expected, "Different public output inventory")
    indexed = [case[key] for key in ("source_independent", "runtime_independent", "preparation_independent",
                                      "startup_independent", "caller_admission")]
    for name, pin in outputs.items():
        require_fields(pin, name=name)
    for pin in [*outputs.values(), *indexed]:
        require(type(pin["bytes"]) is int and pin["bytes"] > 0 and valid_digest(pin["sha256"]),
                "Invalid public receipt descriptor")
    require(all(Path(pin["path"]).name.startswith(f"PUBLIC-TASK{task}-") for pin in indexed)
            and len({pin["sha256"] for pin in indexed}) == len(indexed), "Different independent receipt index")
    require(Path(case["source_independent"]["path"]).name == f"PUBLIC-TASK{task}-SOURCE-ARTIFACT-COMPLETION-{ordinal}-01.json"
            and Path(case["runtime_independent"]["path"]).name == f"PUBLIC-TASK{task}-ACTUAL-TERMINAL-{ordinal}-INDEPENDENT-01.json"
            and len({case["owners"][k] for k in ("preparation", "source_and_artifacts", "runtime", "dispatch")}) == 4,
            "Independent receipt roles differ")
    ordinary = evidence(ordinal, {"assessment_sha256": outputs["ASSESSMENT.json"]["sha256"],
                                 "native_final_sha256": outputs["NATIVE-FINAL.md"]["sha256"],
                                 "source": case["source_independent"]["sha256"],
                                 "runtime": case["runtime_independent"]["sha256"]},
                        "source", "runtime", case["native_completion_utc"], case["actual_reader_extent"],
                        "SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_LIMITS")
    require_fields(case, ordinary_evidence=ordinary)
    require(case["retained_source_limits"] and case["retained_runtime_limits"], "Missing original limits")


def qualified_file_roster(files, src, runtime, case, release_name, header, raw):
    """Bind the original input bytes to both public examiner projections and the case."""
    require(files and all(name and Path(name).name == name and name not in {".", ".."}
                          and type(data["bytes"]) is int and data["bytes"] > 0 and valid_digest(data["sha256"])
                          for name, data in files.items()), "Invalid source files")
    manifest = "".join(f"{files[name]['sha256']}  neutral/{name}\n" for name in sorted(files))
    wrapper = hashlib.sha256(header + raw).hexdigest()
    require_fields(case, neutral_manifest_sha256=hashlib.sha256(manifest.encode()).hexdigest(),
                   neutral_release_file_sha256=wrapper)
    require_fields(files[release_name], sha256=wrapper, bytes=len(header + raw))
    require_fields(src, source_pins=[dict(basename=name, **files[name]) for name in sorted(files)])
    require_fields(runtime, input_sha256={name: f["sha256"] for name, f in files.items()})
    return sum(f["bytes"] for f in files.values())


def check_qualified_start(case, clocks):
    """Compare the separately exported startup and terminal clocks at their reported precision."""
    start = clocks["native_task_started_utc"]
    header = clocks["preacceptance_release_header_result_utc"]
    require_fields(case["scientific_startup_chronology"], native_task_started_utc=start,
                   preacceptance_release_header_result_utc=header)
    require(utc(case["reservation_utc"]) <= utc(start) <= utc(header) <= utc(clocks["native_task_complete_utc"]),
            "Unexpected reservation, native start, header or completion order")


def qualified_source_runtime(owner, task, row, control, header, raw, fields):
    """Preserve a qualified terminal using the source and runtime profiles in the contract."""
    n = row["ordinal"]
    selected = control["public_return_profile"] == "selected_source_runtime"
    require_fields(owner, task=task, classification=f"PUBLIC_TASK{task}_COMBINED_FINAL_OWNER_RETURN")
    if selected:
        check_operator_registrations(owner, task)
    else:
        require_fields(owner, disposition="ONE_ORDINARY_SIX_AXIS_COMPLETION_RECORDED_WITH_RETAINED_SOURCE_AND_RUNTIME_LIMITS",
                       operator_source_uptakes=[])
    require_fields(owner["boundaries"], new_ordinary_completions=1, formal_qualified_pair_increment=0,
                   new_paper_GET=False, other_case_or_comparator_allocation=False)
    case = owner["case"]
    packet = control["source_packet_sha256"]
    require(valid_digest(packet), "Invalid case handoff digest")
    require_fields(case, original=n, physical_release_line=n+1, occurrence=row["occurrence_id"],
                   release_row_sha256=row["row_sha256"], case_handoff_sha256=packet,
                   preflight="ELIGIBLE_NO_COLLISION_IDENTIFIED_IN_DOCUMENTED_FINITE_SCOPE",
                   reservation="EXCLUSIVE_PREPARATION_RESERVATION_SAVED", scientific_native_start="ACTUAL_NATIVE_START_VERIFIED",
                   status="RECORDED_ORDINARY_COMPLETION_WITH_SOURCE_AND_RUNTIME_LIMITS", scientific_terminal="COMPLETE",
                   independent_result="BOUNDED_SOURCE_ARTIFACT_AND_RUNTIME_PASSES_WITH_EXPLICIT_LIMITS",
                   scientific_categories_or_private_prose_exported=False, ordinary_completion_delta=1, formal_credit_delta=0,
                   production_credit_delta=0, original_gates_waived=False,
                   exact_outer_exit_utc="UNKNOWN", outer_exit_code=0)
    require_fields(case["assessment_scope"], axes=6, required_details=19, nonempty_detail_values=19,
                   all_category_values_permitted=True)
    src, runtime = case["independent_public_source_record"], case["independent_public_runtime_record"]
    public_readback(src, case["source_artifact_readback"])
    public_readback(runtime, case["independent_runtime_readback"],
                    ascii_escaped=control["public_return_profile"] == "whole_source_runtime")
    require_fields(src, task=task, original_ordinal=n, classification="PUBLIC_SOURCE_ARTIFACT_COMPLETION",
                   visibility="PUBLIC", status="PASS_WITH_RECORDED_ACCESS_LIMITS", scientific_credit_added=0,
                   scientific_prose_or_categories_exported=False, actual_source_extent=case["actual_source_delivery"],
                   artifact_pins=case["artifact_pins"])
    require_fields(runtime, **{"no_rating_export_in_receipt" if selected else "no_rating_export": True})
    require_fields(runtime, task=task, original=n, classification="PUBLIC_STATUS_ONLY",
                   ordinary_completion_observed=True, formal_credit=0, production_credit=0, chronology=case["native_clocks"])
    require_fields(runtime["terminal"], native_task_complete_observed=True, root_outer_exit_code=0,
                   events_turn_completed=1, events_turn_failed=0, exact_outer_exit_utc="UNKNOWN",
                   native_final_saved_and_matches_actual_final=True)
    files = control["neutral_files"]
    require_fields(case, source_roles=control["source_roles"], source_extent_by_reader=control["reading_attribution"])
    total = qualified_file_roster(files, src, runtime, case, control["neutral_release_filename"], header, raw)
    require_fields(case["actual_source_delivery"], files_read_in_full=len(files), total_original_bytes=total,
                   all_deliveries_equal_frozen_bytes=True, observed_source_truncation=False, source_recovery_required=False, source_GET=False)
    require_fields(runtime["source_delivery"], whole_files=len(files), bytes=total, exact_original_delivery=True,
                   truncated=False, paper_access=False, abstract_access=False)
    artifacts = case["artifact_pins"]
    require(set(artifacts) == {"ASSESSMENT.json", "ACCEPTANCE.json", "COMPLETION.json", "ISSUANCE.md", "NATIVE-FINAL.md",
                              "READBACK.json", "REPORT.md", "cli.stderr", "events.jsonl"} == runtime["outputs"].keys(),
            "Incomplete terminal output index")
    for name, receipt in artifacts.items():
        require(type(receipt["bytes"]) is int and receipt["bytes"] > 0 and valid_digest(receipt["sha256"]), "Invalid output")
        require_fields(receipt, basename=name)
        require_fields(runtime["outputs"][name], sha256=receipt["sha256"], bytes=receipt["bytes"])
    require_fields(runtime["counts"], inputs=len(files), input_bytes=total, axes=6, details=19, nonempty_details=19,
                   output_files=len(artifacts))
    if control["public_return_profile"] in {"whole_source_runtime", "selected_source_runtime"}:
        whole_source_runtime(case, src, runtime, fields, owner["saved_utc"], selected=selected)
        return dict(case, physical_identity={k: row[k] for k in IDENTITY})
    require_fields(case, unqualified_operational_admission_granted=False)
    require_fields(case["assessment_scope"], all_required_detail_keys_present=True,
                   strict_model_project_convention_and_primary_relation_fields_separate=True)
    require_fields(runtime, disposition="PASS_ACTUAL_NATIVE_TERMINAL_AND_PERSISTED_CONTRACT_WITH_DISCLOSED_PREFLIGHT_AND_SELF_READBACK_LIMITS",
                   acceptance_before_all_source_bytes=False, acceptance_before_full_source_data_reading=True,
                   unqualified_full_operational_compliance_asserted=False)
    require_fields(case["actual_source_delivery"], external_article_abstract_accession_or_full_upstream_reads=0)
    require_fields(runtime["source_delivery"], operator_receipt_read=False)
    require_fields(src["preacceptance_exposure"], header_bytes=len(header), header_sha256=hashlib.sha256(header).hexdigest(),
                   full_evidence_reads_followed_reopen=True)
    require_fields(case["self_readback_limit"], whole_assessment_and_report_command_read=True,
                   whole_assessment_or_report_model_visible_redisplay=False, model_visible_all_nineteen_detail_values=False,
                   whole_readback_or_completion_model_visible_redisplay=False, independent_saved_whole_json_and_report_checks=True,
                   native_final_matches_saved=True, native_final_links_completion_path=True, native_final_has_completion_hash=False)
    roles = case["source_roles"]
    require_fields(roles, primary_source=fields[b"primary_knowledge_source"].decode(),
                   released_relation=" ".join(fields[k].decode() for k in (b"subject", b"predicate", b"object")),
                   released_relation_column=fields[b"relation"].decode(), release_and_producer_publications=fields[b"publications"].decode(),
                   record_references_promoted_to_immediate_field_citations=False, M1_or_operator_notes_in_assessor_inputs=False)
    clocks = case["native_clocks"]
    check_qualified_start(case, clocks)
    require_fields(src["preacceptance_exposure"], header_result_utc=clocks["preacceptance_release_header_result_utc"],
                   acceptance_saved_result_utc=clocks["acceptance_write_result_utc"],
                   acceptance_reopened_result_utc=clocks["acceptance_reopen_result_utc"])
    require_fields(clocks, native_task_complete_utc=case["native_completion_utc"], exact_outer_exit_utc="UNKNOWN")
    delivery = case["actual_source_delivery"]
    result_times = [delivery["first_release_and_mapping_result_utc"], delivery["remaining_five_result_utc"]]
    require_fields(clocks, seven_source_results_utc=result_times)
    times = [utc(clocks[k]) for k in ("preacceptance_release_header_result_utc", "acceptance_write_result_utc",
             "acceptance_reopen_result_utc", "first_full_source_call_utc")]
    times.extend(map(utc, result_times))
    times.extend(utc(clocks[k]) for k in ("readback_completion_parse_status_hash_result_utc",
                                          "native_task_complete_utc", "root_outer_receipt_utc"))
    times.extend([utc(case["root_recorded_utc"]), utc(owner["saved_utc"])])
    require(times == sorted(times), "Unexpected source preflight or terminal chronology")
    return dict(case, physical_identity={k: row[k] for k in IDENTITY})


def check_operator_registrations(owner, task):
    """Reopen all six separately scoped administrative receipts before counting the one completion."""
    require_fields(owner, disposition="ONE_ORDINARY_SIX_AXIS_COMPLETION_AND_SIX_DATED_OPERATOR_REGISTRATIONS")
    require_fields(owner["boundaries"], operator_registrations=6, distinct_operator_packet_scopes=5,
                   shared_coverage_registered_in_two_owner_lanes=True, live_scheduler_mutation=False)
    entries = owner["operator_source_uptakes"]
    scope_names = {("224", "census"): "CENSUS", ("224", "scheduling"): "SCHEDULING", ("224", "coverage"): "SOURCE-PREDICATE740",
                   ("321", "citation"): "CITATION249-INDEX740", ("321", "siblings"): "RELEASE-RELATION-SIBLINGS",
                   ("321", "coverage"): "SOURCE-PREDICATE-COVERAGE740"}
    scopes = {(r["owner"], r["scope"]) for r in entries}
    require(len(entries) == 6 and scopes == scope_names.keys(), "Different operator scopes")
    pins = []
    for entry in entries:
        record, pin = entry["record"], entry["public_receipt"]
        operator_224 = entry["owner"] == "224"
        scope_name = scope_names[entry["owner"], entry["scope"]]
        require(Path(pin["path"]).name == f"PUBLIC-TASK{task}-{scope_name}-{entry['owner']}-UPTAKE-01.json",
                "Different administrative receipt for this scope")
        public_readback(record, pin, ascii_escaped=operator_224)
        require_fields(record, task=task)
        pins.append(pin["path"])
        if operator_224:
            require_fields(record, classification="EXPLICITLY_PUBLIC_OPERATOR_REGISTRATION", source_task=116)
            if entry["scope"] == "coverage":
                require_fields(record["increments"], scientific_reviews=0, formal_credit=0, production=0)
            else:
                require_fields(record, new_scientific_assessments=0, formal_credit_increment=0)
        else:
            require_fields(record["credits"], scientific=0, formal=0, production=0, new_originals=0)
            readback = entry["owner_readback_record"]
            public_readback(readback, entry["owner_readback"])
            require_fields(readback, task=task, status="WHOLE_SAVED_OWNER_UPTAKE_REOPENED_AND_HASH_MATCHED")
            require_fields(readback["uptake"], file=Path(pin["path"]).name, bytes=pin["bytes"], sha256=pin["sha256"])
            pins.append(entry["owner_readback"]["path"])
    require(len(set(pins)) == 9, "Repeated administrative receipt path")
    independent = owner["independent_224_record"]
    public_readback(independent, owner["independent_224_public_readback"], ascii_escaped=True)
    require_fields(independent, task=task, source_task=116, original=4592688,
                   new_scientific_reviews=0, formal_credit=0, production_credit=0)


def check_partial_redisplay(excerpt, source_readback):
    """Check the two visible parts and their independent source-examiner observations."""
    first, last, total = (excerpt[key] for key in ("first_characters", "last_characters", "total_characters_reported"))
    require(all(type(count) is int and count >= 0 for count in (first, last, total))
            and 0 < first + last < total, "Expected an excerpted assessment redisplay")
    require_fields(source_readback, assessor_model_visible_full_assessment_redisplay_established=False,
                   assessor_command_level_full_assessment_parse=True, assessor_model_visible_full_report_equal=True,
                   assessment_model_visible_prefix_characters=first, assessment_model_visible_suffix_characters=last)


def whole_source_runtime(case, src, runtime, fields, saved, *, selected=False):
    """Verify acceptance before content and distinguish assessor display from the examiner’s whole-file read."""
    clocks = case["native_clocks"]
    delivery = case["actual_source_delivery"]
    require_fields(case, canonical_save_or_rerun=False)
    require_fields(case["assessment_scope"], reasons_locators_uncertainty=True,
                   strict_model_project_convention_primary_relation_separate=True)
    require_fields(src["structural_checks"], valid_axis_categories=6, required_named_detail_keys=19,
                   nonempty_named_details=19, each_axis_reason_locators_uncertainty=True,
                   full_release_fields=len(fields), unchanged_neutral_files=delivery["files_read_in_full"],
                   source_bytes=delivery["total_original_bytes"])
    require_fields(case["source_roles"], released_assertion=" ".join(fields[k].decode() for k in (b"subject", b"predicate", b"object")),
                   release_and_producer_publications=fields[b"publications"].decode(),
                   operator_files_in_assessor_input=False)
    if selected:
        require_fields(case["source_roles"], source=fields[b"primary_knowledge_source"].decode(),
                       manufacturer_experiment_article_or_abstract_access=False)
    else:
        require_fields(case["source_roles"], released_relation_column=fields[b"relation"].decode())
    require_fields(case["source_extent_by_reader"], scientific_assessor=delivery)
    require_fields(delivery, external_article_abstract_or_full_upstream_reads=0)
    expected_disposition = ("PASS_ACTUAL_NATIVE_TERMINAL_PERSISTED_SIX_AXIS_CONTRACT_WITH_SELECTED_SELF_READBACK" if selected else
                            "PASS_ACTUAL_NATIVE_TERMINAL_PERSISTED_SIX_AXIS_CONTRACT_AND_WHOLE_SELF_READBACK")
    require_fields(runtime, disposition=expected_disposition,
                   acceptance_reopen_before_source_content=True, self_readback=case["self_readback"])
    require_fields(runtime["source_delivery"], external_targets=0, operator_supplement_read=False)
    if selected:
        require_fields(case["self_readback"], whole_assessment_command_succeeded=True, whole_assessment_model_visible=False,
                       whole_axes_model_visible_json_equals_saved=True, source_truncation_observed=False,
                       whole_selected_source_instances_and_three_interpretation_objects_and_rights_equal_saved=True)
        check_partial_redisplay(case["self_readback"]["assessment_wrapper_excerpt"], src["saved_artifact_readback"])
    else:
        require_fields(case["self_readback"], whole_assessment_model_visible_json_equals_saved=True, truncation_observed=False)
        require_fields(src["saved_artifact_readback"], assessor_model_visible_full_assessment_report_redisplay_established=True)
    require_fields(case["self_readback"],
                   all_nineteen_detail_values_model_visible=True, whole_numbered_report_model_visible_bytes_equal_saved=True,
                   whole_readback_model_visible_json_equals_saved=True, whole_completion_model_visible_json_equals_saved=True,
                   seven_saved_hash_links_verified=True, native_final_matches_saved=True, native_final_links_completion_path=True,
                   native_final_has_completion_hash=True)
    require_fields(src["saved_artifact_readback"], independent_checker_whole_saved_read=True,
                   assessor_model_visible_full_nineteen_detail_redisplay_established=True)
    require_fields(src["acceptance_order"], acceptance_saved_result_utc=clocks["acceptance_write_result_utc"],
                   acceptance_reopened_result_utc=clocks["acceptance_reopen_result_utc"],
                   full_evidence_reads_followed_reopen=True, preacceptance_source_content_observed=False)
    check_whole_source_times(case, src, saved, selected=selected)


def check_whole_source_times(case, src, saved, *, selected=False):
    """Reconcile independent clocks at their actual precision before accepting the terminal."""
    clocks = case["native_clocks"]
    delivery = case["actual_source_delivery"]
    last_delivery = "remaining_nine_result_utc" if selected else "remaining_eleven_result_utc"
    results = [delivery["first_identity_release_result_utc"], delivery[last_delivery]]
    require_fields(clocks, source_results_utc=results, native_task_complete_utc=case["native_completion_utc"],
                   measured_completion_utc=case["saved_completion_utc"], exact_outer_exit_utc="UNKNOWN",
                   exact_acceptance_file_write_utc="UNKNOWN")
    require_fields(case["scientific_startup_chronology"], native_task_started_utc=clocks["native_task_started_utc"],
                   literal_acceptance_write_call_utc=clocks["literal_acceptance_write_call_utc"],
                   acceptance_write_result_utc=clocks["acceptance_write_result_utc"],
                   acceptance_reopen_result_utc=clocks["acceptance_reopen_result_utc"],
                   first_full_source_call_utc=clocks["first_full_source_call_utc"], source_results_utc=results)
    require_fields(src["process"], native_terminal_utc=case["native_completion_utc"], outer_exit_code=0,
                   exact_outer_finish_utc="UNKNOWN", outer_receipt_recorded_utc=clocks["root_outer_receipt_utc"])
    assessment_reads = ([clocks["whole_numbered_report_and_excerpted_assessment_result_utc"],
                         clocks["whole_axes_and_selected_assessment_objects_result_utc"]] if selected else
                        [clocks["whole_assessment_self_readback_result_utc"]])
    times = [case["reservation_utc"], clocks["native_task_started_utc"], clocks["literal_acceptance_write_call_utc"],
             clocks["acceptance_write_result_utc"],
             clocks["acceptance_reopen_result_utc"], clocks["first_full_source_call_utc"], *results,
             *assessment_reads, clocks["measured_completion_utc"],
             clocks["completion_write_result_utc"], clocks["whole_completion_reopen_result_utc"],
             case["native_completion_utc"], clocks["root_outer_receipt_utc"], case["root_recorded_utc"], saved]
    observed = [utc(t) for t in times]
    require(observed == sorted(observed), "Unexpected ordinary acceptance, source or terminal order")


def combined_case_terminal(owner, task, row, control):
    """Enroll an original with one public case and a separately scoped operator registration."""
    conditional = control.get("public_return_profile") == "combined_conditional_slot_terminal"
    disposition = ("ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_OPERATOR_REGISTRATIONS_COMPLETE_SAME_SLOT_AWAITING_M1_NEUTRALS"
                   if conditional else "ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_OPERATOR_REGISTRATIONS_COMPLETE")
    require_fields(owner, task=task, classification=f"PUBLIC_TASK{task}_COMBINED_FINAL_OWNER_RETURN",
                   disposition=disposition)
    case, n = owner["case"], row["ordinal"]
    require(valid_digest(control["source_packet_sha256"]), "Invalid source packet digest")
    require_fields(case, original=n, occurrence=row["occurrence_id"], release_row_sha256=row["row_sha256"],
                   physical_release_line=n + 1, status="ACCEPTED_ORDINARY_COMPLETION_WITH_SOURCE_LIMITS",
                   preflight="ELIGIBLE_NO_COLLISION_IDENTIFIED_IN_DOCUMENTED_FINITE_SCOPE",
                   reservation="EXCLUSIVE_PREPARATION_RESERVATION_SAVED",
                   scientific_native_start="ACTUAL_NATIVE_START_VERIFIED", scientific_terminal="COMPLETE",
                   independent_scientific_result="SOURCE_ARTIFACT_AND_RUNTIME_CHECKS_PASS_WITH_RECORDED_SOURCE_LIMITS",
                   outer_exit_code=0, exact_outer_exit_utc="UNKNOWN", ordinary_completion_delta=1,
                   formal_credit_delta=0, production_credit_delta=0,
                   scientific_categories_or_private_prose_exported=False,
                   case_handoff_sha256=control["source_packet_sha256"])
    require_fields(case["assessment_scope"], axes=6, required_details=19, nonempty_required_details=19,
                   all_category_values_permitted=True, all_required_detail_keys_present=True,
                   reasons_evidence_and_uncertainty_present=True, explicit_literal_empty_details=0,
                   literal_source_blanks_preserved=True, strict_project_primary_fields_separate=True)
    require_fields(owner["boundaries"], ordinary_scientific_completions_this_case=1,
                   formal_qualified_pair_increment=0, new_paper_GET=False)
    registration = owner["operator_registration"]
    if conditional:
        require_fields(owner["boundaries"], additional_comparator_or_case_allocation=False, new_conditional_slot=False)
        require_fields(registration, task=task, classification=f"PUBLIC_TASK{task}_OPERATOR_REGISTRATION_CONSOLIDATED",
                       disposition="DATED_OPERATOR_REGISTRATIONS_COMPLETE_SAME_CONDITIONAL_SLOT_SELECTED_FOR_M1_HANDOFF_ONLY")
        require_fields(registration["increments_from_operator_registration"], scientific_assessments=0, formal=0,
                       census=0, new_source_GET=0, new_slot=0, scheduling_mutation=0)
        require_fields(case, traits_evaluated=False, source_roles=control["source_roles"])
        require(all(isinstance(case["source_roles"][name], str) and case["source_roles"][name].strip()
                    for name in ("selected_subject", "canonical_subject", "target", "assembly",
                                 "meta_configured_taxonomy", "separately_hashed_native_numeric_release")),
                "Missing source identity")
        require_fields(case["self_readback_limit"], stock_tools_reopened_parsed_compared_saved_artifacts=True,
                       independent_saved_schema_and_hash_verification=True, later_whole_store_redisplay_observed=False,
                       whole_six_axes_and_19_detail_values_model_redisplay_established=False,
                       whole_report_model_redisplay_established=False, whole_assessment_model_redisplay_established=False)
    else:
        require_fields(case, new_direct_field_paper_binding=0)
        require_fields(registration, task=task, visibility="PUBLIC_STATUS_ONLY")
        require_fields(registration["operator_delta"], new_case_allocations=0, new_scientific_reviews=0,
                       formal_credit=0, calibration_credit=0, production_credit=0,
                       GET_or_holdings_query=False, live_scheduler_mutation=False)
    source = case["actual_source_delivery"]
    groups = control["neutral_groups"]
    require(isinstance(groups, list) and groups and all(type(x["bytes"]) is int and x["bytes"] > 0
            and valid_digest(x["sha256"]) for x in groups), "Invalid source packet groups")
    require_fields(source, text_originals_delivered_whole=len(groups), source_groups=len(groups),
                   group_bytes=[x["bytes"] for x in groups], group_sha256=[x["sha256"] for x in groups],
                   exact_group_bytes_compared=True, original_truncation_observed=False,
                   recovery_required=False, publication_body_read=False, abstract_text_read=False,
                   rendered_page_read=False)
    if conditional:
        require(all(type(x["source_bytes"]) is int and 0 < x["source_bytes"] < x["bytes"] for x in groups),
                "Invalid source file sizes")
        require_fields(source, input_bytes=[x["source_bytes"] for x in groups],
                       trait_or_genome_analysis=False, source_review_repeated_extraction=False)
    else:
        require_fields(source, paper_bytes_independently_verified=False)
    boundaries = case["operational_boundaries"]
    terminal = boundaries["terminal"]
    require_fields(terminal, same_native_session_and_turn=True, native_task_complete_observed=True,
                   outer_exit_code=0, turn_completed_count=1, turn_failed_count=0,
                   native_final_equals_task_complete_last_agent_message=True,
                   native_final_binds_saved_completion_hash=True)
    audit = boundaries["command_audit"]
    require_fields(audit, case_only_scope=True, assessor_read_or_modified_runner_streams_or_final=False,
                   extra_sources_or_sessions=False)
    if conditional:
        require_fields(audit, all_decoded_exit_codes_zero=True, scientific_source_acquisition_requests=0,
                       original_source_truncation_observed=False)
        for key in ("public_calls", "public_results", "decoded_results", "additional_explicit_exit0_summaries",
                    "additional_selected_projections_without_exit_metadata"):
            require(type(audit[key]) is int and audit[key] >= 0, "Invalid command observation count")
        require(audit["public_calls"] == audit["public_results"] > 0 and audit["decoded_results"] > 0,
                "Incomplete command result accounting")
    else:
        require_fields(audit, all_exit_codes_zero=True, source_acquisition_requests=0)
    clocks = case["native_clocks"]
    require_fields(clocks, native_task_complete_utc=case["native_completion_utc"],
                   saved_completion_measured_utc=case["saved_completion_utc"],
                   first_scientific_source_result_utc=source["source_result_utc"], exact_outer_process_exit_utc="UNKNOWN")
    order = [utc(clocks[k]) for k in (
        "native_task_started_utc", "actual_prompt_utc", "exclusive_acceptance_write_result_utc",
        "acceptance_parse_hash_reopen_result_utc", "first_scientific_source_call_utc",
        "first_scientific_source_result_utc", "saved_completion_measured_utc", "completion_write_result_utc",
        "completion_parse_hash_reopen_result_utc", "native_task_complete_utc", "root_outer_completion_receipt_recorded_utc",
    )] + [utc(case["root_accepted_utc"])]
    require(order == sorted(order), "Native acceptance or terminal chronology differs")
    artifacts = case["artifact_pins"]
    require(set(artifacts) == {"ACCEPTANCE.json", "ASSESSMENT.json", "COMPLETION.json", "ISSUANCE.md",
            "NATIVE-FINAL.md", "READBACK.json", "REPORT.md", "cli.stderr", "events.jsonl"}, "Different artifact set")
    descriptors = [
        case["root_acceptance_pin"], terminal["root_outer_receipt"], owner["operator_consolidated_receipt"],
        *artifacts.values(),
    ]
    runtime_revision = "01" if conditional else "02"
    for key, suffix in (
        ("source_artifact_readback", f"SOURCE-ARTIFACT-COMPLETION-{n}-01.json"),
        ("independent_runtime_readback", f"ACTUAL-TERMINAL-{n}-INDEPENDENT-{runtime_revision}.json"),
    ):
        receipt = case[key]
        require(Path(receipt["path"]).name == f"PUBLIC-TASK{task}-{suffix}", "Wrong independent receipt role")
        descriptors.append(receipt)
    require(all(type(r["bytes"]) is int and r["bytes"] > 0 and valid_digest(r["sha256"]) for r in descriptors)
            and len({r["sha256"] for r in descriptors}) == len(descriptors),
            "Invalid or repeated artifact descriptor")
    require_fields(case, source_extent_by_reader=control["reading_attribution"])
    scope_keys = ("source_roles", "self_readback_limit") if conditional else (
        "immediate_field_source", "new_direct_field_paper_binding")
    keys = ("original", "status", "native_completion_utc", "outer_exit_code", "exact_outer_exit_utc",
            "assessment_scope", "independent_scientific_result", "source_artifact_readback",
            "independent_runtime_readback", "actual_source_delivery", "source_extent_by_reader",
            "source_limits", *scope_keys, "native_clocks",
            "retained_runtime_limits", "artifact_pins", "ordinary_completion_delta", "formal_credit_delta",
            "production_credit_delta")
    return {
        **{key: case[key] for key in keys},
        **({"command_audit": audit} if conditional else {}),
        "physical_identity": {k: row[k] for k in IDENTITY},
        "root_acceptance_receipt": case["root_acceptance_pin"],
        "outer_receipt": terminal["root_outer_receipt"],
    }


def combined_source_notes(owner, task, row, control, fields):
    """Validate an ordinary terminal and keep the administrative registrations separate."""
    n = row["ordinal"]
    grouped = control.get("public_return_profile") == "grouped_source_scopes_terminal"
    direct = control.get("public_return_profile") == "direct_source_scopes_terminal"
    disposition = ("ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_THREE_OPERATOR_SOURCE_SCOPES_REGISTERED" if grouped
                   else "ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_TWO_OPERATOR_SOURCE_NOTES_REGISTERED")
    if direct:
        disposition = "ONE_ORDINARY_SIX_AXIS_COMPLETION_ACCEPTED_AND_TWO_OPERATOR_SCOPES_REGISTERED"
    require_fields(owner, task=task, classification=f"PUBLIC_TASK{task}_COMBINED_FINAL_OWNER_RETURN",
                   disposition=disposition)
    require_fields(owner["boundaries"], new_ordinary_completions=1, formal_qualified_pair_increment=0,
                   new_paper_GET=False, other_case_or_comparator_allocation=False, blind_input_or_contact=False)
    case = owner["case"]
    require_fields(case, original=n, physical_release_line=n + 1, occurrence=row["occurrence_id"],
                   release_row_sha256=row["row_sha256"], status="ACCEPTED_ORDINARY_COMPLETION_WITH_SOURCE_LIMITS",
                   preflight="ELIGIBLE_NO_COLLISION_IDENTIFIED_IN_DOCUMENTED_FINITE_SCOPE",
                   reservation="EXCLUSIVE_PREPARATION_RESERVATION_SAVED",
                   scientific_native_start="ACTUAL_NATIVE_START_VERIFIED", scientific_terminal="COMPLETE",
                   independent_result="SOURCE_ARTIFACT_AND_RUNTIME_CHECKS_PASS_WITH_RECORDED_LIMITS",
                   exact_outer_exit_utc="UNKNOWN", outer_exit_code=0, ordinary_completion_delta=1,
                   formal_credit_delta=0, production_credit_delta=0, scientific_categories_or_private_prose_exported=False,
                   case_handoff_sha256=control["source_packet_sha256"], neutral_manifest_sha256=control["neutral_manifest_sha256"],
                   source_extent_by_reader=control["reading_attribution"], source_roles=control["source_roles"])
    require(all(valid_digest(control[k]) for k in ("source_packet_sha256", "neutral_manifest_sha256")),
            "Invalid packet or neutral manifest digest")
    if direct:
        check_direct_delivery(owner, case, control, fields)
    elif grouped:
        check_grouped_delivery(owner, case, control, fields)
    else:
        check_separate_delivery(owner, case, control, fields)
    terminal = case["operational_boundaries"]["terminal"]
    audit = case["operational_boundaries"]["command_counts" if direct else "command_audit"]
    artifacts = case["artifact_pins"]
    require(set(artifacts) == {"ACCEPTANCE.json", "ASSESSMENT.json", "COMPLETION.json", "ISSUANCE.md",
            "NATIVE-FINAL.md", "READBACK.json", "REPORT.md", "cli.stderr", "events.jsonl"}, "Different artifact set")
    descriptors = [case["root_acceptance_pin"], *artifacts.values()]
    if not direct:
        descriptors.append(terminal["root_outer_receipt"])
    for key, suffix in (("source_artifact_readback", f"SOURCE-ARTIFACT-COMPLETION-{n}-01.json"),
                        ("independent_runtime_readback", f"ACTUAL-TERMINAL-{n}-INDEPENDENT-01.json")):
        receipt = case[key]
        require(Path(receipt["path"]).name == f"PUBLIC-TASK{task}-{suffix}", "Wrong independent receipt")
        descriptors.append(receipt)
    expected = control["operator_notes"]
    if direct:
        descriptors.extend(direct_registrations(owner, task, expected))
    elif grouped:
        descriptors.extend(check_scope_registrations(owner, task, n, expected))
    else:
        descriptors.extend(check_source_notes(owner, task, n, expected))
    require(all(type(r["bytes"]) is int and r["bytes"] > 0 and valid_digest(r["sha256"]) for r in descriptors)
            and len({r["sha256"] for r in descriptors}) == len(descriptors), "Invalid or repeated receipt descriptor")
    keys = ("original", "status", "native_completion_utc", "root_accepted_utc", "outer_exit_code", "exact_outer_exit_utc",
            "assessment_scope", "independent_result", "source_artifact_readback", "independent_runtime_readback",
            "actual_source_delivery", "source_extent_by_reader", "source_limits", "source_roles", "self_readback_limit",
            "native_clocks", "retained_runtime_limits", "artifact_pins", "ordinary_completion_delta", "formal_credit_delta", "production_credit_delta")
    return {**{k: case[k] for k in keys}, "physical_identity": {k: row[k] for k in IDENTITY},
            "command_audit": audit, "terminal": terminal, "root_acceptance_receipt": case["root_acceptance_pin"],
            **({} if direct else {"outer_receipt": terminal["root_outer_receipt"]}), "operator_note_receipts": expected}


def direct_registrations(owner, task, expected):
    notes = owner["operator_source_uptakes"]
    require(len(notes) == len(expected) == 2, "Different registration count")
    descriptors = []
    for note, ref, marker, roles, credits in zip(notes, expected,
            ("EXPLICITLY_PUBLIC_OPERATOR_REGISTRATION", "EXPLICITLY_PUBLIC_OPERATOR_SOURCE_IDENTITY_REGISTRATION"),
            (("receipt",), ("receipt", "owner_readback")),
            (("scientific_reviews", "formal_credit", "calibration", "production", "source_acquisition", "scheduler_mutations"),
             ("source_acquisitions", "new_physical_originals", "field_paper_bindings", "scientific_reviews",
              "formal", "calibration", "production", "census", "scheduler_mutations")), strict=True):
        require(set(note) == {"owner_record", *roles} and set(ref) == set(roles), "Different registration roles")
        record = note["owner_record"]
        require_fields(record, task=task, classification=marker, increments=dict.fromkeys(credits, 0))
        for role in roles:
            pin = note[role]
            basename = Path(pin["path"]).name
            require(basename.startswith(f"PUBLIC-TASK{task}-"), "Wrong registered receipt task")
            require_fields(ref[role], filename=basename, sha256=pin["sha256"])
            descriptors.append(pin)
    require(len({p["path"] for p in descriptors}) == len(descriptors), "Repeated operator path")
    return descriptors


def check_direct_delivery(owner, case, control, fields):
    files = control["neutral_files"]
    require(len(files) == 14 and all(type(p["bytes"]) is int and p["bytes"] > 0 and valid_digest(p["sha256"])
            for p in files.values()), "Invalid registered neutral file")
    require(all(re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*", name) for name in files),
            "Invalid neutral member name")
    manifest = "".join(f"{files[name]['sha256']}  neutral/{name}\n" for name in sorted(files))
    require_fields(case, neutral_manifest_sha256=hashlib.sha256(manifest.encode()).hexdigest())
    require_fields(case, neutral_release_file_sha256=files[control["neutral_release_filename"]]["sha256"])
    require_fields(files[control["neutral_header_filename"]], sha256=HEADER)
    require_fields(case["assessment_scope"], axes=6, required_details=19, nonempty_detail_values=19,
                   all_category_values_permitted=True, all_required_detail_keys_present=True,
                   strict_model_project_convention_and_primary_relation_fields_separate=True)
    require_fields(case["source_roles"], primary_source=fields[b"primary_knowledge_source"].decode(),
                   released_relation=" ".join(fields[k].decode() for k in (b"subject", b"predicate", b"object")),
                   release_and_producer_publications=fields[b"publications"].decode(), operator_paper_access_separate_from_assessor=True,
                   M1_or_operator_notes_in_assessor_inputs=False, extra_PDF_or_model_added=False)
    extent = case["source_extent_by_reader"]
    require_fields(extent["preparation-worker-01"], whole_files=len(files), source_bytes=sum(p["bytes"] for p in files.values()),
                   all_exact=True, original_source_truncation=False)
    paper = extent["preparation_operator_paper"]
    require_fields(paper, whole_column_or_page=False, rendered_page=False, abstract=False, whole_article=False,
                   in_assessor_inputs=False)
    require(valid_digest(paper["source_object_sha256"]) and type(paper["matched_text_lines"]) is int
            and paper["matched_text_lines"] > 0, "Invalid preparer paper extent")
    delivery = case["actual_source_delivery"]
    size = sum(p["bytes"] for p in files.values())
    require(isinstance(delivery["scope"], str) and re.search(rf"\b{size} source bytes\.$", delivery["scope"]),
            "Assessor source byte extent differs")
    require_fields(delivery, direct_cat_results=len(files), whole_exact_file_comparisons=len(files),
                   source_truncations=0, source_recovery_required=False, article_abstract_pdf_image_read=False,
                   external_source_targets_accessed=0, additional_positive_sources=0)
    limits = case["self_readback_limit"]
    require_fields(limits, whole_assessment_json_equals_saved=True, whole_numbered_report_equals_saved=True,
                   whole_readback_json_equals_saved=True, whole_completion_json_equals_saved=True,
                   all_six_axes_nineteen_details_in_delivered_assessment=True, original_truncation=False,
                   native_final_links_completion_path=True, native_final_has_completion_hash=False)
    operational = case["operational_boundaries"]
    require_fields(operational, acceptance_before_source=True, full_operational_compliance=True)
    require_fields(operational["terminal"], native_task_complete_observed=True, root_outer_exit_code=0, events_turn_completed=1,
                   events_turn_failed=0, exact_outer_exit_utc="UNKNOWN", native_final_saved_and_matches_actual_final=True)
    counts = operational["command_counts"]
    require(all(type(counts[k]) is int and counts[k] > 0 for k in ("calls", "numeric_results")), "Invalid result count")
    require_fields(counts, public_results=counts["calls"], exit0=counts["numeric_results"], inputs=len(files), axes=6,
                   details=19, nonempty_details=19, output_files=len(case["artifact_pins"]))
    clocks = case["native_clocks"]
    require_fields(clocks, first_source_call_utc=delivery["call_utc"], fourteen_source_results_utc=delivery["result_utc"],
                   whole_assessment_and_report_self_readback_result_utc=limits["assessment_report_result_utc"],
                   measured_completion_clock_utc=case["saved_completion_utc"], native_task_complete_utc=case["native_completion_utc"],
                   exact_outer_exit_utc="UNKNOWN")
    times = [utc(clocks[k]) for k in ("native_task_started_utc", "actual_prompt_utc", "acceptance_write_result_utc",
             "acceptance_reopen_result_utc", "first_source_call_utc", "fourteen_source_results_utc",
             "whole_assessment_and_report_self_readback_result_utc", "measured_completion_clock_utc", "completion_write_result_utc",
             "completion_reopen_hash_result_utc", "native_task_complete_utc", "root_outer_receipt_utc")]
    times.extend([utc(case["root_accepted_utc"]), utc(owner["saved_utc"])])
    require(times == sorted(times), "Unexpected public event order")


def check_source_notes(owner, task, n, expected):
    descriptors = []
    notes = owner["operator_source_uptakes"]
    require(isinstance(notes, list) and isinstance(expected, list) and len(notes) == len(expected) == 2
            and len({r["original"] for r in expected}) == 2 and n in {r["original"] for r in expected},
            "Expected two distinct operator notes including this original")
    for note, ref in zip(notes, expected, strict=True):
        record, receipt = note["owner_record"], note["receipt"]
        require(type(ref["original"]) is int and ref["original"] > 0
                and Path(receipt["path"]).name == ref["filename"], "Invalid operator original or receipt")
        require_fields(receipt, sha256=ref["sha256"])
        require_fields(record, original=ref["original"], task=task, visibility="PUBLIC_OPERATOR_METADATA_ONLY",
                       disposition="ADDITIVE_M1_SOURCE_NOTE_REGISTERED_TO_EXISTING_SOURCE_OWNER")
        require_fields(record["owner"], new_case_allocation=False)
        require_fields(record["credits_added"], scientific=0, formal=0, calibration=0, production=0)
        require_fields(record["preservation"], existing_science_unchanged=True, operator_note_in_assessor_inputs=False,
                       new_positive_sources_added=0, new_assessments_from_this_uptake=0)
        descriptors.append(receipt)
    return descriptors


def check_separate_delivery(owner, case, control, fields):
    require_fields(case["source_roles"], primary_source=fields[b"primary_knowledge_source"].decode(),
                   selected_taxon=fields[b"subject"].decode(), retained_property=fields[b"object"].decode(),
                   release_and_producer_publications=fields[b"publications"].decode(), M1_notes_in_assessor_positive_inputs=False)
    require_fields(case["assessment_scope"], axes=6, required_details=19, nonempty_required_details=19,
                   all_category_values_permitted=True, all_required_detail_keys_present=True,
                   reasons_evidence_and_uncertainty_present=True, explicit_literal_empty_details=0,
                   literal_source_blanks_preserved=True, strict_project_primary_fields_separate=True)
    groups = control["neutral_groups"]
    require(isinstance(groups, list) and groups and len({g["sha256"] for g in groups}) == len(groups)
            and all(valid_digest(g["sha256"]) and type(g["bytes"]) is int and g["bytes"] > 0 for g in groups),
            "Invalid neutral file descriptors")
    require_fields(case, neutral_release_file_sha256=groups[0]["sha256"])
    require_fields(case["actual_source_delivery"], text_originals_delivered_whole=len(groups), source_groups=len(groups),
                   source_bytes=sum(g["bytes"] for g in groups), group_bytes=[g["bytes"] for g in groups],
                   group_sha256=[g["sha256"] for g in groups], exact_group_bytes_compared=True,
                   original_truncation_observed=False, recovery_required=False, publication_body_read=False,
                   abstract_text_read=False, rendered_page_read=False, assembly_analysis=False, source_review_repeated_extraction=False)
    require_fields(case["self_readback_limit"], whole_assessment_json_equal=True, whole_report_numbered_text_equal=True,
                   whole_readback_json_equal=True, whole_completion_json_equal=True, full_axes_and_19_detail_values_delivered=True,
                   original_truncation_observed=False)
    terminal = case["operational_boundaries"]["terminal"]
    require_fields(terminal, same_native_session_and_turn=True, native_task_complete_observed=True,
                   outer_exit_code=0, turn_completed_count=1, turn_failed_count=0,
                   native_final_equals_task_complete_last_agent_message=True,
                   native_final_links_saved_completion=True, native_final_quotes_completion_hash=False)
    clocks = case["native_clocks"]
    require_fields(clocks, native_task_complete_utc=case["native_completion_utc"],
                   saved_completion_measured_utc=case["saved_completion_utc"],
                   seven_source_results_utc=case["actual_source_delivery"]["source_result_utc"],
                   whole_assessment_report_self_readback_result_utc=case["self_readback_limit"]["model_visible_whole_readback_result_utc"],
                   exact_outer_process_exit_utc="UNKNOWN")
    order = [utc(clocks[k]) for k in ("native_task_started_utc", "actual_prompt_utc", "acceptance_write_result_utc",
             "acceptance_reopen_result_utc", "first_source_call_utc", "seven_source_results_utc",
             "whole_assessment_report_self_readback_result_utc", "saved_completion_measured_utc", "completion_write_result_utc",
             "completion_parse_hash_reopen_result_utc", "native_task_complete_utc", "root_outer_exit_observed_utc",
             "root_outer_completion_receipt_recorded_utc")] + [utc(case["root_accepted_utc"]), utc(owner["saved_utc"])]
    require(order == sorted(order), "Different readback or terminal chronology")
    audit = case["operational_boundaries"]["command_audit"]
    require_fields(audit, case_only_scope=True, stock_commands_and_literal_writes_only=True,
                   all_decoded_exit_codes_zero=True, original_source_or_self_readback_truncation_observed=False,
                   assessor_read_or_modified_runner_streams_or_final=False, extra_sources_or_sessions=False, scientific_source_acquisition_requests=0)
    require(all(type(audit[k]) is int and audit[k] > 0 for k in ("public_calls", "public_results", "decoded_results"))
            and audit["public_calls"] == audit["public_results"], "Incomplete public command accounting")


def check_scope_registrations(owner, task, n, expected):
    notes = owner["operator_source_uptakes"]
    require(isinstance(expected, list) and isinstance(notes, list) and len(expected) == len(notes) == 3,
            "Expected one case note and two administrative registrations")
    descriptors = []
    for index, (note, ref) in enumerate(zip(notes, expected, strict=True)):
        record = note["owner_record"]
        require_fields(record, task=task)
        if index == 0:
            require_fields(record, original=n, status="ADDITIVE_M1_OPERATOR_NOTE_REGISTERED",
                           visibility="PUBLIC_OPERATOR_SOURCE_UPTAKE_ONLY")
            require_fields(record["credits_added"], scientific=0, formal=0, calibration=0, production=0)
            require_fields(record["frozen_scientific_boundary"], neutral_files=6, all_neutral_bytes_preserved=True,
                           operator_supplement_added_to_assessor_inputs=False, extra_PDF_or_model_added=False,
                           M1_reading_inherited_by_preparer_or_assessor=False, scientific_categories_prescribed=False,
                           reservation_or_dispatch_performed=False)
        else:
            require_fields(record, classification="EXPLICITLY_PUBLIC_OPERATOR_SOURCE_ACCOUNTING_REGISTRATION",
                           status="REGISTERED_SAVED_METADATA_WITH_STATED_LIMITS", external_delivery_performed=False)
            require_fields(record["increments"], source_acquisitions=0, source_field_mappings=0, scientific_reviews=0, formal=0,
                           calibration=0, production=0, census=0, scheduler_mutations=0)
        for key in ("receipt", "owner_readback"):
            receipt = note[key]
            require_fields(ref[key], filename=Path(receipt["path"]).name, sha256=receipt["sha256"])
            descriptors.append(receipt)
    require(len({r["path"] for r in descriptors}) == len(descriptors), "Repeated administrative receipt path")
    return descriptors


def check_grouped_delivery(owner, case, control, fields):
    relation = " ".join(fields[k].decode() for k in (b"subject", b"predicate", b"object"))
    require_fields(case["source_roles"], primary_source=fields[b"primary_knowledge_source"].decode(),
                   released_relation=relation, release_and_producer_publications=fields[b"publications"].decode(),
                   retained_paper_locator_is_personal_reading=False, M1_operator_notes_in_assessor_inputs=False,
                   extra_PDF_or_model_added=False)
    require_fields(case["assessment_scope"], axes=6, required_details=19, nonempty_detail_values=19,
                   all_category_values_permitted=True, all_required_detail_keys_present=True,
                   strict_model_project_convention_and_primary_relation_fields_separate=True)
    files = control["neutral_files"]
    require(len(files) == 6 and len({f["sha256"] for f in files.values()}) == 6 and
            all(type(f["bytes"]) is int and f["bytes"] > 0 and valid_digest(f["sha256"]) for f in files.values()),
            "Invalid neutral files")
    require_fields(case, neutral_release_file_sha256=files[control["neutral_release_filename"]]["sha256"])
    delivery = case["actual_source_delivery"]
    require_fields(delivery, source_truncations=0, source_recovery_required=False, article_abstract_pdf_image_read=False,
                   upstream_whole_tables_generator_model_authorities_read=False, additional_positive_sources=0)
    first, last = delivery["groups"]
    names = first["files"] + last["files"]
    require(len(first["files"]) == 2 and len(last["files"]) == 4 and set(names) == set(files),
            "Incomplete grouped source delivery")
    for group in (first, last):
        require_fields(group, source_bytes=sum(files[name]["bytes"] for name in group["files"]), whole_exact=True)
    limits = case["self_readback_limit"]
    require_fields(limits, whole_assessment_and_report_successfully_reopened_into_tool_storage=True,
                   whole_assessment_or_report_redisplayed_to_model_by_that_call=False,
                   compact_reopen_summaries_equal_saved_representations=True,
                   later_actual_access_rights_and_report_lines23_to_end_equal_saved=True,
                   assessment_19_detail_values_full_redisplay_established=False, whole_completion_reopened_to_model=True,
                   independent_post_terminal_saved_json_parsed_and_checked=True, original_truncation_observed=False)
    require(type(limits["later_raw_text_bytes"]) is int and limits["later_raw_text_bytes"] > 0
            and valid_digest(limits["later_raw_text_sha256"]), "Invalid limited redisplay measurement")
    terminal = case["operational_boundaries"]["terminal"]
    require_fields(terminal, same_native_session_and_turn=True, native_task_complete_observed=True,
                   outer_exit_code=0, turn_completed_count=1, turn_failed_count=0,
                   native_final_equals_task_complete_last_agent_message=True, native_final_links_saved_completion=True,
                   native_final_quotes_completion_hash=True)
    clocks = case["native_clocks"]
    require_fields(clocks, first_source_call_utc=first["call_utc"], first_two_source_results_utc=first["result_utc"],
                   remaining_four_source_results_utc=last["result_utc"], native_task_complete_utc=case["native_completion_utc"],
                   model_visible_access_rights_and_report_suffix_result_utc=limits["later_raw_text_result_utc"],
                   saved_completion_measured_utc=case["saved_completion_utc"], exact_outer_process_exit_utc="UNKNOWN",
                   separately_measured_root_outer_poll_utc="UNKNOWN")
    stamps = [clocks[k] for k in ("native_task_started_utc", "actual_prompt_utc", "acceptance_write_result_utc",
                                  "acceptance_reopen_result_utc", "first_source_call_utc", "first_two_source_results_utc")]
    stamps += [last["call_utc"], last["result_utc"]]
    stamps += [clocks[k] for k in ("stored_assessment_report_reopen_summary_result_utc",
               "model_visible_access_rights_and_report_suffix_result_utc", "saved_completion_measured_utc",
               "completion_write_result_utc", "completion_parse_hash_reopen_result_utc", "native_task_complete_utc",
               "root_outer_completion_receipt_recorded_utc")]
    times = [utc(stamp) for stamp in [*stamps, case["root_accepted_utc"], owner["saved_utc"]]]
    require(times == sorted(times), "Unexpected order of grouped delivery and terminal")
    audit = case["operational_boundaries"]["command_audit"]
    require_fields(audit, case_only_scope=True, stock_commands_and_literal_writes_only=True,
                   assessor_read_or_modified_runner_streams_or_final=False, extra_sources_or_sessions=False,
                   scientific_source_acquisition_requests=0)
    count_keys = ("public_calls", "public_results", "decoded_full_result_objects", "additional_compact_exit0_summaries",
                  "additional_raw_text_result_exit0_branch", "underlying_command_invocations")
    require(all(type(audit[k]) is int and audit[k] > 0 for k in count_keys) and audit["public_calls"] == audit["public_results"]
            and sum(audit[k] for k in count_keys[2:5]) == audit["underlying_command_invocations"],
            "Incomplete command result accounting")
    require_fields(audit, **{f"all{audit['decoded_full_result_objects']}_numeric_exit_codes_zero": True})


def indexed_terminal_completion(owner, task, row):
    """Verify separately indexed runtime and source receipts with inline public observations."""
    case = owner["case"]
    ordinal = row["ordinal"]
    require_fields(owner, visibility="PUBLIC", task=task)
    require_fields(
        case,
        ordinal=ordinal,
        physical_release_line=ordinal + 1,
        identity={k: row[k] for k in ("occurrence_id", "row_sha256")},
        scope_count=1,
        six_axis_count=6,
        required_detail_count=19,
        status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_LIMITS",
        scientific_categories_and_reasoning=(
            "Remain in unchanged private case artifacts; not exported in this public return."
        ),
        scientific_approval=False,
        cumulative_totals="NOT_RECOMPUTED",
        credits_added=dict.fromkeys(
            ("scientific", "formal", "calibration", "production", "quoted_words"), 0
        ),
    )
    require_fields(
        owner["preservation"],
        prior_cases_and_frozen_inputs_unchanged=True,
        additional_cases_or_comparators_assigned=0,
        global_accounting_rerun=False,
        formal_calibration_production_credits_added=0,
        new_quote_words=0,
        new_acquisitions=0,
    )
    require_fields(
        case["source_contract"],
        categorical_axes=6,
        required_nonempty_details=19,
        allowed_categories_checked=True,
        saved_category_readback_matches=True,
        release_fields=30,
        saved_hash_links_verified=7,
    )
    require_fields(
        case["saved_schema_and_preservation"],
        six_allowed_axis_categories_and19_nonempty_named_details=True,
        category_values_exported=False,
        seven_saved_artifact_hash_entries_match=True,
        nine_expected_output_files_only=True,
        literal_saved_artifacts_match_original_write_calls=True,
    )
    extent = case["actual_reader_extent"]["assessor"]
    require_fields(
        extent,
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
    )
    require_fields(
        case["actual_reader_extent"]["preparation"],
        metadata_only=True,
        publication_or_genome_analysis=False,
    )
    delivered = extent["staged_files_delivered_whole"]
    require(type(delivered) is int and delivered > 0, "Missing staged input extent")
    require_fields(
        case["source_input_preservation"],
        positive_files=delivered,
        all_current_pins_match=True,
        input_or_control_mutation=False,
    )
    section = owner["source321_registration"]
    detail = section["actual_registration_details"]
    require_fields(
        section, new_reviews_from_inventories=0, new_acquisitions=0, scheduler_mutation=False
    )
    require_fields(
        detail,
        task=task,
        visibility="PUBLIC",
        owner=section["owner"],
        new_assessments=0,
        acquisitions=0,
        scheduler_mutation=False,
        assessor_input_changes=False,
        credits_added=dict.fromkeys(("scientific", "formal", "calibration", "production"), 0),
    )
    require(
        "items" not in section
        and not any(k in detail for k in ("formal_credit", "new_acquisitions")),
        "Mixed registration formats",
    )
    pairs = {}
    for name, item in detail["items"].items():
        require_fields(item, status="REGISTERED_SAVED_SOURCE_METADATA")
        pairs[name] = {"registration": item["uptake"], "owner_readback": item["owner_readback"]}
    check_registration_count(
        dict(
            owner,
            source321_registration=dict(
                section,
                items=pairs,
                actual_registration_details=dict(
                    detail,
                    formal_credit=detail["credits_added"]["formal"],
                    new_acquisitions=detail["acquisitions"],
                ),
            ),
        ),
        indexed=True,
    )
    return indexed_ordinary_details(owner, task, row)


def check_separate_registrations(owner, task):
    require(not {"revision", "public_receipt_correction", "census224_registration"}.intersection(owner),
            "Mixed corrected and original return")
    require_fields(owner["preservation"], census_original_increment_from_source_inventories=0)
    sections = owner["source321_registrations"]
    require(isinstance(sections, dict) and sections, "Missing separate registrations")
    paths, digests = set(), set()
    for section in sections.values():
        pair = section["receipts"]
        require(isinstance(pair, list) and len(pair) == 2, "Missing registration receipt pair")
        prefix = f"PUBLIC-TASK{task}-"
        base = None
        for descriptor, role in zip(pair, ("UPTAKE", "OWNER-READBACK"), strict=True):
            name = Path(descriptor["path"]).name
            suffix = f"-321-{role}-01.json"
            require(name.startswith(prefix) and name.endswith(suffix)
                    and type(descriptor["bytes"]) is int and descriptor["bytes"] > 0
                    and valid_digest(descriptor["sha256"]) and descriptor["sha256"] not in digests
                    and descriptor["path"] not in paths,
                    "Invalid separate registration descriptor")
            paths.add(descriptor["path"])
            digests.add(descriptor["sha256"])
            section_name = name.removeprefix(prefix).removesuffix(suffix)
            require(section_name and (base is None or base == section_name), "Unpaired registration receipts")
            base = section_name


def revised_indexed_terminal(owner, task, row, *, separate=False):
    """Enroll an indexed public return with either revised or standalone administrative receipts."""
    case = owner["case"]
    n = row["ordinal"]
    require_fields(owner, visibility="PUBLIC", task=task,
                   state="ONE_ORDINARY_CASE_COMPLETE_AND_SEPARATE_OPERATOR_REGISTRATIONS_COMPLETE")
    if separate:
        check_separate_registrations(owner, task)
    else:
        require_fields(owner, revision=2)
        correction = owner["public_receipt_correction"]
        require_fields(correction, scientific_artifacts_results_and_pins_changed=False,
                       prior_return_and_delivery_receipts_preserved=True)
        require(valid_digest(correction["supersedes_sha256"]), "Missing superseded return pin")
        require_fields(owner["census224_registration"], new_originals=0, new_reviews=0)
    require_fields(case, ordinal=n, physical_release_line=n + 1,
                   identity={k: row[k] for k in ("occurrence_id", "row_sha256")},
                   ordinary_assessments_completed_this_intake=1, six_axis_count=6,
                   required_detail_count=19, scientific_approval=False,
                   scientific_categories_and_reasoning=(
                       "Retained in unchanged private case artifacts; not exported in this public return."
                   ), cumulative_totals="NOT_RECOMPUTED", formal_calibration_production_credit=0,
                   status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_LIMITS")
    require_fields(owner["preservation"], prior_cases_frozen_inputs_and_assessor_depth_unchanged=True,
                   extra_cases_or_comparators=0, global_accounting_rerun=False,
                   formal_calibration_production_credit=0, new_quote_words=0,
                   new_acquisitions=0, source_maps_add_no_reviews=True, canonical_save=False)
    require_fields(case["source_contract"], axes=6, required_nonempty_details=19,
                   release_fields=30, categories_allowed=True)
    source = case["actual_reader_extent"]
    input_pins, control_pins = case["input_sha256"], case["control_sha256"]
    inputs, controls = len(input_pins), len(control_pins)
    require(inputs > 0 and controls > 0 and all(
        valid_digest(v) for pins in (input_pins, control_pins) for v in pins.values()
    ), "Missing input or control pins")
    require_fields(case["saved_schema_and_preservation"],
                   six_allowed_axis_categories_and19_nonempty_named_details=True,
                   actual_axis_details_are_direct_named_fields=True,
                   category_values_exported=False, seven_saved_artifact_hash_entries_match=True,
                   nine_expected_output_files_only=True,
                   **{f"all{inputs}_positive_inputs_and{controls}_controls_unchanged": True})
    require_fields(source["preparation"], whole_supplied_files=inputs, article_pages=0,
                   abstract_characters=0, images=0, source_enrichment=False)
    assessor = source["assessor"]
    groups = assessor["group_token_counts"]
    require(isinstance(groups, list) and groups and all(type(v) is int and v > 0 for v in groups),
            "Invalid source group counts")
    require_fields(assessor, whole_files_compared=inputs, source_groups=len(groups),
                   original_truncation_observed=False, recovery_required=False)
    if separate:
        require_fields(source["preparation"], original_scientific_source_truncation_observed=False)
        require_fields(source, M1=(
            "Complete publisher-rendered abstract reading is M1-attributed. Prep and assessor read only "
            "supplied reading-report/concordance metadata, not abstract or article bytes."
        ))
        require("original_truncation_observed" not in source["preparation"]
                and "numbered_source_text_matches_frozen_files" not in assessor
                and "supplied_fragments_do_not_establish_full_upstream_reading" not in assessor,
                "Mixed source extent forms")
        require_fields(assessor, original_group_bytes_match_frozen_files=True,
                       supplied_files_do_not_establish_full_upstream_reading=True)
        sizes = assessor["group_bytes"]
        require(isinstance(sizes, list) and len(sizes) == len(groups)
                and all(type(v) is int and v > 0 for v in sizes), "Invalid source group bytes")
        reading_limit = ("No publisher page, abstract transcription, index, paper body, image or linked "
                         "catalogue was inspected by the assessor.")
    else:
        require_fields(source["preparation"], original_truncation_observed=False)
        require_fields(assessor, numbered_source_text_matches_frozen_files=True,
                       supplied_fragments_do_not_establish_full_upstream_reading=True)
        reading_limit = "No article, abstract, publisher image, strain record or independent experiment was inspected."
    require(utc(case["actual_start_utc"]) <= utc(assessor["first_source_call_utc"])
            <= utc(assessor["first_source_result_utc"]) <= utc(case["saved_completion_utc"])
            and isinstance(source["assessor_limits"], list) and source["assessor_limits"],
            "Missing or inconsistent source observation")
    require(reading_limit in source["assessor_limits"], "Missing documented personal reading limit")
    require(set(case) <= INDEXED_CASE_FIELDS, "Unexpected public case fields on corrected return")
    indexed = owner["public_receipts"]
    metadata = owner["metadata_root_readback"]
    require(isinstance(metadata, dict) and type(metadata.get("bytes")) is int
            and metadata["bytes"] > 0 and valid_digest(metadata.get("sha256"))
            and isinstance(metadata.get("path"), str)
            and Path(metadata["path"]).name == f"PUBLIC-TASK{task}-SOURCE-REGISTRATION-CONSOLIDATION-01.json",
            "Invalid administrative readback receipt")
    for key, descriptor in (("runtime", case["runtime_independent"]),
                            ("source", case["source_independent"]), ("metadata", metadata)):
        require_fields(indexed, **{key: descriptor})
    return indexed_ordinary_details(owner, task, row)


INDEXED_CASE_FIELDS = {
    "ordinal", "physical_release_line", "identity", "owners", "preflight", "preflight_scope",
    "reservation_utc", "reservation_sha256", "clearance_sha256", "ready_utc", "ready_sha256",
    "scientific_native_thread", "scientific_outer_session", "actual_start_utc",
    "native_completion_utc", "saved_completion_utc", "outer", "model_controls", "status",
    "six_axis_count", "required_detail_count", "ordinary_assessments_completed_this_intake",
    "cumulative_totals", "output_pins", "actual_reader_extent", "input_sha256", "control_sha256",
    "runtime_independent", "source_independent", "runtime_checks", "saved_schema_and_preservation",
    "source_contract", "retained_advisories_and_limits", "scientific_categories_and_reasoning",
    "scientific_approval", "formal_calibration_production_credit",
}


def literal_detail_completion(owner, task, row, control, released_object):
    """Check a retained literal empty label, scoped source deviation and separate metadata registration."""
    case = owner["case"]
    ordinal = row["ordinal"]
    require(set(case) <= INDEXED_CASE_FIELDS | {
        "literal_empty_detail", "procedural_deviations", "exact_row_fields", "source_process_limits",
        "runtime_pass_scope", "source_disposition",
    }, "Unexpected public fields on literal-detail return")
    require("required_nonempty_details" not in case["source_contract"]
            and "six_allowed_axis_categories_and19_nonempty_named_details" not in case["saved_schema_and_preservation"],
            "Conflicting literal-detail formats")
    require_fields(owner, visibility="PUBLIC", task=task,
                   state="ONE_ORDINARY_CASE_COMPLETE_AND_SEPARATE_SOURCE_REGISTRATION_COMPLETE")
    require_fields(case, ordinal=ordinal, physical_release_line=ordinal + 1,
                   identity={k: row[k] for k in ("occurrence_id", "row_sha256")},
                   ordinary_assessments_completed_this_intake=1, six_axis_count=6,
                   required_detail_count=19, scientific_approval=False,
                   formal_calibration_production_credit=0, cumulative_totals="NOT_RECOMPUTED",
                   status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_AND_PROCESS_LIMITS",
                   source_disposition="BOUNDED_COMPLETED_SOURCE_ARTIFACT_CORRESPONDENCE_WITH_DISCLOSED_PROCESS_DEVIATION",
                   scientific_categories_and_reasoning=(
                       "Retained in unchanged private case artifacts; not exported in this public return."))
    require_fields(owner["preservation"], prior_cases_frozen_inputs_and_assessor_depth_unchanged=True,
                   extra_cases=0, new_acquisitions=0, new_quote_words=0, source_registration_adds_no_reviews=True,
                   scientific_approval=False, canonical_save=False, formal_calibration_production_credit=0)
    require_fields(case["source_contract"], axes=6, required_detail_keys=19, nonempty_detail_values=18,
                   literal_empty_label_preserved=True, required_keys_complete=True, categories_allowed=True)
    prefix, separator, local_id = released_object.partition(":")
    require(separator and local_id and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", prefix),
            "Released object lacks a namespace for the literal label")
    require_fields(case, literal_empty_detail=(
        f"{prefix.upper()} endpoint label is preserved empty with explanatory uncertainty;19 keys,18 nonempty values."
    ))
    inputs, controls = case["input_sha256"], case["control_sha256"]
    require(isinstance(inputs, dict) and inputs and isinstance(controls, dict) and controls
            and all(valid_digest(v) for pins in (inputs, controls) for v in pins.values()),
            "Invalid frozen input inventory")
    require_fields(case["saved_schema_and_preservation"], category_values_exported=False,
                   six_allowed_axis_categories_and19_required_detail_keys=True,
                   eighteen_nonempty_details_and_one_literal_empty_source_label=True,
                   empty_label_has_explicit_surrounding_uncertainty_and_equal_source_field=True,
                   nine_expected_output_files_only=True, seven_saved_artifact_hash_entries_match=True,
                   **{f"all{len(inputs)}_positive_inputs_and{len(controls)}_controls_unchanged": True})
    require_fields(case["source_process_limits"], full_operational_compliance_claimed=False)
    require(isinstance(case["procedural_deviations"], list) and case["procedural_deviations"]
            and all(isinstance(v, str) and v.strip() for v in case["procedural_deviations"]),
            "Missing disclosed process deviation")
    source = case["actual_reader_extent"]
    require_fields(source["preparation"], whole_supplied_files=len(inputs), article_pages=0,
                   abstract_characters=0, images=0, source_enrichment=False,
                   original_scientific_source_truncation_observed=False)
    assessor = source["assessor"]
    tokens, sizes = assessor["group_token_counts"], assessor["group_bytes"]
    require(isinstance(tokens, list) and tokens and isinstance(sizes, list) and len(tokens) == len(sizes)
            and all(type(v) is int and v > 0 for v in tokens + sizes), "Invalid observed source groups")
    require_fields(assessor, whole_files_compared=len(inputs), source_groups=len(sizes),
                   original_group_bytes_match_frozen_files=True, original_truncation_observed=False,
                   recovery_required=False)
    require(utc(case["actual_start_utc"]) <= utc(assessor["first_source_call_utc"])
            <= utc(assessor["first_source_result_utc"]) <= utc(case["saved_completion_utc"]),
            "Inconsistent source reading times")
    basis = control["reading_attribution"]
    require(isinstance(basis, dict) and set(basis) == {"M1", "assessor_limit"}
            and all(isinstance(v, str) and v.strip() for v in basis.values())
            and source["M1"] == basis["M1"] and isinstance(source["assessor_limits"], list)
            and basis["assessor_limit"] in source["assessor_limits"], "Different reading attribution")
    indexed = owner["public_receipts"]
    require_fields(indexed, source=case["source_independent"], runtime=case["runtime_independent"])
    receipts = owner["source321_registration"]["receipts"]
    require(isinstance(receipts, list) and len(receipts) == 2, "Missing administrative receipt pair")
    paths = []
    for receipt, key in zip(receipts, ("metadata", "metadata_readback"), strict=True):
        require_fields(indexed, **{key: receipt})
        require(isinstance(receipt, dict) and type(receipt.get("bytes")) is int and receipt["bytes"] > 0
                and valid_digest(receipt.get("sha256")) and isinstance(receipt.get("path"), str),
                "Invalid administrative receipt")
        paths.append(receipt["path"])
    suffix = "-UPTAKE-01.json"
    require(Path(paths[0]).name.startswith(f"PUBLIC-TASK{task}-") and paths[0].endswith(suffix)
            and paths[1] == paths[0].removesuffix(suffix) + "-OWNER-READBACK-01.json"
            and receipts[0]["sha256"] != receipts[1]["sha256"], "Different administrative receipt roles")
    diagnostic = control["diagnostic_stderr"]
    require(isinstance(diagnostic, dict) and set(diagnostic) == {"bytes", "sha256"}
            and type(diagnostic["bytes"]) is int and diagnostic["bytes"] > 0
            and valid_digest(diagnostic["sha256"])
            and diagnostic["sha256"] != EMPTY_SHA256, "Missing pinned diagnostic stream")
    return indexed_ordinary_details(owner, task, row, stderr=diagnostic)


EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def indexed_ordinary_details(owner, task, row, *, stderr=None):
    case, ordinal = owner["case"], row["ordinal"]
    if stderr is None:
        stderr = {"bytes": 0, "sha256": EMPTY_SHA256}
    require_fields(
        case["runtime_checks"],
        fresh_single_native_session_independently_bound=True,
        native_task_complete_count=1, turn_completed_count=1, turn_failed_count=0,
        root_outer_exit_code=0, exact_outer_exit_utc="UNKNOWN", original_truncation_observed=False,
        native_final_equals_runner_file=True, stderr_bytes=stderr["bytes"],
    )
    commands = case["runtime_checks"]["actual_command_results"]
    require(type(commands) is int and commands > 0, "Missing command observations")
    require_fields(case["runtime_checks"], command_exit_counts={"0": commands})
    require_fields(case["outer"], exit_code=0, exact_process_exit_utc="UNKNOWN")
    require(valid_digest(case["outer"]["receipt_sha256"]), "Missing outer observation pin")
    require(
        utc(case["actual_start_utc"]) < utc(case["saved_completion_utc"])
        <= utc(case["native_completion_utc"]) <= utc(case["outer"]["recorded_utc"])
        <= utc(owner["recorded_utc"]), "Contradictory terminal observations",
    )
    receipts = (
        owner["root_acceptance_receipt"],
        case["runtime_independent"],
        case["source_independent"],
    )
    expected_names = (
        f"ROOT-ACCEPTANCE-{ordinal}",
        f"ACTUAL-TERMINAL-{ordinal}-INDEPENDENT",
        f"SOURCE-ARTIFACT-COMPLETION-{ordinal}",
    )
    require(len({r["sha256"] for r in receipts}) == 3, "Repeated public case receipt")
    for receipt, name in zip(receipts, expected_names, strict=True):
        require(
            type(receipt["bytes"]) is int
            and receipt["bytes"] > 0
            and valid_digest(receipt["sha256"])
            and Path(receipt["path"]).name == f"PUBLIC-TASK{task}-{name}-01.json",
            "Invalid indexed case receipt",
        )
    pins = case["output_pins"]
    require(
        set(pins)
        == {
            "ACCEPTANCE.json",
            "ASSESSMENT.json",
            "COMPLETION.json",
            "ISSUANCE.md",
            "NATIVE-FINAL.md",
            "READBACK.json",
            "REPORT.md",
            "cli.stderr",
            "events.jsonl",
        },
        "Different saved artifact inventory",
    )
    for name, pin in pins.items():
        require(
            type(pin["bytes"]) is int
            and (pin["bytes"] == stderr["bytes"] if name == "cli.stderr" else pin["bytes"] > 0)
            and valid_digest(pin["sha256"]),
            "Invalid saved artifact pin",
        )
    require_fields(pins["cli.stderr"], **stderr)
    ordinary = evidence(
        ordinal,
        {
            "assessment_sha256": pins["ASSESSMENT.json"]["sha256"],
            "native_final_sha256": pins["NATIVE-FINAL.md"]["sha256"],
            "source_receipt": case["source_independent"]["sha256"],
            "runtime_receipt": case["runtime_independent"]["sha256"],
        },
        "source_receipt",
        "runtime_receipt",
        case["native_completion_utc"],
        case["actual_reader_extent"],
        case["status"],
    )
    return dict(
        case,
        physical_identity={k: row[k] for k in IDENTITY},
        ordinary_evidence=ordinary,
        root_acceptance_receipt=owner["root_acceptance_receipt"],
    )


def recovered_prior(control, owner, addendum, row, final_size, basename):
    """Verify the original finite disposition and the later public pointer to those bytes."""
    n = row["ordinal"]
    note = addendum[control["corroboration_section"]]
    link = note["existing_public_completion"]
    matches = [r for r in addendum["source_receipts"] if r["path"] == basename]
    native = owner["native_completion"]
    outer = owner["outer_execution"]
    completion = owner["ordinary_completion"]
    gates = owner["counts_and_gates"]
    public_counts = (
        completion["finite_original_count"],
        completion["assessed_axes"],
        completion["required_detail_fields"],
        gates["finite_ordinary_completed_count_in_this_receipt"],
    )
    require(
        owner["record_type"] == "explicitly_public_finite_ordinary_completion_disposition"
        and owner["visibility"] == "PUBLIC"
        and owner["eligibility"]["status"] == "ELIGIBLE_WITHIN_PINNED_RELEASE_SCOPE"
        and type(owner["original"]) is int
        and owner["original"] == control["ordinal"] == n
        and all(type(value) is int for value in public_counts)
        and public_counts == (1, 6, 19, 1)
        and completion["status"] == "COMPLETE_WITH_SOURCE_AND_LITERATURE_LIMITS"
        and completion["rating_prose_published"] is False
        and completion["scientific_approval_granted"] is False
        and all(
            type(gates[k]) is int and gates[k] == 0
            for k in (
                "qualified_paired_or_calibration_credit",
                "production_credit",
                "new_scientific_credit_from_registration",
                "new_assessment_launched_by_registration",
            )
        )
        and type(outer["exit_code"]) is int
        and outer["exit_code"] == 0
        and type(native["saved_final_bytes"]) is int
        and native["saved_final_bytes"] > 0
        and utc(native["final_response_utc"])
        <= utc(native["task_complete_utc"])
        <= utc(outer["observation_utc"])
        <= utc(owner["observed_clock_utc"])
        <= utc(addendum["recorded_utc"]),
        "Incomplete prior ordinary disposition",
    )
    require(
        addendum["visibility"] == "PUBLIC_STATUS_ONLY"
        and addendum["root_readback"]["all_listed_public_hashes_verified"] is True
        and note["status"]
        == f"EXISTING_TASK{control['task']}_SOURCE_POINTER_REUSED_NO_NEW_ALLOCATION"
        and note["new_registration_or_duplicate_allocation"] is False
        and link["path"] == basename
        and link["sha256"] == control["public_final_sha256"]
        and type(link["bytes"]) is int
        and link["bytes"] == final_size
        and len(matches) == 1
        and type(matches[0]["bytes"]) is int
        and matches[0] == link
        and note["existing_completion"]["status"] == completion["status"]
        and note["existing_completion"]["native_completion_utc"] == native["task_complete_utc"]
        and json.dumps(note["original_assessor_source_extent"], sort_keys=True)
        == json.dumps(owner["source_access_and_limits"], sort_keys=True),
        "Prior completion and additive readback differ",
    )
    evidence = ordinary_records(owner, None, {n: row}, pilot=True)[n]
    return dict(
        physical_identity={k: row[k] for k in IDENTITY},
        role=evidence["role"],
        ordinary_completion=completion,
        native_completion=native,
        outer_execution=outer,
        exact_pins=owner["exact_pins"],
        source_extent_by_reader=owner["source_access_and_limits"],
        counts_and_gates=gates,
        later_public_receipt=link,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in (
        "contract",
        "owner-return",
        "release-header",
        "release-row",
        "prior",
        "note",
        "out",
    ):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--contract-sha256", required=True)
    cli.add_argument("--public-addendum", type=Path)
    cli.add_argument("--case-source", type=Path)
    cli.add_argument("--source-pilot-only", action="store_true")
    cli.add_argument("--verified-source-pilot-sha256")
    enroll(cli.parse_args())
