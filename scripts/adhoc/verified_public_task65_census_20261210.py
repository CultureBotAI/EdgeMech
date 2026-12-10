"""Verify Task65's five sanitized public metadata rows and independent readback.

2026-12-10. Input is two approved public byte strings. Output keeps historical
artifact pins and finite source/process scope. Paths in the inputs are never read.
"""

import hashlib
import re
from datetime import datetime

from verified_public_census_batch_20261210 import PROJECTION as PREVIOUS_PROJECTION
from verified_public_census_batch_20261210 import READBACK as PREVIOUS_READBACK
from verified_public_census_projection_20261210 import parse, require, sha, zeroes

PROJECTION = "24ec0dd113f264de0915bdbe22faf1f4f246e77dd61879f3d6e6b0b6514d4169"
READBACK = "615f8e2ef1c90045df366d65cf263535615fb2ea5598388057827042c37ff0c3"
INDEX = "INDEPENDENT-TASK65-FIVE-CASE-ACTUAL-FINAL-INDEX-01.md"
INDEX_SHA = "e581a86134832f7dd435445d9b75a62254d24fccb8367817e3f9f086f2d4c334"
PRECEDENTS = {
    "CENSUS-NINETEEN-PUBLIC-PROJECTION-443-02.json": PREVIOUS_PROJECTION,
    "CENSUS-NINETEEN-PUBLIC-READBACK-443-02.json": PREVIOUS_READBACK,
    "CENSUS-5924024-PUBLIC-PROJECTION-443-01.json": "cf953b8e408b6193e84f7cb4e1bdabcde82e475667906020737784063c364118",
    "CENSUS-5924024-PUBLIC-READBACK-443-01.json": "1f09773d37e47a72f5fa504f556f6438a189192c3719a726ecd3a0a61d85c9ff",
}
# The two finite source descriptions use different wording for these qualifications.
# Both remain anchored to the same per-original index line and verified file version.
PROFILES = {
    3278882: (
        "01",
        "UNKNOWN",
        "UNKNOWN",
        27,
        "dispatch_wrapper_unresolved",
        "tool-dispatch wrapper",
        "tool-dispatch-wrapper",
    ),
    295101: ("01", "PASS", "METADATA", 28, "metadata_only", "Metadata-only", "Metadata-only"),
    295096: (
        "02",
        "PASS",
        "TARGETED_PAGES",
        29,
        "233_token_omission_targeted_renders",
        "233-token",
        "233-token",
    ),
    295128: (
        "02",
        "PASS",
        "TARGETED_PAGES",
        30,
        "targeted_text_five_renders",
        "five render deliveries",
        "five render deliveries",
    ),
    295121: (
        "02",
        "PASS",
        "TARGETED_PAGES",
        31,
        "390_token_omission_targeted_renders",
        "390-token",
        "390-token",
    ),
}
FIELDS = {
    "release_ordinal",
    "cohort",
    "assessment_path",
    "assessment_sha256",
    "native_final_path",
    "native_final_sha256",
    "native_completion_utc",
    "artifact_status",
    "process_status",
    "source_status",
    "reading_depth",
    "strain_scope",
    "outer_status",
    "original_outer_result_tool",
    "independent_report",
    "independent_report_sha256",
}
CHECKS = {
    "disjoint_from_prior_nineteen",
    "all_hash_tokens_are_exact_64_lowercase_hex",
    "artifact_paths_match_index_output_versions_and_report_basename_tokens",
    "native_dates_and_completion_times_match_index",
    "attributed_outer_exit_zero_and_original_tools_match_index",
    "native_completion_is_not_outer_finish",
    "allowed_case_fields_only",
}
PRESERVATION = (
    "current_private_artifact_rehashes",
    "private_assessor_prose_read_for_projection",
    "protected_input_reads",
    "denied_route_retries",
    "ratings_changed",
    "assessor_contacts",
    "new_assessments_from_metadata",
    "new_acquisitions",
    "calibration_credit",
    "production_credit",
)
ACTIONS = (
    "private_case_artifact_reads",
    "assessor_prose_reads",
    "held_input_reads",
    "native_history_reads",
    "denied_route_retries",
    "source_acquisitions",
    "assessor_contacts",
    "ratings_changed",
    "new_assessments",
    "physical_release_joins",
    "calibration_credit",
    "production_credit",
)


def project_row(row, witness, qualification):
    n = row["release_ordinal"]
    require(
        type(n) is int
        and n in PROFILES
        and row.keys() == FIELDS
        and row["cohort"] == "Task65"
        and n == witness["original"] == qualification["original"],
        "Row or witness identity differs",
    )
    version, process, depth, line, code, first, second = PROFILES[n]
    directory = f"reviewer-output-{n}-{version}"
    report = f"INDEPENDENT-TASK65-{n}-ACTUAL-FINAL-{version}.md"
    require(
        row["independent_report"] == witness["report"] == report
        and sha(row["independent_report_sha256"]) == witness["report_sha256"]
        and witness["output_basename"] == directory
        and qualification["source"] == f"index line{line}"
        and first in qualification["qualification"]
        and second in witness["qualification"],
        "Independent report, version or qualification differs",
    )
    for role, name in (("assessment", "ASSESSMENT.json"), ("native_final", "NATIVE-FINAL.md")):
        source_line = witness[role + "_pin_line"]
        require(
            row[role + "_path"] == f"case-{n}/{directory}/{name}"
            and sha(row[role + "_sha256"]) == witness[role + "_sha256"]
            and type(source_line) is int
            and source_line > 0,
            "Wrong historical writer pin",
        )
    require(
        witness["assessment_pin_line"] < witness["native_final_pin_line"],
        "Wrong historical source line order",
    )
    for key, expected in (
        ("process_status", process),
        ("reading_depth", depth),
        ("source_status", "UNKNOWN"),
        ("outer_status", "EXIT_0"),
        ("artifact_status", "PASS"),
        ("strain_scope", "UNRESOLVED"),
    ):
        require(row[key] == witness[key] == expected, "Status or reading scope differs")
    clock = row["native_completion_utc"]
    require(
        clock == witness["native_completion_utc"]
        and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", clock)
        and datetime.fromisoformat(clock.replace("Z", "+00:00")).tzinfo is not None
        and row["original_outer_result_tool"] == witness["original_outer_result_tool"]
        and re.fullmatch(r"[0-9a-f]+", row["original_outer_result_tool"]),
        "Different native clock or outer observer",
    )
    return dict(
        ordinal=n,
        assessment_sha256=row["assessment_sha256"],
        native_final_sha256=row["native_final_sha256"],
        independent_final_sha256=row["independent_report_sha256"],
        native_task_complete_utc=clock,
        artifact_status=row["artifact_status"],
        process_status=process,
        source_status=row["source_status"],
        source_extent=depth,
        scope_level=row["strain_scope"],
        outer_status=row["outer_status"],
        qualification_code=code,
        qualification_source_line=line,
    )


def verify_context(p, r, size):
    require(
        p["record_type"] == "public_finite_completed_original_metadata_projection"
        and r["record_type"] == "public_independent_finite_metadata_readback"
        and all(type(x["version"]) is int and x["version"] == 1 for x in (p, r))
        and r["status"] == "PASS_WITH_PUBLIC_METADATA_SCOPE_ONLY"
        and r["corrections_required"] == [],
        "Unsupported public receipt status",
    )
    require(
        r["projection"]
        == dict(
            path="CENSUS-TASK65-FIVE-PUBLIC-PROJECTION-446-01.json",
            sha256=PROJECTION,
            bytes=size,
            mode="0400",
        ),
        "Projection binding differs",
    )
    checks = r["checks"]
    counts = {
        "distinct_originals": 5,
        "prior_nineteen_count": 19,
        "exact_historical_pair_tokens": 10,
    }
    require(
        checks.keys()
        == CHECKS | counts.keys() | {"originals", "fields", "projection_changed_by_reviewer"}
        and all(checks[key] is True for key in CHECKS)
        and all(type(checks[key]) is int and checks[key] == count for key, count in counts.items())
        and checks["projection_changed_by_reviewer"] is False
        and checks["originals"] == list(PROFILES)
        and len(checks["fields"]) == len(FIELDS)
        and set(checks["fields"]) == FIELDS,
        "Incomplete independent correspondence checks",
    )
    (projected,) = p["cohort_sources"]
    sources = r["sources"]
    index = sources["index"]
    require(
        sources["root"] == p["metadata_source_root"]
        and projected["cohort"] == "Task65"
        and projected["index"] == index["path"] == INDEX
        and projected["sha256"] == index["sha256"] == INDEX_SHA
        and sources["report_hashes_verified"] == 5
        and sources["total_named_source_hashes_verified"] == 6
        and index["permitted_lines"] == ["9-17", "25-31"]
        and index["hash_matches"] is True,
        "Cohort index or number of verified source identities differs",
    )
    prior = p["prior_projection"]
    first = p["first_row_qualification"]
    require(
        prior["path"] == "CENSUS-NINETEEN-PUBLIC-PROJECTION-443-02.json"
        and prior["sha256"] == PREVIOUS_PROJECTION
        and prior["unchanged"] is True
        and prior["these_five_are_not_in_prior_nineteen"] is True
        and first["projection_sha256"] == PRECEDENTS["CENSUS-5924024-PUBLIC-PROJECTION-443-01.json"]
        and first["independent_sha256"] == PRECEDENTS["CENSUS-5924024-PUBLIC-READBACK-443-01.json"]
        and len(r["retained_precedents"]) == 4
        and {x["path"]: x["sha256"] for x in r["retained_precedents"]} == PRECEDENTS
        and all(x["hash_matches"] is True for x in r["retained_precedents"]),
        "Historical enrollment differs",
    )
    observed = dict(p["preservation"])
    require(
        observed.pop("original_outputs_unchanged") is True,
        "Missing operator nonmutation declaration",
    )
    zeroes(observed, PRESERVATION, ())
    zeroes(r["actions"], ACTIONS, ())


def project_task65(projection_bytes, readback_bytes):
    require(
        hashlib.sha256(projection_bytes).hexdigest() == PROJECTION
        and hashlib.sha256(readback_bytes).hexdigest() == READBACK,
        "Unenrolled public inputs",
    )
    p, r = parse(projection_bytes), parse(readback_bytes)
    verify_context(p, r, len(projection_bytes))
    require(
        [row["release_ordinal"] for row in p["cases"]] == list(PROFILES)
        and [row["original"] for row in r["cases"]] == list(PROFILES)
        and [row["original"] for row in p["retained_qualifications"]] == list(PROFILES),
        "Incomplete named case roster",
    )
    return [
        project_row(row, witness, qualification)
        for row, witness, qualification in zip(
            p["cases"], r["cases"], p["retained_qualifications"], strict=True
        )
    ]
