"""Check original Task51 writer/observer artifacts on their native host, 2026-12-10.

Only the documented identity, categorical scope and cryptographic evidence are
returned to the operator. The submitted assessment and command logs stay local.
"""

import json
import re
from pathlib import PurePosixPath

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_certificate_20261210 import DETAILS, check_terminal, verify_pins
from verified_native_table_20261210 import checked_value
from verified_native_task47_markdown_20261210 import singleton

# This final separately qualifies execution, artifacts and the paper-reading claim.
FIRST = 5924171
SECOND = 5924272
FINAL_PINS = {
    FIRST: "f8778e4dbb13be02515d4b6b54ce1e55a866da07f240d99c980788bb0c59fbc1",
    SECOND: "b5c47bfa56c27512f062132364fda66350e06c2e83ef908d4e96a6adbe6cfb79",
}
OUTPUTS = {"ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "EVIDENCE-PINS.sha256"}
ALL_OUTPUTS = OUTPUTS | {"READBACK.json", "COMPLETION.json", "events.jsonl", "NATIVE-FINAL.md",
                         "ISSUANCE.md", "cli.stderr"}


def checked_observer(text, pins, session, count, failures):
    disposition = text.split("\n\n")[1]
    core.require(re.match(r"PASS\b(?=.{0,50}\bown.case\b)(?=.{0,120}\bexecution\b)", disposition, re.I) and
                 re.search(r"HOLD[^.;\n]{0,100}(?:page|reading)", disposition, re.I)
                 and re.search(r"Root[^.;\n]{0,75}exit0", disposition),
                 "Different independent execution, artifact, reading or caller disposition")
    for name in ALL_OUTPUTS:
        matching = [line for line in text.splitlines() if name in line and pins[name]["sha256"] in line]
        checked_value(len(matching), 1, "one named measured native file")
    core.require(session in text, "Native session absent from independent final")
    checked_value((count, failures), (68, 0), "finite completed native command inventory")
    clock = singleton(r"task_complete(\d\d:\d\d:\d\d\.\d+Z)", text, "independent native terminal")
    return "2026-12-10T" + clock


def checked_bounded_observer(text, pins, session, commands, inspection, inputs):
    # This observer labels the ten hash rows by short file role, in this order.
    lines = text.splitlines()
    names = ("ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "EVIDENCE-PINS.sha256", "READBACK.json",
             "COMPLETION.json", "ISSUANCE.md", "NATIVE-FINAL.md", "events.jsonl", "cli.stderr")
    for name, line in zip(names, lines[39:49], strict=True):
        label = name.split(".")[0] if name != "cli.stderr" else "stderr"
        core.require(label.lower() in line.lower() and re.findall(r"\b[0-9a-f]{64}\b", line) == [pins[name]["sha256"]],
                     "Different observer file role or digest")
    core.require(re.search(r"\bPASS\b.{0,110}bounded", lines[2], re.I)
                 and re.search(r"bounded.{0,60}(?:artifact|evidence)", lines[2], re.I)
                 and re.search(r"source.{0,60}(?:read|scope)", lines[2], re.I) and session in text,
                 "Missing bounded independent disposition")
    checked_value((len(commands), sum(c["exit_code"] != 0 for c in commands)), (63, 1),
                  "finite completed native command inventory")
    name = PurePosixPath(inspection["file"]).name
    checked_value(inputs[name], inspection["sha256"], "registered page source digest")
    core.require(inspection["sha256"] in text and inspection["group_evidence"] and inspection["formal_evidence"]
                 and inspection["limit"], "Missing source and scope binding")
    page_reads = [c for c in commands if c["exit_code"] == 0 and name in c["command"]
                  and re.search(r"\bpdftotext\s+[^;\n]{0,180}(?:-f\s+\d+|-l\s+\d+)", c["command"])]
    checked_value(len(page_reads), 9, "page-selective reads of the registered document")
    return "2026-12-10T" + singleton(r"\btask_complete[ \t]*(\d\d:\d\d:\d\d\.\d+Z)", text,
                                     "independent native terminal")


def verify_native_local(campaign_root, ordinal, locator=None):
    from verify_native_local_assessment_delta_20261210 import F, P, read_native

    core.require(locator is None and ordinal in FINAL_PINS, "Unenrolled Task51 source")
    base = P / f"case-{ordinal}"
    writer = base / f"reviewer-output-{ordinal}-01"
    controls = [f"TASK-{ordinal}-01.md", f"REGISTRATION-{ordinal}-01.json", "INPUTS.sha256"]
    source = {name: writer / name for name in ALL_OUTPUTS}
    source.update({name: base / "control" / name for name in controls})
    source["RELEASE-ROW.tsv"] = base / "reviewer-input/RELEASE-ROW.tsv"
    prep = f"INDEPENDENT-TASK51-{ordinal}-INPUT-CALLER-REVIEW-01.md"
    final = f"INDEPENDENT-TASK51-{ordinal}-FINAL-01.md"
    source.update({name: F / name for name in (prep, final)})
    data = {name: read_native(campaign_root, path) for name, path in source.items()}
    pins = {name: {"sha256": core.sha(value)} for name, value in data.items()}
    checked_value(pins[final]["sha256"], FINAL_PINS[ordinal], "reviewed independent final")
    docs = [json.loads(data[k]) for k in (controls[1], "ACCEPTANCE.json", "ASSESSMENT.json",
                                         "READBACK.json", "COMPLETION.json")]
    registration, accepted, assessment, rb, completed = docs
    n, oid = core.identify(registration)
    digest = core.sha(data["RELEASE-ROW.tsv"])
    checked_value((n, registration["original_release_row_sha256"]), (ordinal, digest), "original row")
    for doc in docs[1:]:
        checked_value(core.identify(doc), (n, oid), "recorded original identity")
    for doc in [accepted, assessment]:
        checked_value(doc["original_release_row_sha256"], digest, "enrolled original digest")
    checked_value(assessment["acceptance_sha256"], pins["ACCEPTANCE.json"]["sha256"], "accepted assessment")
    control_pins = {"control/" + k: pins[k]["sha256"] for k in controls}
    if n == SECOND:
        checked_value(accepted["bindings"], {k: {"expected_sha256": v, "measured_sha256": v}
                                             for k, v in control_pins.items()}, "case's own bound acceptance")
    else:
        for k in ("expected_sha256", "measured_sha256"):
            checked_value(accepted[k], control_pins, "case's own bound acceptance")
    checked_value(accepted["status"], "ACCEPTED" if n == SECOND else "accepted", "saved acceptance")
    inputs = members(data["INPUTS.sha256"])
    checked_value(inputs["RELEASE-ROW.tsv"], digest, "registered raw release row")
    categories = core.categories(assessment["axes"])
    for k, required in DETAILS.items():
        checked_value(set(assessment["axes"][k]["details"]), required, "authored details")
    if n == SECOND:
        checked_value(core.categories(rb["axes_read_back"]), categories, "reopened category vector")
        for k, required in DETAILS.items():
            checked_value(set(rb["axes_read_back"][k]["details"]), required, "reopened axis detail keys")
        checked_value((rb["status"], completed["status"], completed["axes_verified"],
                       completed["axis_specific_details_verified"]), ("VERIFIED", "COMPLETE", 6, 19), "saved completion")
        complete_files = completed["files_sha256_after_readback"]
    else:
        checked_value(rb["categories"], categories, "reopened category vector")
        checked_value((rb["status"], completed["status"], completed["verified_axes"], completed["verified_details"]),
                      ("verified", "complete", 6, 19), "saved completion")
        complete_files = completed["measured_sha256"]
    for table, expected in [(rb["files"], OUTPUTS), (complete_files, OUTPUTS | {"READBACK.json"})]:
        checked_value(verify_pins(table, data, pins, expected), expected, "native file table")
    for doc in (registration, assessment, completed):
        check_zero(doc, required=True)
        checked_value(doc["scientific_approval"], False, "scientific approval")
    final_text = data[final].decode()
    core.require(pins[prep]["sha256"] in final_text, "Missing prospective predecessor")
    events = [json.loads(line) for line in data["events.jsonl"].splitlines()]
    session = events[0]["thread_id"]
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    commands = [e["item"] for e in events if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"]
    core.require(len({c["id"] for c in commands}) == len(commands)
                 and all(type(c["exit_code"]) is int and (c["status"] == "completed") == (c["exit_code"] == 0)
                         for c in commands), "Ambiguous native command status")
    if n == SECOND:
        terminal = checked_bounded_observer(final_text, pins, session, commands, assessment["original_inspection"], inputs)
        source_status, source_extent, outer_status = "LIMITED", "TARGETED_PAGES", "UNKNOWN"
    else:
        terminal = checked_observer(final_text, pins, session, len(commands), sum(c["exit_code"] != 0 for c in commands))
        source_status, source_extent, outer_status = "HOLD", "UNKNOWN", "EXIT_0"
    return {"ordinal": n, "occurrence_id": oid, "row_sha256": digest, "categories": categories,
            "assessment_sha256": pins["ASSESSMENT.json"]["sha256"], "independent_final_sha256": FINAL_PINS[n],
            "native_final_sha256": pins["NATIVE-FINAL.md"]["sha256"], "native_task_complete_utc": terminal,
            "artifact_status": "PASS", "process_status": "LIMITED", "source_status": source_status,
            "outer_status": outer_status, "source_extent": source_extent, "scope_level": "GROUP_WITH_MEMBERSHIP",
            "verified_file_count": len(source)}
