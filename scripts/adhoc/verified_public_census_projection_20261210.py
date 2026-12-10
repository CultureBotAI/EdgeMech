"""Check a one-original public census projection against its independent public readback.

Task58, 2026-12-10. The caller authenticates both input documents. This parser
compares their recorded historical pins and only returns finite public fields.
"""

import hashlib
import json
import re
from datetime import datetime, timedelta


def require(value, message):
    if not value:
        raise ValueError(message)


def parse(data):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "Duplicate public field")
        return obj

    return json.loads(data, object_pairs_hook=unique)


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "Invalid source pin")
    return value


def file_entry(entry, name, digest):
    require(
        entry["name"] == name
        and entry["sha256"] == sha(digest)
        and entry["symlink"] is False
        and type(entry["bytes"]) is int
        and entry["bytes"] > 0,
        "Public file identity differs",
    )


def zeroes(actual, zeros, falses):
    require(
        set(actual) == set(zeros) | set(falses)
        and all(type(actual[k]) is int and actual[k] == 0 for k in zeros)
        and all(actual[k] is False for k in falses),
        "Preservation flags differ",
    )


def project(cases_projection_bytes, readback_bytes):
    p, r = parse(cases_projection_bytes), parse(readback_bytes)
    require(
        p["record_type"] == "authorized_finite_operator_metadata_projection"
        and r["record_type"] == "independent_public_finite_metadata_readback"
        and type(p["version"]) is int
        and p["version"] == 1
        and type(r["version"]) is int
        and r["version"] == 1
        and r["status"] == "PASS_PUBLIC_METADATA_STRUCTURE_AND_HISTORICAL_CORRESPONDENCE",
        "Unsupported public projection or readback status",
    )
    require(isinstance(p["cases"], list) and len(p["cases"]) == 1, "Expected one enrolled case")
    row, case = p["cases"][0], r["case"]
    n = row["release_ordinal"]
    require(
        type(n) is int
        and n > 0
        and type(case["release_ordinal"]) is int
        and re.fullmatch(r"urn:kg-microbe:occurrence:v1:[0-9a-f]{64}", row["occurrence_id"])
        and re.fullmatch(r"Task[0-9]+", row["cohort"]),
        "Invalid public case identifier",
    )
    checks = {
        "all_sha_fields_lower_hex64",
        "artifact_rows_bind_historical_pins",
        "historical_metadata_correspondence",
        "no_rating_fields",
        f"one_case_{n}",
        "own_paths",
        "source_identity_table_correspondence",
        "source_no_current_private_rehash",
        "source_record_binding",
        "type_version",
        "unknowns_exact",
        "zero_preservation",
    }
    require(
        set(r["checks"]) == checks and all(v is True for v in r["checks"].values()),
        "Incomplete independent public checks",
    )
    source = p["source_index"]
    name = source["relative_to_this_record"]
    pattern = rf"CENSUS-{n}-PUBLIC-SOURCE-[0-9]+-[0-9]+\.md"
    require(
        isinstance(name, str)
        and re.fullmatch(pattern, name)
        and source["current_private_artifact_rehash"] is False,
        "Unexpected source index or custody claim",
    )
    input_name = name.replace("-SOURCE-", "-PROJECTION-").removesuffix(".md") + ".json"
    inputs = {entry["name"]: entry for entry in r["public_inputs"]}
    require(
        len(r["public_inputs"]) == len(inputs) == 2 and set(inputs) == {input_name, name},
        "Public input roster differs",
    )
    file_entry(inputs[input_name], input_name, hashlib.sha256(cases_projection_bytes).hexdigest())
    file_entry(inputs[name], name, source["sha256"])
    require(inputs[input_name]["bytes"] == len(cases_projection_bytes), "Projection size differs")

    same_fields = (
        "release_ordinal",
        "occurrence_id",
        "cohort",
        "assessment_path",
        "assessment_sha256",
        "native_final_path",
        "native_final_sha256",
        "artifact_status",
        "process_status",
        "source_status",
        "reading_depth",
        "strain_scope",
        "original_outer_result_tool",
    )
    require(all(row[key] == case[key] for key in same_fields), "Original public fields differ")
    version = case["saved_version"]
    require(re.fullmatch(r"[0-9]+", version), "Invalid writer version")
    directory = f"case-{n}/reviewer-output-{n}-{version}/"
    for key, filename in (("assessment", "ASSESSMENT.json"), ("native_final", "NATIVE-FINAL.md")):
        require(row[key + "_path"] == directory + filename, "Wrong historical writer path")
        sha(row[key + "_sha256"])

    sources = r["source_identity_checks"]
    roles = {
        "operator_acceptance": "operator_acceptance",
        "independent_report": "independent_report",
        "outer_index": "outer_addendum",
    }
    require(
        set(sources) == set(roles.values()) | {"all_three_match_advertised_pins"}
        and sources["all_three_match_advertised_pins"] is True,
        "Independent source roster differs",
    )
    names = set()
    for role, heading in roles.items():
        basename = row[role]
        require(
            isinstance(basename, str)
            and re.fullmatch(r"[A-Za-z0-9_.-]+\.md", basename)
            and re.search(rf"(?<![0-9]){n}(?![0-9])", basename),
            "Unexpected original source name",
        )
        file_entry(sources[heading], basename, row[role + "_sha256"])
        names.add(basename)
    require(len(names) == len(roles), "Reused original source role")
    require(
        (
            row["artifact_status"],
            row["process_status"],
            row["source_status"],
            row["reading_depth"],
            row["strain_scope"],
            row["outer_status"],
        )
        == ("PASS", "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNRESOLVED", "EXIT_0")
        and case["outer_status_as_public_metadata"] == row["outer_status"]
        and case["current_private_file_byte_attestation"] == "UNRESOLVED"
        and case["exact_outer_finish_utc"] == "UNKNOWN"
        and type(case["original_outer_handle"]) is int
        and case["original_outer_handle"] > 0
        and re.fullmatch(r"[0-9a-f]+", row["original_outer_result_tool"]),
        "Unconfirmed public scope or outer event",
    )
    clock = row["native_completion_utc"]
    require(
        clock == case["native_completion_utc_as_public_metadata"]
        and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z", clock)
        and datetime.fromisoformat(clock.removesuffix("Z") + "+00:00").utcoffset() == timedelta(0),
        "Native clock differs",
    )
    zeroes(
        p["preservation"],
        (
            "frozen_assessment_changes",
            "new_assessments",
            "new_source_reads_of_private_assessor_prose",
            "current_private_file_rehashes",
            "observer_route_retries",
            "calibration_credit",
            "production_credit",
        ),
        ("scientific_approval", "ratings_or_private_prose_exported"),
    )
    zeroes(
        r["preservation"],
        (
            "private_case_artifact_reads",
            "private_case_artifact_hashes",
            "report_prose_displayed",
            "denied_observer_route_retries",
            "private_input_reads",
            "assessor_contacts",
            "new_reviews_or_ratings",
            "new_source_acquisitions",
            "frozen_case_changes",
            "calibration_credit",
            "production_credit",
            "D139_suite_operations",
        ),
        ("scientific_approval",),
    )
    return [
        {
            "ordinal": n,
            "occurrence_id": row["occurrence_id"],
            "assessment_sha256": row["assessment_sha256"],
            "native_final_sha256": row["native_final_sha256"],
            "independent_final_sha256": row["independent_report_sha256"],
            "native_task_complete_utc": clock,
            "artifact_status": row["artifact_status"],
            "process_status": row["process_status"],
            "source_status": row["source_status"],
            "source_extent": row["reading_depth"],
            "scope_level": row["strain_scope"],
            "outer_status": row["outer_status"],
        }
    ]
