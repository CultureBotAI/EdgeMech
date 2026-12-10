"""Bind a combined native startup/final and a later independent outer-exit addendum, 2026-12-10.

Private inputs are the enrolled occurrence bundle and frozen September records. The existing
ledger receives only the original's saved decisions, with the author's and observer's limits.
"""

import json
import re
from datetime import datetime
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_comparison_review_20261210 import UUID, read_fields
from verified_native_continuation_20261210 import check_saved_cli_terminal
from verified_native_issued_reviews_20261210 import check_issuance
from verified_native_structured_observer_20261210 import checked_projection
from verified_native_table_20261210 import checked_value


def check_predecessor(reference, name, refs):
    checked_value((Path(reference["path"]).name, reference["sha256"]), (name, refs[name]["sha256"]),
                  "named predecessor and digest")


def check_later_outer(later, final, cfg, refs, original):
    checked_projection(later, {"ordinal": original, "reviewer": cfg["reviewer"],
                       "schema": "independent-outer-terminal-addendum-v1",
                       "native_terminal_independently_read": final["native"]["completed"]}, "later outer review")
    check_predecessor(later["prior_review"], cfg["final"], refs)
    checked_value(later["prior_review"]["unchanged"], True, "unchanged native review")
    checked_projection(later["outer_terminal"], {"handle": final["actual_launch"]["Root_outer_handle"],
                       "tool": cfg["outer_tool"], "exit_code": 0, "Root_observed_at_utc": None,
                       "reviewer_did_not_poll": True, "raw_outer_envelope_independently_opened": False}, "attributed caller")
    checked_value(later["scope"], {"one_actual_native_launch": True, "zero_new_quotes": True,
                  "credits": 0, "formal_admission": False}, "outer addendum scope")
    core.require(final["actual_launch"]["outer_terminal"].startswith("Not yet supplied at this report;")
                 and datetime.fromisoformat(final["observed_utc"]) < datetime.fromisoformat(later["recorded_utc"]),
                 "Different original and later observer cutoffs")


def verify(cfg, data, refs, entry, row, details):
    n, identifier = core.identify(entry)
    task, registration = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json"
    reg, ac, ar, rb, end, case, prep, final, later = (json.loads(data[name]) for name in
        (registration, "ACCEPTANCE.json", "ACCEPTANCE-READBACK.json", "READBACK.json", "COMPLETION.json", "CASE-IDENTITY.json",
         cfg["prep"], cfg["final"], cfg["later"]))
    checked_value(row, json.loads(data["ASSESSMENT.json"]), "saved assessment")
    for record in (reg, ac, row, rb, end, case):
        checked_value(core.identify(record), (n, identifier), "original")
    for record in (reg, rb, end, case, row["disposition"], final["state"]):
        check_zero(record, required=True)
        for k in ("new_literal_quotations", "new_literal_quote_allowance", "fresh47_words_used"):
            if k in record:
                checked_value(record[k], 0, k)
    controls = {f"control/{key}": refs[key]["sha256"] for key in (task, registration, "INPUTS.sha256")}
    inputs = members(data["INPUTS.sha256"])
    checked_projection(prep, {"reviewer": cfg["reviewer"], "disposition": "PASS_EXACT_PROSPECTIVE_NONBLIND_BOUNDARY"},
                       "prospective observer")
    checked_projection(final, {"schema": "independent-nonblind-native-result-readback-v1",
                       "reviewer": cfg["reviewer"], "accepted": True}, "combined independent disposition")
    check_predecessor(final["prior_review"], cfg["prep"], refs)
    checked_projection(reg, {"assessment_targets": 1, "research_files": len(inputs), "task_sha256": refs[task]["sha256"],
                       "manifest_sha256": refs["INPUTS.sha256"]["sha256"]}, "three registered controls")
    checked_value(set(reg["readable_controls"]), set(controls), "readable controls")
    check_issuance(data[task], data["ISSUANCE.md"], controls)
    checked_projection(prep["bindings"], {Path(k).name: v for k, v in controls.items()}, "prospectively reviewed controls")
    checked_projection(final["prompt"], {"whole_equal_saved_issuance": True, "task_prefix_and_expected_three_controls": True,
                       "bytes": len(data["ISSUANCE.md"]), "sha256": refs["ISSUANCE.md"]["sha256"]}, "actual issued controls")
    checked_value(ac["controls"], {k: {"expected_sha256": v, "measured_sha256": v} for k, v in controls.items()},
                  "three accepted controls")
    checked_projection(ac, {"exact_member_names_regular_nonsymlink_and_hashes_verified": True,
                       "positive_member_count_verified": len(inputs), "assessment_targets": 1}, "accepted source boundary")
    measured = {v["name"]: v["sha256"] for v in prep["membership"]["pins"]}
    checked_value(measured, inputs, "prospective inputs")
    core.require(len(measured) == len(prep["membership"]["pins"]) and all(v["match"] and v["regular_not_symlink"]
                 for v in prep["membership"]["pins"]), "Repeated or unverified input")
    checked_value(members(data["SOURCE-PINS.sha256"]), controls | {"reviewer-input/" + k: v for k, v in inputs.items()},
                  "original source pins")
    digest = inputs["RELEASE-ROW.tsv"]
    for key in ("EDGE-HEADER.tsv", "NODE-HEADER.tsv", "RELEASE-ROW.tsv", "RELEASE-OBJECT.tsv", "RELEASE-SUBJECT.tsv",
                "CASE-IDENTITY.json"):
        checked_value(core.sha(data[key]), inputs[key], "registered " + key)
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    checked_value(len(edge), 30, "complete release header")
    for key in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", f"RELEASE-{key.upper()}.tsv")
        core.require(len(node) == 13 and node["id"] == edge[key] == case[key], "Different released endpoint")
    expected = {k: v for k, v in edge.items() if v}
    size = len(data["RELEASE-ROW.tsv"])
    checked_value(row["release_row"], dict(expected, bytes=size, field_count=30, final_lf=True, sha256=digest,
                  empty_fields=sorted(k for k, v in edge.items() if not v)), "entire 30-column release row")
    checked_value(reg["original_release_row_sha256"], digest, "registered release row")
    for source in (case, ac):
        checked_projection(source, {"release_row_bytes": size, "release_row_sha256": digest}, "native row metadata")
    cmp_n = cfg["comparison"]
    checked_projection(prep["identity"], {"ordinal": n, "occurrence": identifier, "row_sha256": digest,
                       "row_bytes": size, "comparison_only_unreserved": cmp_n}, "prospective case")
    for source in (reg, row, case):
        checked_projection(source, {"assessment_targets": 1, "comparison_only_not_assigned": cmp_n}, "sole original")
    axes = core.categories(row["axes"])
    checked_value(final["saved_native_categories"], axes, "original independently observed categories")
    for key, axis in row["axes"].items():
        core.require(axis["reasoning"] and axis["uncertainty"] and axis["evidence_pointers"] and all(axis["details"].values()),
                     "Incomplete native axis")
        checked_value(rb["axis_checks"][key]["category"], axes[key], "reopened " + key)
        checked_value(sorted(rb["axis_checks"][key]["detail_fields_checked"]), sorted(axis["details"]), "detail keys")
    checked_value(sum(len(axis["details"]) for axis in row["axes"].values()), 19, "nineteen detail fields")
    outputs = ("ACCEPTANCE.json", "ACCEPTANCE-READBACK.json", "ASSESSMENT.json", "REPORT.md", "SOURCE-PINS.sha256")
    observed = {k: {"bytes": len(data[k]), "sha256": refs[k]["sha256"]} for k in
                (*outputs, "ISSUANCE.md", "READBACK.json", "COMPLETION.json", "NATIVE-FINAL.md", "events.jsonl", "cli.stderr")}
    checked_value(final["artifact_pins"], observed, "complete independent final artifact list")
    checked_value(rb["reopened_output_files"], {k: observed[k] for k in outputs}, "all five reopened originals")
    checked_projection(end, {"assessment_targets_completed": 1, "readback_sha256": refs["READBACK.json"]["sha256"],
                       "readback_bytes": len(data["READBACK.json"]), "readback_file": "READBACK.json"}, "one saved occurrence")
    session, turn = final["native"]["uuid"], final["native"]["turn"]
    core.require(re.fullmatch(UUID, session) and re.fullmatch(UUID, turn) and final["acceptance"]["own_record_uuid_omitted"]
                 and ac["assessor_identity"] == row["assessor_identity"] == end["assessor_identity"]
                 and not re.search(UUID, ac["assessor_identity"]), "Different literal versus independently observed identity")
    check_saved_cli_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    events = [json.loads(line) for line in data["events.jsonl"].splitlines()]
    commands = [e["item"] for e in events if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"]
    checked_projection(final["work"], {"command_execution_count": len(commands), "all_exit0": True,
                       "cli_stderr_bytes": len(data["cli.stderr"]), "all20_whole_positive_inputs_exposed": True},
                       "native observed work")
    core.require(all(cmd["exit_code"] == 0 for cmd in commands), "Different native command failures")
    checked_value(final["current_preservation"], {"all20_manifest_hashes_regular_nonlinks_exact_membership": True,
                  "three_control_pins_retained": True, "readback_all5_output_hash_size_links": True,
                  "completion_readback_pin_equal": True, "edge_row_30_fields_22_blank_names_equal": True,
                  "endpoint_columns": 13, "six_axes_and_exact19_detail_keys": True}, "independent preservation scope")
    accepted, reopened = ac["accepted_at_utc"], ar["reopened_and_hashed_at_utc"]
    checked_projection(ar, {"file": "ACCEPTANCE.json", "ordinal": n, "sha256": refs["ACCEPTANCE.json"]["sha256"],
                       "accepted_at_utc": accepted}, "acceptance readback")
    checked_projection(rb, {"accepted_at_utc": accepted, "acceptance_reopened_and_hashed_before_evidence_at_utc": reopened},
                       "author's acceptance ordering")
    checked_projection(final["acceptance"], {"sha256": refs["ACCEPTANCE.json"]["sha256"], "recorded_measured_utc": accepted,
                       "reopened_hash_clock": reopened, "positive_members": len(inputs), "expected_measured_control_pins_equal": True},
                       "observed acceptance")
    checked_value(final["completion_measured_utc"], end["completed_at_utc"], "original completion")
    order = [datetime.fromisoformat(v) for v in (accepted, reopened, final["acceptance"]["acceptance_readback_write_call"],
             final["acceptance"]["first_rubric_source_call"], rb["readback_checked_at_utc"], end["completed_at_utc"],
             final["native"]["completed"], final["observed_utc"])]
    core.require(all(a < b for a, b in zip(order, order[1:])), "Incorrect source or terminal order")
    check_later_outer(later, final, cfg, refs, n)
    details["independent_disposition"] = {"input_review": refs[cfg["prep"]], "independent_final": refs[cfg["final"]],
        "outer_addendum": refs[cfg["later"]], "original_cli_final": refs["NATIVE-FINAL.md"], "source_provenance": refs["SOURCE-PINS.sha256"],
        "delivered_issuance": refs["ISSUANCE.md"], "registered_research_inputs": len(inputs), "session": session, "turn": turn,
        "identity_qualification": final["acceptance"]["identity_limit"], "measured_acceptance_utc": accepted,
        "acceptance_reopened_utc": reopened, "measured_completion_utc": end["completed_at_utc"],
        "native_task_complete_utc": final["native"]["completed"], "original_outer_scope": final["actual_launch"]["outer_terminal"],
        "caller": later["outer_terminal"], "comparison_only": cmp_n, "verdict": final["scope"], "independent_limits": final["content_limits"],
        "personally_read_extent": row["access_and_rights"], "literature": row["axes"]["literature"],
        "source_fidelity": row["axes"]["source_fidelity"], "relation_basis": row["axes"]["relation"], "formal_scope": final["formal_fresh47"]}
    return digest, axes
