"""Verify four enrolled Task52 original records and their closure in place, December 2026.

Inputs are the original writer results, physical release row, independent final
and shared closure. Only finite source and terminal metadata may be returned.
"""

import json

import nonblind_six_axis_coverage_20261209 as core
from verified_native_local_profile_20261210 import project_original
from verified_native_table_20261210 import checked_value
from verify_native_local_assessment_delta_20261210 import F, P, read_native

FINAL_PINS = {
    16836062: "54995f025da70c4bef88bee834a40801ca9351538c359630c2a7529fcbf06129",
    5845460: "2592714ea11eff49d41762a4a4a9d8a46c5dd18f7d9bd2b1e499a48f2772c187",
    5966087: "1c11f491f3fa27d80dcaac4349d760a3bdaf1324b65a8358407f416d92428f83",
}
ROW_PINS = {
    16836062: "32f5c1f7fad5b99a8bd90469af240a575d29930a888c157fbdc09bd32d2d3bf2",
    5845460: "d4a72d2b80b8d7c8220c6b641787c6573dd53d054d727b7f15b446584503bf4f",
    5966087: "2c71ca2f4c21afab59c97d1c7e7348a8bfeffdc4609cd5d40e0616a797cf1c23",
}
AXES_POINTERS = {16836062: "/categories", 5845460: "/axes", 5966087: "/axes"}
CLOSURE = F / "INDEPENDENT-TASK52-ALL-THREE-FINAL-INDEX-OUTER-AND-OWNERSHIP-ADDENDUM-01.md"
CLOSURE_PIN = "7356d2554f9722030e64cbcb90048d1ef799057168dd7828c97dbdbe6f6b911a"

PROJECTION = F / "TASK52-AUTHORIZED-METADATA-PROJECTION-433-01.json"
PROJECTION_SHA = "0582e9d5b4499b316a73627b2a650a92169f92b2f8272033c7d3fa7dd3ae189f"
READBACK = F / "TASK52-PUBLIC-ONLY-METADATA-READBACK-01.md"
READBACK_SHA = "3287714502d19028b5dd28b4ae37355f03b8a7300d4e21e40e8ed831e217b820"


def source_paths(ordinal):
    case = P / f"case-{ordinal}"
    writer = case / f"reviewer-output-{ordinal}-01"
    return (
        writer / "ASSESSMENT.json",
        writer / "NATIVE-FINAL.md",
        case / "reviewer-input" / "RELEASE-ROW.tsv",
        F / f"INDEPENDENT-TASK52-{ordinal}-FINAL-01.md",
    )


def projection_rows(payload):
    checked_value(core.sha(payload), PROJECTION_SHA, "original operator metadata projection")
    document = json.loads(payload)
    checked_value(document["record_type"], "authorized_finite_operator_metadata_projection", "operator authority")
    core.require(type(document["version"]) is int and document["version"] == 1, "Unexpected Task52 projection version")
    index = document["source_index"]
    checked_value((index["relative_to_this_record"], index["sha256"]), (CLOSURE.name, CLOSURE_PIN), "original closure")
    cases = document["cases"]
    core.require(isinstance(cases, list) and len(cases) == len(FINAL_PINS), "Incomplete Task52 roster")
    rows = {}
    for row in cases:
        n = row["release_ordinal"]
        core.require(type(n) is int and n in FINAL_PINS and n not in rows, "Unenrolled or repeated Task52 original")
        assessment, native, _, observer = source_paths(n)
        checked_value((row["assessment_path"], row["native_final_path"]),
                      (assessment.relative_to(P).as_posix(), native.relative_to(P).as_posix()), "original writer paths")
        checked_value((row["independent_report"], row["independent_report_sha256"]),
                      (observer.name, FINAL_PINS[n]), "original independent final")
        rows[n] = row
    return rows


def verify_native_local(campaign_root, ordinal, locator=None):
    core.require(locator is None and type(ordinal) is int and ordinal in FINAL_PINS, "Unenrolled Task52 original")
    checked_value(core.sha(read_native(campaign_root, READBACK)), READBACK_SHA, "independent projection readback")
    row = projection_rows(read_native(campaign_root, PROJECTION))[ordinal]
    paths = source_paths(ordinal)
    pins = (row["assessment_sha256"], row["native_final_sha256"], ROW_PINS[ordinal], FINAL_PINS[ordinal])
    bundle = "".join(f"{digest}  {path.as_posix()}\n" for path, digest in zip(paths, pins, strict=True))

    def read_scope(_number, _digests, _index_bytes):
        return {
            "artifact_status": row["artifact_status"],
            "process_status": row["process_status"],
            "source_status": row["source_status"],
            "outer_status": row["outer_status"],
            "source_extent": row["reading_depth"],
            "scope_level": row["strain_scope"],
            "native_task_complete_utc": row["native_completion_utc"],
        }, 2

    return project_original(
        campaign_root, ordinal, paths, independent_final=paths[-1], independent_sha256=FINAL_PINS[ordinal],
        closure=CLOSURE, closure_sha256=CLOSURE_PIN, bundle_sha256=core.sha(bundle.encode()),
        read_scope=read_scope, axes_pointer=AXES_POINTERS[ordinal],
        decision_field="decision" if ordinal == 16836062 else None,
    )
