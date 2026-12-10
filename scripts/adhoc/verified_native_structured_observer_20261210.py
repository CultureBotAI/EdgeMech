"""Verify the structured observer's case, source, reading and terminal bindings, 2026-12-10.

The registered private bundle contains a comparison-only row, native author outputs, and
three separately dated observer reports. Only the enrolled target enters the coverage ledger.
"""

import json
import shlex
from collections import Counter
from datetime import datetime
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from kg_microbe_curation.identity import occurrence_id
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_comparison_review_20261210 import RELEASE, one, read_fields
from verified_native_continuation_20261210 import check_saved_cli_terminal
from verified_native_issued_reviews_20261210 import check_issuance
from verified_native_table_20261210 import checked_value

TERM_FILES = ("METPO-HISTORICAL-NODE.json", "METPO-TAGGED-NODE.json")
OUTPUTS = {"ISSUANCE.md", "ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "READBACK.json",
           "COMPLETION.json", "events.jsonl", "cli.stderr", "NATIVE-FINAL.md"}


def checked_projection(doc, required, label):
    checked_value({k: doc[k] for k in required}, required, label)


def verify_reads(start, inputs):
    reads = start["order"]["input_read_records"]
    checked_value(Counter(r["output_sha256"] for r in reads), Counter(inputs.values()), "observed input digests")
    core.require(all(r["exit_code"] == 0 and r["output_bytes"] > 0 for r in reads)
                 and len({r["item_id"] for r in reads}) == len(inputs), "Incomplete observed reads")


def command_events(events):
    indexed = {}
    for line, obj in enumerate(map(json.loads, events.splitlines()), 1):
        if obj["type"] in ("item.started", "item.completed") and obj["item"]["type"] == "command_execution":
            item = obj["item"]
            key = (item["id"], obj["type"])
            core.require(key not in indexed, "Duplicate command event")
            indexed[key] = (line, item)
    return indexed


def check_access_order(indexed, observations, acceptance, read_ids):
    positions = []
    for role in ("save_item", "reopen_item", "hash_item"):
        item_id = acceptance[role]
        begin, start = indexed[item_id, "item.started"]
        finish, item = indexed[item_id, "item.completed"]
        core.require(start["command"] == item["command"] and item["exit_code"] == 0, "Unsuccessful acceptance operation")
        positions.extend([begin, finish])
    core.require(positions == sorted(set(positions)), "Wrong acceptance operation order")
    for item_id in read_ids:
        begin = indexed[item_id, "item.started"][0]
        finish = indexed[item_id, "item.completed"][0]
        core.require(positions[-1] < begin < finish and observations[item_id]["event_line"] == finish,
                     "Input command outside observed post-acceptance boundary")
    first = min(read_ids, key=lambda item_id: indexed[item_id, "item.started"][0])
    checked_value(first, acceptance["first_scientific_item"], "first observed scientific read")


def verify_captured_files(start, inputs, events, case, acceptance):
    indexed = command_events(events)
    observed = {r["item_id"]: r for r in start["order"]["input_read_records"]}
    check_access_order(indexed, observed, acceptance, observed.keys())
    path = "case-" + str(case) + "/reviewer-output-" + str(case) + "-01/ACCEPTANCE.json"
    save, reopen, hashed = [indexed[acceptance[k], "item.completed"][1] for k in ("save_item", "reopen_item", "hash_item")]
    core.require("set -C\ncat > '" in save["command"] and path + "' <<'JSON'" in save["command"]
                 and path + "'" in reopen["command"] and "jq -e " in reopen["command"]
                 and reopen["aggregated_output"].splitlines() == ["true", acceptance["reopened_utc"]]
                 and "shasum -a 256 " in hashed["command"] and path + "'" in hashed["command"]
                 and hashed["aggregated_output"].split()[0] == acceptance["sha256"], "Different acceptance operations")
    names = []
    for item_id, read in observed.items():
        item = indexed[item_id, "item.completed"][1]
        shell, option, source = shlex.split(item["command"])
        command, path = shlex.split(source)
        parts = Path(path).parts
        core.require(Path(shell).name == "bash" and option == "-lc" and command == "cat"
                     and parts[-3:-1] == (f"case-{case}", "reviewer-input"), "Different observed input command")
        name = parts[-1]
        content = item["aggregated_output"].encode()
        checked_value((item["exit_code"], core.sha(content), len(content)), (0, inputs[name], read["output_bytes"]),
                      "captured file " + name)
        checked_value(read["output_sha256"], inputs[name], "observed input " + name)
        names.append(name)
    checked_value(sorted(names), sorted(inputs), "all named input reads")


def verify_member_cell(release, discrepancy):
    if discrepancy:
        checked_projection(discrepancy, {"field": "/release/edge_member_sha256", "verified": core.MEMBER_SHA}, "member basis")
        checked_value(release["edge_member_sha256"], discrepancy["authored"], "registered source discrepancy")
        core.require(discrepancy["authored"] != core.MEMBER_SHA, "Member discrepancy no longer present")
    else:
        checked_value(release["edge_member_sha256"], core.MEMBER_SHA, "author member SHA")


def verify_endpoints(data, inputs, row, comparator, discrepancy):
    release = row["release"]
    for name in RELEASE | {"EDGE-HEADER.tsv", "NODE-HEADER.tsv", *TERM_FILES}:
        checked_value(core.sha(data[name]), inputs[name], "input " + name)
    verify_member_cell(release, discrepancy)
    checked_projection(release, {"manifest_sha256": core.MANIFEST,
                       "node_member_sha256": "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5",
                       "row_file": "RELEASE-ROW.tsv", "row_sha256": inputs["RELEASE-ROW.tsv"],
                       "row_bytes_including_lf": len(data["RELEASE-ROW.tsv"])}, "frozen release")
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    other = read_fields(data, "EDGE-HEADER.tsv", "COMPARATOR-ONLY-ROW.tsv")
    checked_value(list(release["columns"].items()), list(edge.items()), "all ordered edge columns")
    core.require(len(edge) == len(other) == 30 and edge["subject"] == other["subject"]
                 and edge["predicate"] == other["predicate"] == "biolink:has_phenotype"
                 and {edge["object"], other["object"]} == {"METPO:1000698", "METPO:1000699"},
                 "Different signed target or comparator")
    checked_value(release["endpoints"]["header_file"], "NODE-HEADER.tsv", "node header")
    for role, name in (("subject", "RELEASE-SUBJECT.tsv"), ("object", "RELEASE-OBJECT.tsv")):
        record = release["endpoints"][role]
        actual = read_fields(data, "NODE-HEADER.tsv", name)
        checked_projection(record, {"file": name, "bytes_including_lf": len(data[name]), "sha256": inputs[name]}, role)
        checked_value(actual["id"], edge[role], "endpoint id")
        columns = record["columns"].copy()
        if role == "object":
            checked_value(columns["description"], {"verbatim_value_locator": TERM_FILES[0] + "#/meta/definition/val",
                          "release_value_locator": name + " line 1 column 4"}, "object description pointer")
            checked_value(data[TERM_FILES[0]], data[TERM_FILES[1]], "two ontology versions")
            term = json.loads(data[TERM_FILES[0]])
            checked_value(term["id"], "https://w3id.org/metpo/" + actual["id"].split(":")[1], "ontology term")
            columns["description"] = term["meta"]["definition"]["val"]
        core.require(len(actual) == 13, "Incomplete endpoint")
        checked_value(list(columns.items()), list(actual.items()), "all ordered " + role + " columns")
    other_node = read_fields(data, "NODE-HEADER.tsv", "COMPARATOR-ONLY-OBJECT.tsv")
    checked_value(other_node["id"], other["object"], "comparator endpoint")
    sha = inputs["COMPARATOR-ONLY-ROW.tsv"]
    other_id = occurrence_id(manifest_sha256=core.MANIFEST, member="merged-kg_edges.tsv", member_sha256=core.MEMBER_SHA,
                             row_number=comparator, row_sha256=sha)
    checked_projection(row["comparison_only"], {"ordinal": comparator, "occurrence_id": other_id,
                       "row_file": "COMPARATOR-ONLY-ROW.tsv", "row_sha256": sha,
                       "object_file": "COMPARATOR-ONLY-OBJECT.tsv", "object_sha256": inputs["COMPARATOR-ONLY-OBJECT.tsv"],
                       "object_id": other["object"]}, "comparison-only original")


def verify_observers(cfg, refs, prep, start, final, number):
    for doc in (prep, start, final):
        checked_value(doc["reviewer"], cfg["reviewer"], "independent observer")
        checked_value(doc["accepted"], True, "accepted independent disposition")
    checked_value(start["case"], number, "observed original")
    checked_value(start["status"], "ACTUAL_STARTUP_ACCEPTANCE_AND_INPUT_READ_VERIFIED_TERMINAL_PENDING", "startup status")
    checked_value(Path(start["static_review"]["path"]).name, cfg["prep"], "startup predecessor")
    checked_value(start["static_review"]["sha256"], refs[cfg["prep"]]["sha256"], "startup predecessor digest")
    checked_value(final["prior_reviews"], {key: cfg[role] + " " + refs[cfg[role]]["sha256"]
                  for key, role in (("input_caller", "prep"), ("startup", "start"))}, "final predecessors")
    checked_value((final["actual_identity"]["uuid"], final["actual_identity"]["turn_id"]),
                  (start["session"]["id"], start["context"]["turn_id"]), "enrolled session and turn")


def verify_addendum(cfg, docs, refs, entry, digest, final_clock):
    correction, independent = docs["correction"], docs["independent"]
    mismatch = cfg["authored_member_discrepancy"]
    enrolled = cfg["metadata_addendum"]
    for record in (correction, independent):
        checked_projection(record, {"frozen_assessment_sha256": refs["ASSESSMENT.json"]["sha256"],
                           "pointer": mismatch["field"], "preserved_original_value": mismatch["authored"],
                           "preserved_original_length": len(mismatch["authored"])}, "preserved source metadata")
        checked_projection(record["authority"], {"sha256": core.MANIFEST, "member": "merged-kg_edges.tsv"},
                           "authority for replacement")
        checked_projection(record["preservation"], {"ratings_changed": False, "case_count_delta": 0, "rerun": False,
                           "scientific_approval": False, "canonical_save": False, "calibration_credit": 0,
                           "production_credit": 0}, "metadata-only scope")
    checked_projection(correction, {"corrected_metadata_value": core.MEMBER_SHA, "corrected_value_length": 64},
                       "operator metadata correction")
    checked_projection(independent, {"disposition": "ACCEPTED_ADDITIVE_METADATA_CORRECTION_ONLY",
                       "reviewer": cfg["reviewer"], "correction_sha256": enrolled["correction"]["sha256"],
                       "prior_final_review_sha256": refs[cfg["final"]]["sha256"], "corrected_value": core.MEMBER_SHA,
                       "corrected_length": 64}, "independently accepted correction")
    for source in (correction["unchanged_original"], independent["identity"]):
        checked_projection(source, {"ordinal": entry["ordinal"], "occurrence_id": entry["occurrence_id"],
                           "row_sha256": digest}, "unchanged original")
    checked_value((correction["unchanged_original"]["comparison_only"], independent["identity"]["comparison_only_unassigned"]),
                  (cfg["comparison"], cfg["comparison"]), "unchanged comparison-only scope")
    checked_value(Path(independent["correction_path"]).name, Path(enrolled["correction"]["path"]).name, "correction file")
    core.require(not correction["preservation"]["frozen_files_modified"] and not independent["preservation"]["frozen_files_changed"]
                 and datetime.fromisoformat(final_clock) < datetime.fromisoformat(correction["measured_utc"])
                 < datetime.fromisoformat(independent["measured_utc"]), "Incorrect additive provenance")
    return {**enrolled, "operator_measured_utc": correction["measured_utc"], "independent_measured_utc": independent["measured_utc"],
            "disposition": independent["disposition"], "scope": independent["limits"], "case_count_delta": 0}


def verify(cfg, data, refs, entry, row, details, addendum):
    n, identifier = core.identify(entry)
    register, task = f"REGISTRATION-{n}-01.json", f"TASK-{n}-01.md"
    reg, accept, rb, end, prep, start, final = [json.loads(data[k]) for k in
        (register, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json", cfg["prep"], cfg["start"], cfg["final"])]
    checked_value(json.loads(data["ASSESSMENT.json"]), row, "authored assessment")
    for record in (reg, row):
        checked_value(core.identify(record), (n, identifier), "enrolled original")
    verify_observers(cfg, refs, prep, start, final, n)
    session = start["session"]["id"]
    for doc in (reg, row, accept, rb, end, final["interpretation_limits"]):
        check_zero(doc, required=True)
        for k in ("new_literal_words", "new_literal_quote_words", "new_literal_quote_allowance", "fresh47_words"):
            if k in doc:
                checked_value(doc[k], 0, k)
    for doc in (row, accept, rb, end):
        checked_projection(doc, {"thread_id": session, "ordinal": n}, "author identity")
    inputs = members(data["INPUTS.sha256"])
    controls = {"control/" + k: refs[k]["sha256"] for k in (task, register, "INPUTS.sha256")}
    controls_short = {Path(k).name: v for k, v in controls.items()}
    cmp_n = cfg["comparison"]
    digest = inputs["RELEASE-ROW.tsv"]
    checked_projection(reg, {"assessment_targets": 1, "comparison_only_ordinal": cmp_n, "research_files": len(inputs),
                       "task_sha256": refs[task]["sha256"], "manifest_sha256": refs["INPUTS.sha256"]["sha256"],
                       "original_release_row_sha256": digest, "dispatch_owner": "Root"}, "registration")
    checked_value(set(reg["readable_controls"]), set(controls), "registered controls")
    checked_projection(prep["case"], {"ordinal": n, "occurrence_id": identifier, "row_sha256": digest,
                       "assessment_targets": 1, "comparison_only_ordinal": cmp_n, "comparison_reserved": False},
                       "independent case")
    prep_controls = {Path(v["path"]).name: v["sha256"] for v in prep["controls"]}
    checked_projection(prep_controls, controls_short, "independent controls")
    check_issuance(data[task], data["ISSUANCE.md"], controls)
    checked_projection(start["issuance"], {"sha256": refs["ISSUANCE.md"]["sha256"], "task_exact_prefix": True,
                       "exact_recorded_user_bytes_equal": True}, "observed issued task")
    checked_projection(final["actual_identity"], {"issuance_sha256": refs["ISSUANCE.md"]["sha256"],
                       "issuance_exact_recorded_user": True}, "issued task at terminal")
    checked_value(accept["controls"], {k: {"expected": v, "actual": v} for k, v in controls.items()}, "accepted controls")
    checked_projection(accept, {"status": "accepted_exposed_nonblind", "refusals_or_failures": []}, "accepted scope")
    checked_value(accept["allowlist"], {"result": "passed", "manifest_entries": len(inputs), "unique_names": len(inputs),
                  "regular_nonsymlink_inputs": len(inputs), "sha256_matches": len(inputs),
                  "directory_names_equal_manifest_including_hidden": True, "regular_nonsymlink_controls": 3}, "allowlist")
    checked_value(start["acceptance"]["data"], accept, "acceptance observed at startup")
    verify_reads(start, inputs)
    verify_captured_files(start, inputs, data["events.jsonl"], n, final["acceptance"])
    discrepancy = cfg.get("authored_member_discrepancy")
    verify_endpoints(data, inputs, row, cmp_n, discrepancy)
    checked_projection(rb, {"status": "verified", "assessed_occurrences": 1, "comparison_only_ordinal": cmp_n,
                       "refusals_or_failures": [], "control_sha256_on_reopen": controls}, "reopened target")
    checked_value(rb["inputs"]["sha256_on_reopen"], inputs, "reopened inputs")
    def measured(name):
        return {"sha256": refs[name]["sha256"], "bytes": len(data[name])}
    checked_value(rb["reopened_outputs"], {k: measured(k) for k in ("ASSESSMENT.json", "REPORT.md", "ACCEPTANCE.json")},
                  "author output readback")
    checked_value(set(final["saved_artifacts"]), OUTPUTS, "all terminal artifacts")
    for k, receipt in final["saved_artifacts"].items():
        checked_projection(receipt, measured(k), "terminal " + k)
    axes = core.categories(row["axes"])
    checked_value(final["scientist_categories"], axes, "actual author categories")
    checks = final["independent_saved_checks"]
    checked_value(checks["current_controls"], controls_short, "terminal controls")
    for k, item in row["axes"].items():
        core.require(all(item.get(f) for f in ("details", "locators", "reasoning", "uncertainty", "evidence"))
                     and all(item["details"].values()), "Incomplete authored axis")
        checked_value(rb["axis_readback"]["axes"][k], {"category": axes[k], "detail_keys": sorted(item["details"])},
                      "readback " + k)
        checked_value(checks["axes"][k], {"category": axes[k], "details_exact": True, "nonempty_details": True,
                      "reasoning": True, "uncertainty": True, "locators": True}, "independent " + k)
    checked_value(sum(len(x["details"]) for x in row["axes"].values()), 19, "authored details")
    checked_projection(end, {"status": "completed_exposed_nonblind_review", "assessed_occurrences": 1,
                       "validated_axes": 6, "validated_detail_fields": 19, "readback_bytes": len(data["READBACK.json"]),
                       "readback_sha256": refs["READBACK.json"]["sha256"], "report_sha256": refs["REPORT.md"]["sha256"],
                       "assessment_sha256": refs["ASSESSMENT.json"]["sha256"]}, "native completion")
    check_saved_cli_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    terminal = final["terminal"]
    checked_projection(terminal, {"native_event": "turn.completed", "outer_exit": 0,
                       "completion_artifact_utc": end["completed_at_utc"], "stderr_bytes": len(data["cli.stderr"])},
                       "observed terminal")
    caller, tool = one(r"\bcaller(\d+) closed0 tool([a-f0-9]{6})\.", terminal["outer_source"], "outer caller")
    checked_value(int(caller), start["outer"]["root_reported_handle"], "original outer caller")
    acc_sha = refs["ACCEPTANCE.json"]["sha256"]
    accepted, reopened = accept["accepted_at_utc"], rb["acceptance_reopen"]["reopened_and_validated_at_utc"]
    checked_projection(rb["acceptance_reopen"], {"accepted_at_utc": accepted, "sha256": acc_sha,
                       "before_scientific_inspection": True, "jq_result": True}, "acceptance readback")
    checked_projection(final["acceptance"], {"actual_utc": accepted, "reopened_utc": reopened, "sha256": acc_sha,
                       "before_scientific_reading": True, "exact_thread_recorded": True}, "observed acceptance")
    moments = [datetime.fromisoformat(t) for t in (accepted, reopened, rb["assessment_checks_finished_at_utc"],
               end["completed_at_utc"], terminal["native_rollout_task_complete"], final["measured_utc"])]
    core.require(all(a < b for a, b in zip(moments, moments[1:])), "Inconsistent native clocks")
    details["independent_disposition"] = {"independent_final": refs[cfg["final"]], "input_review": refs[cfg["prep"]],
        "prospective_review": refs[cfg["start"]], "original_cli_final": refs["NATIVE-FINAL.md"],
        "delivered_issuance": refs["ISSUANCE.md"], "session": session, "turn": start["context"]["turn_id"],
        "measured_acceptance_utc": accepted, "acceptance_reopened_utc": reopened, "measured_completion_utc": end["completed_at_utc"],
        "caller": {"id": int(caller), "tool": tool, "exit_code": 0, "task_complete_utc": terminal["native_rollout_task_complete"],
                   "outer_observation": terminal["outer_source"]}, "registered_research_inputs": len(inputs),
        "verdict": final["scope"], "comparison_only": row["comparison_only"], "personally_read_extent": row["source_extent"],
        "independent_access": final["actual_reading"], "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row["axes"]["relation"], "process_qualification": final["interpretation_limits"],
        "diagnostics": final["diagnostics"], "literature": row["axes"]["literature"],
        "authored_member_discrepancy": discrepancy,
        "separate_metadata_correction": verify_addendum(cfg, addendum, refs, entry, digest, final["measured_utc"])}
    return digest, axes
