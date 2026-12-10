"""Verify two Task51 source bundles in place and emit their finite metadata for #649, 2026-12-10."""

import json

import nonblind_six_axis_coverage_20261209 as core
from verified_native_table_20261210 import checked_value
from verify_native_local_assessment_delta_20261210 import (
    ENUMS,
    F,
    P,
    checked_projection,
    read_native,
)

FINAL_PINS = {
    5924323: "447dccba6ef42951839171a31c3c924e2f3ca95597bc262e0cb6fb1b34f0e60c",
    5924444: "8414c964ec56ee7d59bafa08f7b9a6e3fe38aa51abd5054f073140aee10877da",
}
# Each digest covers the ordered SHA-256 and exact relative path of all 20 originals.
BUNDLE_PINS = {
    5924323: "2040aa3962309e895227de4c7e8b4a9a4574a223ec14971f63b33dd0ba40171f",
    5924444: "68fdf15fb715027c0599287859efa605c103d5a6c1236e5681ee52fbefa5d9b2",
}
INDEX = F / "INDEPENDENT-TASK51-ALL-FIVE-FINAL-INDEX-AND-OUTER-ADDENDUM-01.md"
INDEX_PIN = "3eae1f1932e21479f24a0f7013cda06d47e07480c143ccdb4b9fb39f74cbfc93"
ATTESTATION = F / "TASK51-THREE-CASE-CENSUS-ATTESTATION-417-01.json"
ATTESTATION_PIN = "ce7dc37f852ea204d4594babbc686c09385d2fe56357225ef937128d0d620e6b"
READBACK = F / "INDEPENDENT-TASK51-CENSUS-ATTESTATION-417-READBACK-01.md"
READBACK_PIN = "e53b4bc00c72e01c9d6954db954a72e02e85c4abd9dad2d33b5e2e0ca1236f42"
SCOPE_FIELDS = {
    "scope_level": "strain_evidence", "source_extent": "reading_depth",
    "source_status": "source_status", "process_status": "process_status",
    "artifact_status": "artifact_status", "outer_status": "outer_status",
}
ATTESTED_FINALS = {**FINAL_PINS, 5924517: "4b65e0eb840e42bfb6af8467ae7accbc696fdac755f4ed33c40054eada703d15"}


def attested_scope(campaign_root, ordinal, expected_final_sha256):
    """Project one operator-attested row, bound to its independent final and later readback."""
    data = read_native(campaign_root, ATTESTATION)
    checked_value(core.sha(data), ATTESTATION_PIN, "separate bounded scope authority")
    checked_value(core.sha(read_native(campaign_root, READBACK)), READBACK_PIN, "independent scope readback")
    proof = json.loads(data)
    checked_value(proof["record_type"], "additive_nonblind_census_depth_attestation", "scope authority type")
    checked_value(proof["status"], "ROOT_ATTESTED_EXISTING_EVIDENCE_PENDING_INDEPENDENT_READBACK", "attestation phase")
    core.require(all(proof[key] is False for key in ("blind_input", "private_bytes_transferred", "scientific_approval"))
                 and all(type(proof[key]) is int and proof[key] == 0
                         for key in ("new_assessments", "production_credit", "calibration_credit")), "scope limits")
    rows = proof["rows"]
    core.require(type(rows) is list and len(rows) == len(ATTESTED_FINALS)
                 and all(type(row["original_ordinal"]) is int for row in rows), "attested case roster")
    by_ordinal = {row["original_ordinal"]: row for row in rows}
    checked_value({n: row["independent_final_sha256"] for n, row in by_ordinal.items()},
                  ATTESTED_FINALS, "attested cases and independent finals")
    core.require(type(ordinal) is int and ordinal in by_ordinal, "Unenrolled attested case")
    row = by_ordinal[ordinal]
    checked_value(row["independent_final_sha256"], expected_final_sha256, "attested independent final")
    # The two source-process holds qualify independently limited source evidence.
    # The separately observed finite execution status is its own field.
    checked_value((row["source_process_status"], row["source_status"]),
                  ("HOLD", "LIMITED") if ordinal in FINAL_PINS else ("PASS", "PASS"), "qualified source status")
    result = {key: row[field] for key, field in SCOPE_FIELDS.items()}
    core.require(all(type(value) is str and value in ENUMS[key] for key, value in result.items()),
                 "attested categorical values")
    return {**result, "native_task_complete_utc": row["native_completion_utc"],
            "independent_final_sha256": row["independent_final_sha256"]}


def source_paths(ordinal, evidence_name="EVIDENCE-PINS.sha256"):
    core.require(evidence_name in ("EVIDENCE-PINS.sha256", "EVIDENCE.sha256"), "Unknown evidence pin filename")
    base = P / f"case-{ordinal}"
    paths = [base / "control" / name for name in (f"TASK-{ordinal}-01.md", f"REGISTRATION-{ordinal}-01.json", "INPUTS.sha256")]
    paths.extend(base / "reviewer-input" / name for name in (
        "RELEASE-ROW.tsv", "EDGE-HEADER.tsv", "RELEASE-SUBJECT.tsv", "RELEASE-OBJECT.tsv", "NODE-HEADER.tsv",
    ))
    paths.extend(base / f"reviewer-output-{ordinal}-01" / name for name in (
        "ACCEPTANCE.json", "ASSESSMENT.json", "COMPLETION.json", evidence_name, "REPORT.md",
        "ISSUANCE.md", "READBACK.json", "NATIVE-FINAL.md", "cli.stderr", "events.jsonl",
    ))
    paths.extend(F / f"INDEPENDENT-TASK51-{ordinal}-{kind}-01.md" for kind in ("INPUT-CALLER-REVIEW", "FINAL"))
    return paths


def verify_native_local(campaign_root, ordinal, locator=None):
    core.require(locator is None and type(ordinal) is int and ordinal in FINAL_PINS, "Unenrolled Task51 original")
    paths = source_paths(ordinal)
    digests = {}
    assessment = None
    for path in paths:
        data = read_native(campaign_root, path)
        digests[path] = core.sha(data)
        if path.name == "ASSESSMENT.json":
            assessment = data
    manifest = "".join(f"{digest}  {path.as_posix()}\n" for path, digest in digests.items()).encode()
    checked_value(core.sha(manifest), BUNDLE_PINS[ordinal], "ordered, complete native bundle")
    checked_value(digests[paths[-1]], FINAL_PINS[ordinal], "independent native final")
    checked_value(core.sha(read_native(campaign_root, INDEX)), INDEX_PIN, "independent common final and outer index")
    receipt = attested_scope(campaign_root, ordinal, FINAL_PINS[ordinal])
    row = json.loads(assessment)
    number, identifier = core.identify(row)
    checked_value(number, ordinal, "authored original")
    by_name = {path.name: digest for path, digest in digests.items()}
    result = {
        **receipt, "ordinal": ordinal, "occurrence_id": identifier, "row_sha256": by_name["RELEASE-ROW.tsv"],
        "categories": core.categories(row["axes"]), "assessment_sha256": by_name["ASSESSMENT.json"],
        "native_final_sha256": by_name["NATIVE-FINAL.md"], "verified_file_count": len(paths) + 3,
    }
    return checked_projection(result, ordinal)
