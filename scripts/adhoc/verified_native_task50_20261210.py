"""Reconcile the first Task 50 assessment against its signed row and independent receipts.

Inputs are a registered private case manifest, native files and three scope-specific
observer documents. Output is one version of the original six judgments, 2026-12-10.
"""

import json
import re
from datetime import datetime

from nonblind_six_axis_coverage_20261209 import identify, require, sha
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero, verify_evidence_pins
from verified_native_certificate_20261210 import (
    DETAILS,
    check_controls,
    check_terminal,
    verify_pins,
)
from verified_native_comparison_review_20261210 import UUID, read_fields
from verified_native_table_20261210 import checked_value
from verified_native_task46_markdown_20261210 import AXES, CLOCK, SHA
from verified_native_task47_markdown_20261210 import (
    FINAL_OUTPUTS,
    OUTPUTS,
    check_source_axes,
    singleton,
)


def paragraph(text, start):
    matches = [s for s in text.strip().split("\n\n") if s.startswith(start)]
    checked_value(len(matches), 1, "one independent paragraph beginning " + start)
    return matches[0]


def output_inventory(text, data, refs):
    block = paragraph(text, "- ACCEPTANCE.json,")
    checked_value(len(block.splitlines()), len(FINAL_OUTPUTS) + 1, "independent output lines")
    for name in FINAL_OUTPUTS:
        label = name + f",{len(data[name])}B,"
        if name == "events.jsonl":
            label = name + ","
        elif name == "cli.stderr":
            checked_value(data[name], b"", "empty CLI diagnostics")
            label = name + " is empty,"
        checked_value(block.splitlines().count("- " + label + refs[name]["sha256"] + "."), 1, "measured " + name)
    require(re.fullmatch(r"- Terminal native rollout" + SHA + r"\. .+", block.splitlines()[-1]), "Missing terminal rollout")


def check_command_inventory(scope, correction, stream):
    events = [json.loads(line) for line in stream.splitlines()]
    completed = [e["item"] for e in events if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"]
    count = int(singleton(r"and(\d+) completed shell commands\.", scope, "observed completed commands"))
    checked_value(len(completed), count, "actual completed commands")
    by_id = {item["id"]: item for item in completed}
    checked_value(len(by_id), count, "unique completed commands")
    for item in completed:
        require(type(item["exit_code"]) is int, "Missing physical exit code")
        checked_value(item["status"], "completed" if item["exit_code"] == 0 else "failed", "completed command status")
    good, failed, status = singleton(r"history:(\d+) shell commands returned0; item(\d+) returned(\d+), cmp EOF", correction, "reported command results")
    failed_id = "item_" + failed
    checked_value([(item["id"], item["exit_code"]) for item in completed if item["exit_code"] != 0],
                  [(failed_id, int(status))], "recorded unsuccessful comparison")
    checked_value(int(good) + 1, count, "reported successful commands")
    require("cmp: EOF" in by_id[failed_id]["aggregated_output"], "Missing EOF control")
    required_recovery = by_id["item_16"]
    require(list(by_id).index("item_16") > list(by_id).index(failed_id) and
            "head -c" in required_recovery["command"] and "cmp" in required_recovery["command"] and
            required_recovery["exit_code"] == 0, "Missing successful recovery")


def begin_and_end(n, oid, digest, data, refs, ac, rb, end):
    prefix = f"INDEPENDENT-TASK50-{n}-"
    prep, startup, final = (prefix + k + "-01.md" for k in ("INPUT-CALLER-REVIEW", "ACTUAL-STARTUP", "FINAL"))
    prospective, started, closed = (data[name].decode() for name in (prep, startup, final))
    for text, name, heading, status in (
        (prospective, prep, f"# Independent Task50 first{n} input/caller review",
         "Disposition: PASS at prospective case-only SOURCE-PREPARATION / INPUT-BOUNDARY / STATIC-CALLER scope."),
        (started, startup, f"# Independent Task50 actual{n} startup readback",
         "PASS for actual native identity, issued assignment, own-case startup checks and saved acceptance before scientific inspection."),
        (closed, final, f"# Independent Task50 first{n} final readback",
         "PASS at actual native assignment/process, saved-artifact consistency and source-bound reading scope for the completed single nonblind"),
    ):
        parts = text.split("\n\n")
        checked_value(parts[0], heading, "observer title " + name)
        require(parts[1].startswith(status) and oid in text and digest in text, "Incorrect observer scope or identity")
    for name in (prep, startup):
        require(name + refs[name]["sha256"] in closed, "Missing final link to " + name)
    launcher = f"INVOKE-ASSESSMENT-{n}-01.sh"
    require(launcher + " " + refs[launcher]["sha256"] in prospective and
            "exact caller " + refs[launcher]["sha256"] in started, "Different reviewed or actual launcher")
    for tag, name in (("TASK", f"TASK-{n}-01.md"), ("REGISTRATION", f"REGISTRATION-{n}-01.json"), ("INPUTS", "INPUTS.sha256")):
        require(tag + refs[name]["sha256"] in started, "Startup control " + tag)
    require("ACCEPTANCE.json SHA256" + refs["ACCEPTANCE.json"]["sha256"] in started and
            "ISSUANCE.md has SHA256" + refs["ISSUANCE.md"]["sha256"] in started, "Different actual acceptance or issued task")
    session, turn = singleton(rf"Actual native UUID({UUID}), turn({UUID})\.", started, "startup identity")
    checked_value(singleton(rf"Actual UUID({UUID}) and turn({UUID})", closed, "closed identity"), (session, turn), "same native turn")
    require(session != turn, "Duplicate session and turn")
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    output_inventory(closed, data, refs)
    handle = int(singleton(r"actual caller invocation[0-9a-f]+, outer(\d+),", started, "starting outer handle"))
    later, tool = singleton(r"Root separately reports outer(\d+) genuinely exited0 in ([a-f0-9]{6}); an exact outer exit or observation second was not supplied", closed, "root-observed exit")
    checked_value(int(later), handle, "matching outer handle")
    start = singleton(r"Native task_started(\d{4}-\d\d-\d\dT" + CLOCK + r")", closed, "native start")
    day = start.split("T")[0] + "T"
    native_end = day + singleton(r"and task_complete(" + CLOCK + r") were independently observed", closed, "native finish")
    measured, write, reopen, first = singleton(
        rf"Measured accepted_utc({CLOCK}) preceded exclusive literal creation({CLOCK}), then complete reopen/hash/equality({CLOCK})\. The first scientific input call was({CLOCK})",
        closed, "acceptance and first scientific read")
    checked_value(day + measured, ac["accepted_utc"], "assessor acceptance measurement")
    read_t, read_w, complete_t, complete_w = singleton(
        rf"READBACK's measured({CLOCK}) precedes its actual write({CLOCK})\. COMPLETION's measured({CLOCK}) precedes its actual write({CLOCK})",
        closed, "closing measurement versus physical write")
    checked_value((day + read_t, day + complete_t), (rb["readback_utc"], end["measured_utc"]), "saved clocks")
    clocks = [datetime.fromisoformat(s) for s in [start, *(day + t for t in (measured, write, reopen, first, read_t, read_w, complete_t, complete_w)), native_end]]
    require(all(left < right for left, right in zip(clocks, clocks[1:], strict=False)), "Enrollment chronology")
    return closed, {"input_review": refs[prep], "startup_review": refs[startup], "independent_final": refs[final],
                    "native_final": refs["NATIVE-FINAL.md"], "assessor_session": session, "assessor_turn": turn,
                    "native_task_complete_utc": native_end, "assessor_completion_utc": end["measured_utc"],
                    "observer_outer": {"attribution": "reported by Root", "handle": handle, "tool": tool,
                                       "exit_code": 0, "exact_finish_utc": None}}


def verify(data, refs, entry, row, details):
    n, oid = identify(entry)
    task, registration = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json"
    reg, ac, rb, end = (json.loads(data[k]) for k in (registration, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json"))
    checked_value(row, json.loads(data["ASSESSMENT.json"]), "saved original assessment")
    inputs = members(data["INPUTS.sha256"])
    for doc in (row, reg, ac, rb, end):
        checked_value(identify(doc), (n, oid), "native occurrence")
        check_zero(doc, required=doc is not ac)
    for doc in (reg, row, end):
        checked_value(doc["scientific_approval"], False, "formal approval")
    digest = inputs["RELEASE-ROW.tsv"]
    for doc in (reg, ac, row):
        checked_value(doc["original_release_row_sha256"], digest, "original physical digest")
    checked_value(row["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "reviewed acceptance")
    accepted = dict(ac, expected_sha256_from_caller=ac["expected_sha256"])
    check_controls(accepted, reg, task, registration, inputs, data, refs)
    checked_value(ac["verification"]["outcome"], "passed before scientific inspection", "original acceptance")
    for key in ("registered_inputs", "distinct_regular_nonsymlink_inputs", "positive_manifest_checks_passed"):
        checked_value(ac["verification"][key], len(inputs), "accepted sources")
    pins = data["EVIDENCE-PINS.sha256"]
    acceptance_line = (refs["ACCEPTANCE.json"]["sha256"] + "  ACCEPTANCE.json\n").encode()
    checked_value(pins.count(acceptance_line), 1, "saved acceptance evidence pin")
    controls = {k: refs[k]["sha256"] for k in (task, registration, "INPUTS.sha256")}
    verify_evidence_pins(pins.replace(acceptance_line, b""), inputs, controls)
    for name, r in refs.items():
        if "/reviewer-input/" in r["path"]:
            checked_value(sha(data[name]), inputs[name], "original source " + name)
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    verified = row["original"]
    checked_value(len(edge), 30, "physical edge width")
    for k, value in edge.items():
        if value or k in verified:
            checked_value(verified[k], value, "release field " + k)
    checked_value(sum(bool(v) for v in edge.values()), 8, "eight populated columns")
    require("The 22 other cells" in verified["extent"], "Missing blank-cell disclosure")
    for side in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", f"RELEASE-{side.upper()}.tsv")
        checked_value((len(node), node["id"]), (13, edge[side]), "full endpoint")
    normalized = {}
    for name, axis in row["axes"].items():
        normalized_details = {}
        for key, value in axis["details"].items():
            checked_value(set(value), {"locator", "reason", "uncertainty"}, "authored detail fields")
            normalized_details[key] = dict(value, locators=[value["locator"]])
        normalized[name] = dict(axis, details=normalized_details)
    axes = check_source_axes(dict(row, axes=normalized), {"categories": rb["axis_categories"]})
    checked_value(rb["axis_detail_counts"], {k: len(v) for k, v in DETAILS.items()}, "axis detail counts")
    checked_value((rb["outcome"], end["status"], end["verified_axes"], end["verified_details"]),
                  ("verified", "private_assessment_complete", 6, 19), "completed original")
    for doc, needed in ((rb, OUTPUTS), (end, OUTPUTS | {"READBACK.json"})):
        checked_value(verify_pins(doc["artifact_measurements"], data, refs, needed), needed, "entire artifact table")
    observer, disposition = begin_and_end(n, oid, digest, data, refs, ac, rb, end)
    decision = "; ".join(name + " " + axes[name] for name in AXES)
    require("Saved categories, in the required six-axis order, are " + decision + "." in observer, "Observer categories")
    observed = paragraph(observer, "Actual paper-reading extent ")
    require("PRIMARY.pdf" + inputs["PRIMARY.pdf"] in observed, "Independently inspected paper identity")
    check_command_inventory(paragraph(observer, "Process coverage is finite"), paragraph(observer, "Preserved operational history:"),
                            data["events.jsonl"])
    disposition.update({"assessor_paper_scope": row["paper_inspection"], "observer_paper_scope": observed,
                        "group_and_strain_scope": paragraph(observer, "The source account is attached"),
                        "raw_reference_scope": paragraph(observer, "Raw field/reference roles"),
                        "relation_and_endpoint_scope": paragraph(observer, "The relation and endpoint judgments"),
                        "observed_process_scope": paragraph(observer, "Process coverage is finite"),
                        "recoveries": paragraph(observer, "Preserved operational history:"),
                        "observer_readback_correction": paragraph(observer, "The independent verification's own initial"),
                        "input_count": len(inputs), "relation_basis": row["relation_interpretation"]})
    details["independent_disposition"] = disposition
    return digest, axes
