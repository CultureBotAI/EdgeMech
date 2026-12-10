"""Verify the paired Task 49 observer receipts and original saved six-axis assessments.

Inputs are enrolled original files, source manifests and the four independent reviews.
Return the September row hash, original categories and bounded private readback, 2026-12-10.
"""

import json
import re
from datetime import datetime
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_certificate_20261210 import check_controls, check_terminal, verify_pins
from verified_native_comparison_review_20261210 import UUID, read_fields
from verified_native_table_20261210 import checked_value
from verified_native_task47_markdown_20261210 import FINAL_OUTPUTS, OUTPUTS, check_source_axes

OBSERVER = ("INPUT-BOUNDARY-01.json", "CALLER-AND-PROMPT-02.json", "ACTUAL-STARTUP-03.json", "ACTUAL-FINAL-04.json")
CHECKS = """acceptance_hash all_25_reason_locator_uncertainty all_input_hashes all_output_files_regular_nonlink
categories_allowed completion_saved_hashes evidence_input_tail_equals_manifest evidence_pin_hashes exact_19_details
exact_input_membership exact_six_axes identity_equals_registration inputs_regular_nonlink readback_categories
readback_detail_keys readback_saved_hashes row_hash_equals_actual three_control_pins_equal_evidence zero_credit_quote""".split()


def paired(rows, key, ordinal, roster):
    checked_value(len(rows), len(roster), "paired observer row count")
    result = {str(row[key]): row for row in rows}
    checked_value(set(result), {str(n) for n in roster}, "paired observer originals")
    return result[str(ordinal)]


def named(source, name, refs):
    checked_value(Path(source["path"]).name, name, "observer source name")
    checked_value(source["sha256"], refs[name]["sha256"], "observer source hash")


def issued_with_scaffold(task, issued, controls):
    core.require(issued.startswith(task), "Original registered task missing from issuance")
    body = issued[len(task):].decode()
    binding = "\nIndependent caller-issued SHA256 bindings for this unchanged case task:\n"
    checked_value(body.count(binding), 1, "distinct caller-issued section")
    lines = [line for line in body.splitlines() if line.startswith("control/")]
    checked_value(lines, [f"{k} {v}" for k, v in controls.items()], "literal issued control entries")


def release_projection(edge, released):
    checked_value(len(edge), 30, "release columns")
    for key, value in edge.items():
        if value or key in released:
            checked_value(released[key], value, "original field " + key)
    if "columns_8_through_30" in released:
        checked_value(released["columns_8_through_30"],
                      "All empty, including publications, explicit source locator, unit and value.",
                      "blank release field statement")
        checked_value(list(edge.values())[7:], [""] * 23, "blank release columns 8 through 30")
    else:
        empty = re.findall(r"\bincluding the (\d+) empty cells\.", released["extent"])
        checked_value(empty, [str(sum(value == "" for value in edge.values()))], "number of empty release cells")


def measure_chronology(acceptor_clock, start, readback_clock, completion_clock, final):
    acceptance = start["acceptance"]
    checked_value(acceptance["measured_verification_clock"], acceptor_clock, "independently read acceptance clock")
    checked_value(final["completion_clock"], completion_clock, "assessor completion clock")
    dates = [start["native_started_at"], acceptor_clock, acceptance["actual_write_call_at"], acceptance["write_result_at"],
             acceptance["reopened_and_hashed_result_at"], acceptance["first_scientific_input_call_at"], readback_clock,
             completion_clock, final["actual_completion_file_write_call_at"], final["native"]["timestamp"]]
    clocks = list(map(datetime.fromisoformat, dates))
    core.require(all(a <= b for a, b in zip(clocks, clocks[1:], strict=False)) and clocks[4] < clocks[5], "Native chronology")


def review_pair(data, refs, ordinal, roster):
    boundary, caller, start, final = (json.loads(data[k]) for k in OBSERVER)
    checked_value(boundary["status"], "PASS_EXACT_TWO_INPUT_BOUNDARIES; CALLER_REVIEW_PENDING", "input review")
    checked_value(caller["status"], "PASS_EXACT_TWO_PROSPECTIVE_CALLERS_AND_COMPLETE_STDIN", "caller review")
    checked_value(boundary["reviewer"], caller["reviewer"], "prospective reviewer")
    checked_value(start["reviewer"], final["reviewer"], "actual reviewer")
    checked_value((caller["reviewer"], final["reviewer"]), ("existing independent179", "/root/first28_binding179"),
                  "enrolled observer identities")
    checked_value(boundary["disposition"]["input_boundary_pass"], True, "input boundary decision")
    checked_value(caller["disposition"]["exact_source_and_complete_prompt_pass"], True, "full prompt decision")
    checked_value(start["disposition"], "PASS_EXACT_TWO_STARTUPS_ACCEPTANCE_BEFORE_EVIDENCE", "startup review")
    checked_value(final["disposition"], "PASS_BOTH_ACTUAL_NATIVE_TERMINALS_AND_SAVED_ARTIFACT_READBACK", "terminal review")
    named(caller["prior_input_review"], OBSERVER[0], refs)
    checked_value(len(start["prior_reports"]), 2, "startup source count")
    for prior, name in zip(start["prior_reports"], OBSERVER, strict=False):
        named(prior, name, refs)
    named(final["prior_startup"], OBSERVER[2], refs)
    return (paired(boundary["cases"], "ordinal", ordinal, roster), paired(caller["callers"], "ordinal", ordinal, roster),
            paired(start["cases"], "case", ordinal, roster), paired(final["cases"], "case", ordinal, roster))


def verify(cfg, data, refs, entry, row, details):
    n, oid = core.identify(entry)
    bound, caller, start, final = review_pair(data, refs, n, cfg["roster"])
    task, registration, launcher = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json", f"INVOKE-ASSESSMENT-{n}-01.sh"
    reg, ac, rb, end = (json.loads(data[name]) for name in (registration, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json"))
    inputs = members(data["INPUTS.sha256"])
    checked_value(json.loads(data["ASSESSMENT.json"]), row, "saved assessment")
    for doc in (bound, reg, ac, rb, end, row):
        checked_value(core.identify(doc), (n, oid), "enrolled original")
        check_zero(doc)
    for doc in (reg, row.get("scope", row), end):
        check_zero(doc, required=True)
        checked_value(doc["scientific_approval"], False, "formal approval")
    accepted = ac
    if "expected_sha256" in ac:
        core.require("expected_sha256_from_caller" not in ac, "Multiple issued expectations")
        accepted = dict(ac, expected_sha256_from_caller=ac["expected_sha256"])
    check_controls(accepted, reg, task, registration, inputs, data, refs, issuance_check=issued_with_scaffold)
    controls = {key: refs[key]["sha256"] for key in (task, registration, "INPUTS.sha256")}
    expected_controls = {"control/" + k: v for k, v in controls.items()}
    for observed in (bound["controls"].values(), caller["expected_visible_controls"]):
        items = list(observed)
        checked_value(len(items), 3, "observer control count")
        checked_value({r["path"]: r["sha256"] for r in items}, expected_controls, "observer controls")
    checked_value(final["exact_controls"], controls, "final controls")
    checked_value(members(data["EVIDENCE-PINS.sha256"].replace(b"  ../", b"  ")), expected_controls |
                  {"reviewer-input/" + k: v for k, v in inputs.items()}, "all evidence and controls")
    for name, ref in refs.items():
        if "/reviewer-input/" in ref["path"]:
            checked_value(ref["sha256"], inputs[name], "original file " + name)
    for doc in (reg, ac, row):
        checked_value(doc["original_release_row_sha256"], inputs["RELEASE-ROW.tsv"], "literal September row")
    checked_value(bound["row_sha256"], inputs["RELEASE-ROW.tsv"], "independently registered row")
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    released = row.get("release_fields", row.get("release_read"))
    release_projection(edge, released)
    for side in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", "RELEASE-" + side.upper() + ".tsv")
        checked_value((len(node), node["id"]), (13, edge[side]), "released endpoint")
    validation_row = row
    if "detail_keys" in rb:
        validation_axes = {}
        for name, axis in row["axes"].items():
            checked_value(sorted(rb["detail_keys"][name]), sorted(axis["details"]), "saved detail names")
            validation_details = {}
            for key, detail in axis["details"].items():
                checked_value(set(detail), {"locator", "reason", "uncertainty"}, "authored detail fields")
                validation_details[key] = dict(detail, locators=[detail["locator"]])
            validation_axes[name] = dict(axis, details=validation_details)
        validation_row = dict(row, axes=validation_axes)
    axes = check_source_axes(validation_row, rb)
    checked_value(final["attributed_categories"], axes, "independently reopened categories")
    checked_value(final["all_checks_pass"], True, "independent final result")
    checked_value(final["independent_saved_data_checks"], dict.fromkeys(CHECKS, True), "independent evidence checks")
    checked_value(row["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "assessor acceptance")
    checked_value(start["acceptance"]["sha256"], refs["ACCEPTANCE.json"]["sha256"], "independent measured acceptance")
    checked_value(start["acceptance"]["bytes"], len(data["ACCEPTANCE.json"]), "acceptance size")
    checked_value(start["acceptance"]["saved_readback_before_first_evidence"], True, "acceptance before evidence")
    checked_value(bound["whole_membership_exact"], True, "exact input membership")
    checked_value(bound["all_regular_nonlinks"], True, "regular input files")
    for count in (bound["positive_inputs"], final["input_count"]):
        checked_value(count, len(inputs), "input count")
    checked_value(final["evidence_pin_count"], len(inputs) + 3, "controls and input count")
    if "measured_files" in rb:
        checked_value(ac["outcome"], "PASS", "acceptance")
        checked_value(ac["matching_input_sha256"], len(inputs), "matched inputs")
        checked_value(end["verification"], "PASS", "completion")
        checked_value([end["assessed_occurrences"], end["verified_axes"], end["verified_axis_specific_details"]], [1, 6, 19], "assessed unit")
    else:
        checked_value(ac["verification"]["outcome"], "pass", "acceptance")
        checked_value(ac["verification"]["verified_positive_sha256"], len(inputs), "matched inputs")
        checked_value(end["status"], "complete", "completion")
        checked_value(rb["measured_bytes"], {k: len(data[k]) for k in OUTPUTS}, "all reopened sizes")
    checked_value(rb.get("result", rb.get("verification_outcome")).lower(), "pass", "readback")
    for doc, required in ((rb, OUTPUTS), (end, OUTPUTS | {"READBACK.json"}), (final, FINAL_OUTPUTS)):
        table = doc.get("measured_files", doc.get("measured_sha256", doc.get("artifacts")))
        checked_value(verify_pins(table, data, refs, required), required, "complete artifact table")
    core.require(all(v["regular_nonlink"] is True for v in final["artifacts"].values()), "Nonregular reviewed output")
    named(caller["source"], launcher, refs)
    checked_value(start["caller_sha256"], refs[launcher]["sha256"], "actual launcher")
    prompt = caller["complete_prospective_stdin"]
    checked_value(prompt["full_read"], "2d3e32", "prospective full-read tool result")
    checked_value((prompt["bytes"], prompt["sha256"]), (len(data["ISSUANCE.md"]), refs["ISSUANCE.md"]["sha256"]),
                  "complete saved and prospectively reviewed issuance")
    actual = start["actual_user_message"]
    checked_value(actual, {"bytes": prompt["bytes"], "sha256": prompt["sha256"], "equals_reviewed_complete_prompt": True}, "actual prompt")
    native = final["native"]
    session, turn = start["native_thread"], start["native_turn"]
    core.require(re.fullmatch(UUID, session) and re.fullmatch(UUID, turn) and session != turn and
                 native["history"].endswith(session + ".jsonl"), "Native session identity")
    checked_value((native["type"], native["turn_id"], native["final_message_equals_saved_native_final"]),
                  ("task_complete", turn, True), "native terminal")
    checked_value(native["last_agent_message_sha256"], refs["NATIVE-FINAL.md"]["sha256"], "last native message")
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    stream = data["events.jsonl"].splitlines(keepends=True)
    stream_end = native["stream_terminal"]
    checked_value((stream_end["line"], stream_end["type"], stream_end["raw_line_sha256"]),
                  (len(stream), "turn.completed", core.sha(stream[-1])), "observed final stream line")
    complete_at = end.get("completed_at_utc", end.get("measured_completion_utc"))
    measure_chronology(ac.get("verified_at_utc", ac.get("accepted_utc")), start, rb["readback_utc"], complete_at, final)
    outer = final["outer"]
    checked_value(outer["handle"], start["outer"]["handle"], "same caller")
    checked_value(outer["exit_code"], 0, "observed outer exit")
    core.require(re.fullmatch("[0-9a-f]{6}", outer["root_result_tool"]) and outer["exact_finish_time"] is None and
                 outer["evidence"] == "Root direct report; not polled by reviewer", "Outer attribution and time")
    extent = final["source_read_extent"]
    checked_value(extent["pdf_sha256"], inputs["PRIMARY.pdf"], "observed article")
    checked_value((extent["doi"], extent["pdf_sha256"]), (bound["paper"]["doi"], bound["paper"]["sha256"]), "enrolled paper")
    core.require(extent["actual_calls"] and extent["limits"], "Missing source access or qualifications")
    details["independent_disposition"] = {"input_review": refs[OBSERVER[0]], "caller_review": refs[OBSERVER[1]],
        "startup_review": refs[OBSERVER[2]], "independent_final": refs[OBSERVER[3]], "native_final": refs["NATIVE-FINAL.md"],
        "assessor_session": session, "assessor_turn": turn, "native_task_complete_utc": native["timestamp"],
        "assessor_completion_utc": complete_at, "input_count": len(inputs), "observer_source_extent": extent,
        "source_role_boundaries": bound["source_roles"], "command_result_scope": final["command_result_summary"],
        "observer_outer": outer, "assessor_relation_basis": row["axes"]["relation"]}
    return inputs["RELEASE-ROW.tsv"], axes
