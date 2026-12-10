"""Exercise the single-original public correspondence format with invented identifiers."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("verified_public_census_projection_20261210")


def evidence(name, pin):
    return {"name": name, "sha256": pin, "bytes": 20, "symlink": False}


def payloads():
    row = dict(
        release_ordinal=7,
        occurrence_id="urn:kg-microbe:occurrence:v1:" + "a" * 64,
        cohort="Task58",
        assessment_path="case-7/reviewer-output-7-01/ASSESSMENT.json",
        native_final_path="case-7/reviewer-output-7-01/NATIVE-FINAL.md",
        assessment_sha256="1" * 64,
        native_final_sha256="2" * 64,
        artifact_status="PASS",
        process_status="UNKNOWN",
        source_status="UNKNOWN",
        reading_depth="UNKNOWN",
        strain_scope="UNRESOLVED",
        outer_status="EXIT_0",
        original_outer_result_tool="a1",
        native_completion_utc="2026-01-01T01:02:03Z",
        independent_report="INDEPENDENT-TASK58-7-ASSESSOR-FINAL-01.md",
        independent_report_sha256="3" * 64,
        operator_acceptance="FIXTURE7-ACCEPTED-01.md",
        operator_acceptance_sha256="4" * 64,
        outer_index="INDEPENDENT-TASK58-7-OUTER-EXIT-ADDENDUM-01.md",
        outer_index_sha256="5" * 64,
    )
    index = "CENSUS-7-PUBLIC-SOURCE-1-01.md"
    p = dict(
        record_type="authorized_finite_operator_metadata_projection",
        version=1,
        cases=[row],
        source_index=dict(
            relative_to_this_record=index, sha256="6" * 64, current_private_artifact_rehash=False
        ),
        preservation=dict(
            frozen_assessment_changes=0,
            new_assessments=0,
            new_source_reads_of_private_assessor_prose=0,
            current_private_file_rehashes=0,
            observer_route_retries=0,
            scientific_approval=False,
            calibration_credit=0,
            production_credit=0,
            ratings_or_private_prose_exported=False,
        ),
    )
    case = dict(
        row,
        saved_version="01",
        native_completion_utc_as_public_metadata=row["native_completion_utc"],
        current_private_file_byte_attestation="UNRESOLVED",
        exact_outer_finish_utc="UNKNOWN",
        outer_status_as_public_metadata="EXIT_0",
        original_outer_handle=42,
    )
    r = dict(
        record_type="independent_public_finite_metadata_readback",
        version=1,
        status="PASS_PUBLIC_METADATA_STRUCTURE_AND_HISTORICAL_CORRESPONDENCE",
        case=case,
        checks=dict.fromkeys(
            (
                "all_sha_fields_lower_hex64",
                "artifact_rows_bind_historical_pins",
                "historical_metadata_correspondence",
                "no_rating_fields",
                "one_case_7",
                "own_paths",
                "source_identity_table_correspondence",
                "source_no_current_private_rehash",
                "source_record_binding",
                "type_version",
                "unknowns_exact",
                "zero_preservation",
            ),
            True,
        ),
        public_inputs=[
            evidence("CENSUS-7-PUBLIC-PROJECTION-1-01.json", "0" * 64),
            evidence(index, "6" * 64),
        ],
        source_identity_checks={
            heading: evidence(row[role], row[role + "_sha256"])
            for heading, role in (
                ("independent_report", "independent_report"),
                ("operator_acceptance", "operator_acceptance"),
                ("outer_addendum", "outer_index"),
            )
        },
        preservation=dict(
            private_case_artifact_reads=0,
            private_case_artifact_hashes=0,
            report_prose_displayed=0,
            denied_observer_route_retries=0,
            private_input_reads=0,
            assessor_contacts=0,
            new_reviews_or_ratings=0,
            new_source_acquisitions=0,
            frozen_case_changes=0,
            scientific_approval=False,
            calibration_credit=0,
            production_credit=0,
            D139_suite_operations=0,
        ),
    )
    r["source_identity_checks"]["all_three_match_advertised_pins"] = True
    return p, r


def encoded(p, r):
    data = json.dumps(p).encode()
    r["public_inputs"][0].update(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
    return data, json.dumps(r).encode()


def test_finite_projection(helper):
    p, r = payloads()
    (result,) = helper.project(*encoded(p, r))
    assert result["ordinal"] == 7 and result["outer_status"] == "EXIT_0"
    assert result["source_extent"] == "UNKNOWN" and result["scope_level"] == "UNRESOLVED"
    assert result["native_final_sha256"] == "2" * 64 and len(result) == 12


@pytest.mark.parametrize(
    "change",
    [
        "artifact_digest",
        "wrong_heading",
        "false_check",
        "stronger_scope",
        "fresh_hash",
        "wrong_path",
        "clock",
        "credit",
        "status",
        "writer_role",
        "unbound_projection",
    ],
)
def test_invalid_public_pair(helper, change):
    p, r = payloads()
    if change == "artifact_digest":
        r["case"]["assessment_sha256"] = "b" * 64
    if change == "wrong_heading":
        r["source_identity_checks"]["independent_report"] = r["source_identity_checks"][
            "outer_addendum"
        ]
    if change == "false_check":
        r["checks"]["historical_metadata_correspondence"] = False
    if change == "stronger_scope":
        p["cases"][0]["source_status"] = r["case"]["source_status"] = "PASS"
    if change == "fresh_hash":
        p["source_index"]["current_private_artifact_rehash"] = True
    if change == "wrong_path":
        r["case"]["assessment_path"] = p["cases"][0]["assessment_path"] = "../ASSESSMENT.json"
    if change == "clock":
        r["case"]["native_completion_utc_as_public_metadata"] = "2026-01-01T01:02:04Z"
    if change == "credit":
        p["preservation"]["new_assessments"] = False
    if change == "status":
        r["status"] = "PASS"
    if change == "writer_role":
        r["case"]["native_final_sha256"] = p["cases"][0]["assessment_sha256"]
    data, readback = encoded(p, r)
    if change == "unbound_projection":
        data += b" "
    with pytest.raises(ValueError):
        helper.project(data, readback)
