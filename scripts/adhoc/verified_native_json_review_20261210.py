"""Verify the structured independent M5 terminal review, its startup and own-case files.

Input consists of a pinned case bundle and a two-start observation. Return a private
disposition for one eligible original in the nonblind census. EdgeMech #590, 2026-12-10.
"""

import json
from pathlib import PurePosixPath

import nonblind_six_axis_coverage_20261209 as core
from task19_deposit_assessments_20261210 import check_zero
from verified_native_table_20261210 import checked_value, tsv, verify_saved_tables


def confirmed_terminal(authority, case, final):
    terminal = final["terminal"]
    caller = terminal["root_outer_process"]
    checked_value(caller["exit_code"], 0, "observed outer exit")
    checked_value(caller["handle"], authority["caller"], "observed outer caller")
    checked_value(caller["terminal_tool"], authority["exit_tool"], "outer tool")
    checked_value(terminal["recorded_at"], authority["completed"], "native terminal time")
    core.require(caller["provenance"].strip() and
                 terminal["turn_id"] == case["context"]["turn_id"] == final["recorded_context"]["turn_id"]
                 and PurePosixPath(terminal["rollout_snapshot"]["path"]).name.endswith(f"-{case['thread_id']}.jsonl")
                 and terminal["saved_final_matches_native_last_agent_message_bytes"] is True,
                 "Different native thread, turn, final or caller provenance")
    for key in ("native_task_complete_count", "native_turn_completed_count"):
        checked_value(terminal[key], 1, key)
    return terminal, caller


def measured_artifacts(final, out, expected_outputs, data, refs):
    artifacts = final["saved_artifacts"]
    core.require(set(artifacts) == expected_outputs | {"cli.stderr", "events.jsonl"},
                 "Different observed native file inventory")
    measured = {}
    for name, item in artifacts.items():
        core.require(PurePosixPath(item["path"]) == out / name and item["mode"] == "0600",
                     "Different observed native artifact path or mode")
        if name in expected_outputs:
            checked_value(item["bytes"], len(data[name]), name)
            checked_value(item["sha256"], refs[name]["sha256"], name)
            measured[name] = {"bytes": len(data[name]), "sha256": refs[name]["sha256"]}
    for name, key in (("cli.stderr", "cli_stderr"), ("events.jsonl", "events")):
        checked_value(artifacts[name], final["terminal"][key], name)
    core.require(artifacts["cli.stderr"]["sha256"] == core.sha(b"")
                 and artifacts["cli.stderr"]["bytes"] == 0 and artifacts["events.jsonl"]["bytes"] > 0,
                 "Unexpected native stream extent")
    return measured


def verify_observer_checks(authority, start, final):
    owner = authority["independent_owner"]
    checked_value(start["reviewer"], owner, "prospective independent observer")
    checked_value(final["owner"], owner, "terminal independent observer")
    required = authority["receipt_table"]["independent_check_names"]
    flags = final["independent_checks"]
    checked_value(flags["count"], len(required), "number of required independent checks")
    checked_value(sorted(flags["checks"]), required, "required independent checks")
    core.require(flags["all_pass"] is True and all(ok is True for ok in flags["checks"].values()),
                 "Failed independent check")


def verify_review(authority, data, refs, reg, row, original, inputs, controls, axes, value):
    final_name, start_name = authority["independent_final"], authority["prospective"]
    final, start = (json.loads(data[name]) for name in (final_name, start_name))
    number = reg["ordinal"]
    core.require(
        start["schema"] == "edgemech-independent-nonblind-startup-observation/v1"
        and start["startup_bindings_accepted"] is True
        and final["schema"] == "independent-nonblind-terminal-readback-v1"
        and final["disposition"] == "SAVED_NONBLIND_ASSESSMENT_AND_NATIVE_TERMINAL_CONFIRMED"
        and final["actual_readback_accepted"] is True
        and final["scientific_reassessment_performed"] is False,
        "Different independent observation or saved-artifact disposition",
    )
    check_zero(final, required=True)
    check_zero(start)
    verify_observer_checks(authority, start, final)
    prior = final["prior_startup"]
    core.require(
        PurePosixPath(prior["path"]).name == start_name
        and prior["sha256"] == refs[start_name]["sha256"] and prior["bytes"] == len(data[start_name])
        and prior["unchanged"] is True,
        "Different parent startup observation",
    )
    (case,) = [c for c in start["cases"] if c["ordinal"] == number]
    identity = final["identity"]
    common = ("ordinal", "occurrence_id", "comparator_only_ordinal")
    for key in common:
        checked_value(case[key], reg[key], f"registered startup {key}")
        checked_value(identity[key], reg[key], f"registered final {key}")
    for key in ("case_root", "output", "thread_id"):
        checked_value(case[key], identity[key], f"startup/final {key}")
    out = PurePosixPath(case["output"])
    core.require(case["recorded_task_matches"] is True and out.parent.name == f"case-{number}"
                 and out.name == f"reviewer-output-{number}-01"
                 and str(out.parent) == case["case_root"], "Different assessor task or output")
    row_sha = core.sha(tsv(original.values()))
    core.require(case["original_row_sha256"] == identity["original_release_row_sha256"] == row_sha,
                 "Different original row")
    for key, name in (("task_sha256", f"TASK-{number}-01.md"),
                      ("registration_sha256", f"REGISTRATION-{number}-01.json"),
                      ("manifest_sha256", "INPUTS.sha256")):
        checked_value(case[key], refs[name]["sha256"], f"startup {key}")
    initial = case["actual_native_input_hashcheck"]
    checked_value(initial["exit_code"], 0, "startup hashcheck exit")
    counts = [initial[k] for k in ("ok_inputs", "registered_inputs") if k in initial]
    core.require(counts and all(type(n) is int and n == len(inputs) for n in counts),
                 "Different startup source count")
    terminal, caller = confirmed_terminal(authority, case, final)
    checked_value(final["actual_saved_categories"], axes, "authored and observed axes")
    expected_outputs = set(data) - {final_name, start_name, *(PurePosixPath(k).name for k in controls)}
    measured = measured_artifacts(final, out, expected_outputs, data, refs)
    profile = authority["receipt_table"]
    verify_saved_tables(profile, measured, value)
    return {
        "independent_final": refs[final_name],
        "prospective_review": refs[start_name],
        "caller_record": refs[final_name],
        "caller": {"id": caller["handle"], "exit_code": caller["exit_code"],
                   "tool": caller["terminal_tool"], "task_complete_utc": terminal["recorded_at"],
                   "attribution": caller["provenance"]},
        "verdict": final["disposition"],
        "registered_research_inputs": len(inputs),
        "literature": row["axes"]["literature"],
        "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row["axes"]["relation"],
        "source_provenance": refs[profile["provenance_file"]],
        "category_attribution": final["category_attribution"],
        "observed_access_limits": final["access_and_evidence_limits"],
        "observer_readback_issue": final["retained_readback_issue"],
    }
