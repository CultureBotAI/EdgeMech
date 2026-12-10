"""Read the nineteen-row public census projection, its independent check and scope note.

2026-12-10. Input consists only of three enrolled public byte strings. Writer
hashes are historical pins. No paths named in the source documents are opened.
"""

import hashlib
import posixpath
import re
from collections import Counter
from datetime import datetime
from pathlib import PurePosixPath

from verified_public_census_projection_20261210 import parse, require, sha, zeroes

PROJECTION = "ef174f99ec25dc3d27617da260890f4a3cb5817144d9aa3c5181e9242b4aed54"
READBACK = "87cad96c39a72cacb3a12728d6a3fcfbdde2e35be4cda2ad8ade5781ec5d016e"
SCOPE_NOTE = "c0a00aa6d2a37bbe32740b26ccda661a6a9d024a1f94431560a22fd3bc414516"
COHORTS = {
    "Task55": 2,
    "Task56": 1,
    "Task58": 1,
    "Task59": 1,
    "Task60": 5,
    "Task63": 4,
    "Task64": 5,
}
STRUCTURAL_CHECKS = {
    "all_digests_lower_hex64",
    "allowed_case_fields",
    "exact_19_ids",
    "exact_7_cohort_counts",
    "first_row_common_fields_unchanged",
    "original_status_metadata_only",
    "unknowns_preserved",
}
PATH_CHECKS = {"38distinct", "artifact_root_equals_first", "relative_no_parent"}


def check_declarations(projection, readback):
    require(
        all(
            type(record["version"]) is int and record["version"] == 1
            for record in (projection, readback)
        ),
        "Unsupported public projection version",
    )
    for key, expected in (("structural_checks", STRUCTURAL_CHECKS), ("path_checks", PATH_CHECKS)):
        checks = readback[key]
        require(
            isinstance(checks, dict)
            and checks.keys() == expected
            and all(flag is True for flag in checks.values()),
            "Incomplete independent public checks",
        )


def measured_sources(p, r):
    """Match every advertised source path and digest; size and mode are measured."""
    first = p["first_row_qualification"]
    expected = {
        f"first_row_{k}": (first[k], first[k + "_sha256"])
        for k in ("projection", "source", "independent_receipt")
    }
    expected.update({cohort: (s["path"], s["sha256"]) for cohort, s in p["cohort_sources"].items()})
    for row in p["cases"]:
        ordinal = row["release_ordinal"]
        require(
            re.fullmatch(
                rf"INDEPENDENT-{row['cohort'].upper()}-{ordinal}-(?:ACTUAL|ASSESSOR|NATIVE-SOURCE-ARTIFACT)-FINAL-01\.md",
                row["independent_report"],
            ),
            "Unexpected enrolled report",
        )
        expected[f"report_{ordinal}"] = (
            row["independent_report"],
            row["independent_report_sha256"],
        )
        if "preserved_addendum" in row:
            expected[f"correction_{ordinal}"] = (
                row["preserved_addendum"],
                row["preserved_addendum_sha256"],
            )
    exception = p["path_binding_exception"]
    expected["caller_path_exception"] = (
        exception["caller_relative_to_metadata_root"],
        exception["caller_sha256"],
    )
    sources = r["source_identities"]
    measured = {s["kind"]: s for s in sources}
    require(
        len(expected) == len(sources) == len(measured) == 31 and measured.keys() == expected.keys(),
        "Source role roster differs",
    )
    base = PurePosixPath(r["projection"]["path"]).parent
    for role, (path, pin) in expected.items():
        actual = measured[role]
        require(
            actual["path"] == posixpath.normpath(str(base / path))
            and actual["sha256"] == sha(pin)
            and actual["hash_matches"] is True
            and type(actual["bytes"]) is int
            and actual["bytes"] > 0
            and re.fullmatch(r"0[0-7]{3}", actual["mode"]),
            "Independent measured source differs",
        )
    return measured


def positive_lines(lines):
    return isinstance(lines, list) and bool(lines) and all(type(n) is int and n > 0 for n in lines)


def historical(row, witness):
    n = row["release_ordinal"]
    require(
        type(n) is int and type(witness["original"]) is int and witness["original"] == n,
        "Wrong witness ordinal",
    )
    directory = witness["output_directory"]
    require(
        re.fullmatch(rf"reviewer-output-{n}-[0-9]+", directory), "Wrong original output directory"
    )
    lines = witness["historical_pin_lines"]
    markers = {m["artifact"]: m for m in lines}
    require(
        len(lines) == len(markers) == 2
        and markers.keys() == {"ASSESSMENT.json", "NATIVE-FINAL.md"},
        "Historical writer roles differ",
    )
    for role, filename in (("assessment", "ASSESSMENT.json"), ("native_final", "NATIVE-FINAL.md")):
        marker = markers[filename]
        require(
            row[role + "_path"] == f"case-{n}/{directory}/{filename}"
            and row[role + "_sha256"] == sha(witness[role + "_pin"])
            and marker["exact_token_match"] is True
            and positive_lines(marker["lines"]),
            "Historical writer role, path, digest or line differs",
        )
    require(
        positive_lines(witness["chronology_source_lines"])
        and witness["native_completion_clock_corresponds"] is True
        and witness["original_outer_tool_corresponds"] is True
        and re.fullmatch(r"[0-9a-f]+", row["original_outer_result_tool"]),
        "Unconfirmed event correspondence",
    )
    clock = row["native_completion_utc"]
    require(
        re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z", clock)
        and datetime.fromisoformat(clock.removesuffix("Z") + "+00:00").tzinfo is not None,
        "Invalid native completion clock",
    )
    process = "HOLD" if n == 5965733 else "UNKNOWN"
    require(
        (row["artifact_status"], row["outer_status"]) == ("PASS", "EXIT_0")
        and all(
            row[k] == witness[k] == expected
            for k, expected in (
                ("process_status", process),
                ("source_status", "UNKNOWN"),
                ("reading_depth", "UNKNOWN"),
                ("strain_scope", "UNRESOLVED"),
            )
        ),
        "Public status or preserved hold differs",
    )
    return dict(
        ordinal=n,
        assessment_sha256=row["assessment_sha256"],
        native_final_sha256=row["native_final_sha256"],
        independent_final_sha256=sha(row["independent_report_sha256"]),
        native_task_complete_utc=clock,
        artifact_status=row["artifact_status"],
        process_status=process,
        source_status=row["source_status"],
        source_extent=row["reading_depth"],
        scope_level=row["strain_scope"],
        outer_status=row["outer_status"],
    )


def exceptions(p, r, row, witness, result):
    n = result["ordinal"]
    exc = r["retained_exceptions"]
    if n == 5965733:
        hold = exc["process_hold_5965733"]
        source = p["cohort_sources"][row["cohort"]]
        require(
            hold["projected"] == "HOLD"
            and hold["explicit_PROCESS_ISSUE228_HOLD_match"] is True
            and hold["source"] == source["path"]
            and hold["source_sha256"] == source["sha256"]
            and hold["line"] in witness["chronology_source_lines"],
            "Wrong hold source",
        )
        result["process_hold_source_sha256"] = hold["source_sha256"]
    if n == 5951384:
        correction = exc["correction_5951384"]
        require(
            correction["path"] == row["preserved_addendum"]
            and correction["sha256"] == row["preserved_addendum_sha256"]
            and correction["pointer_and_hash_preserved"] is True,
            "Wrong correction source",
        )
        result["preserved_addendum_sha256"] = correction["sha256"]
    if n == 5924629:
        caller = exc["output_basename_5924629"]
        path = p["path_binding_exception"]
        require(
            caller["original"] == path["original"] == n
            and caller["hash_matches"] is True
            and path["caller_not_executed"] is True
            and caller["executed"] is False
            and caller["case_token_line"] == path["case_token_line"] == 15
            and caller["output_token_line"] == path["output_token_line"] == 17
            and caller["case_line"] == f'readonly unit="$base/case-{n}"'
            and caller["output_line"]
            == f'readonly task="$control/TASK-{n}-01.md" target="$unit/{witness["output_directory"]}"'
            and witness["output_directory_source"]
            == "pinned caller lines15/17; report does not state basename",
            "Wrong caller path evidence",
        )
        result["output_directory_caller_sha256"] = path["caller_sha256"]
    else:
        require(
            witness["output_directory_source"] == "named own report metadata token",
            "Wrong basename authority",
        )


def project_batch(projection_bytes, readback_bytes, scope_note_bytes):
    require(
        tuple(
            hashlib.sha256(b).hexdigest()
            for b in (projection_bytes, readback_bytes, scope_note_bytes)
        )
        == (PROJECTION, READBACK, SCOPE_NOTE)
        and READBACK.encode() in scope_note_bytes,
        "Unenrolled public batch, readback or scope addendum",
    )
    p, r = parse(projection_bytes), parse(readback_bytes)
    check_declarations(p, r)
    require(
        p["record_type"] == "authorized_finite_operator_metadata_projection"
        and r["record_type"] == "independent_public_finite_metadata_readback"
        and r["status"] == "PASS_PUBLIC_METADATA_AND_HISTORICAL_CORRESPONDENCE_WITH_EXPLICIT_LIMITS"
        and r["projection"]["sha256"] == PROJECTION
        and r["projection"]["bytes"] == len(projection_bytes)
        and r["projection"]["symlink"] is False
        and r["source_hashes_all_match"] is True
        and r["all_38_exact_artifact_digest_tokens_match"] is True
        and r["historical_artifact_pair_count"] == 19
        and r["historical_artifact_pin_count"] == 38
        and r["final_source_check"]["count"] == 32
        and r["final_source_check"]["failures"] == [],
        "Public batch scope or measured source check differs",
    )
    measured_sources(p, r)
    observed = {row["original"]: row for row in r["cases"]}
    enrolled = {row["release_ordinal"] for row in p["cases"]}
    require(
        len(enrolled) == len(p["cases"]) == len(r["cases"]) == 19
        and observed.keys() == enrolled
        and Counter(row["cohort"] for row in p["cases"]) == COHORTS
        and set(p["cohort_sources"]) == set(COHORTS),
        "Case/cohort totals differ",
    )
    first = p["first_row_qualification"]
    retained = r["first_row_retained"]
    require(
        retained["common_fields_unchanged"] is True
        and all(
            first[k + "_sha256"] == retained[rk]
            for k, rk in (
                ("projection", "projection_sha256"),
                ("source", "public_source_sha256"),
                ("independent_receipt", "independent_receipt_sha256"),
            )
        ),
        "First qualified public witness differs",
    )
    flags = dict(p["preservation"])
    require(
        flags.pop("originals_projected") == 19
        and flags.pop("existing_unknowns_and_holds_preserved") is True,
        "Census preservation differs",
    )
    zeroes(
        flags,
        (
            "new_assessments",
            "frozen_assessment_changes",
            "private_assessor_prose_reads",
            "current_private_artifact_rehashes",
            "denied_observer_route_retries",
            "calibration_credit",
            "production_credit",
        ),
        ("ratings_exported", "scientific_approval"),
    )
    zeroes(
        r["preservation"],
        (
            "new_ratings",
            "new_assessments",
            "private_case_output_reads",
            "private_case_artifact_rehashes",
            "private_scientific_prose_displayed",
            "held_input_reads",
            "denied_observer_route_retries",
            "native_history_reads",
            "assessor_contacts",
            "new_acquisition",
            "calibration_credit",
            "production_credit",
            "frozen_artifact_changes",
            "D139_suite_operations",
        ),
        ("scientific_approval",),
    )
    out = []
    for row in p["cases"]:
        witness = observed[row["release_ordinal"]]
        result = historical(row, witness)
        exceptions(p, r, row, witness, result)
        out.append(result)
    return out
