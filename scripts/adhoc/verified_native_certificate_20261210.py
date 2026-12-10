"""Verify registered nonblind assessment and observer receipts for Tasks 41–45, 2026-12-10.

Consumes the original private artifacts through the existing authenticated bundle reader.
The append records the author and observer scopes under their own names and cutoffs.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_combined_observer_20261210 import check_predecessor
from verified_native_comparison_review_20261210 import UUID, read_fields
from verified_native_issued_reviews_20261210 import check_issuance
from verified_native_table_20261210 import checked_value, verify_authored_axis_evidence

NODE_DETAILS = {"authority_version", "category_fit", "definition", "identity", "label", "rank_or_type"}
DETAILS = {"claim": {"assertion_scope"}, "literature": {"search_scope"},
           "relation": {"direction", "domain_range", "qualifiers", "specificity"},
           "subject_node": NODE_DETAILS, "object_node": NODE_DETAILS, "source_fidelity": {"source_binding"}}


def verify_pins(table, data, refs, required):
    if isinstance(table, list):
        named = {r["file"]: r for r in table}
        checked_value(len(named), len(table), "unique output names")
    else:
        named = table
    core.require(required <= named.keys(), "Incomplete authenticated output table")
    for name, record in named.items():
        digest = record["sha256"] if isinstance(record, dict) else record
        checked_value(digest, refs[name]["sha256"], "stored digest of " + name)
        if isinstance(record, dict):
            checked_value(record["bytes"], len(data[name]), "stored size of " + name)
    return set(named)


def check_controls(accepted, reg, task, registration, inputs, data, refs, *, issuance_check=check_issuance):
    controls = {"control/" + name: refs[name]["sha256"] for name in (task, registration, "INPUTS.sha256")}
    checked_value(reg["task_sha256"], controls["control/" + task], "registered task")
    checked_value(reg["manifest_sha256"], controls["control/INPUTS.sha256"], "registered manifest")
    checked_value(reg["research_files"], len(inputs), "registered research count")
    checked_value(reg["assessment_targets"], 1, "registered original count")
    checked_value(reg["readable_controls"], list(controls), "registered control order")
    issuance_check(data[task], data["ISSUANCE.md"], controls)
    if "expected_sha256_from_caller" in accepted:
        checked_value(accepted["expected_sha256_from_caller"], controls, "original caller-issued controls")
        checked_value(accepted["measured_sha256"], controls, "independently measured controls")
        core.require(not {"controls", "bindings", "control_pins"}.intersection(accepted),
                     "Ambiguous accepted control declarations")
        return
    bound = accepted.get("controls", accepted.get("bindings", accepted.get("control_pins")))
    checked_value(set(bound), set(controls), "accepted controls")
    for name, digest in controls.items():
        record = bound[name]
        fields = set(record) - {"match"}
        core.require(fields in ({"expected_sha256", "measured_sha256"}, {"expected_sha256", "actual_sha256"},
                                {"expected", "actual"}), "Unexpected accepted control layout")
        core.require(all(record[key] == digest for key in fields) and record.get("match", True) is True,
                     "Distinct accepted control digest")


def check_terminal(stream, saved, session):
    records = [json.loads(line) for line in stream.splitlines()]
    core.require(len(records) >= 4, "Incomplete CLI lifecycle")
    checked_value(records[0], {"type": "thread.started", "thread_id": session}, "CLI thread")
    lifecycle = [record["type"] for record in records if record["type"] not in ("item.started", "item.completed")]
    checked_value(lifecycle, ["thread.started", "turn.started", "turn.completed"], "CLI lifecycle")
    checked_value(records[-1]["type"], "turn.completed", "CLI termination")
    final = records[-2]
    core.require(final["type"] == "item.completed" and final["item"]["type"] == "agent_message",
                 "No final agent message before the turn completed")
    message = final["item"]["text"].encode()
    core.require(saved in (message, message + b"\n"), "Different final agent message")


def recorded(doc, pointers):
    return {p: core.at_pointer(doc, p) for p in pointers}


def observed_outer_399(data, ref, original):
    # The source gives one instantaneous observation, a shared interval for two
    # named callers and one more instantaneous observation.
    token = r"(\d+)/(\d+) tool([0-9a-f]{6})"
    clock = r"(\d{2}:\d{2}:\d{2})"
    pattern = (r"All four Root outer calls have now exited0:" + token + " observed" + clock + ";"
               + token + " and" + token + " observed in the" + clock + "–" + clock + " interval;"
               + token + " observed" + clock + r"\. These observation clocks are not invented exact process-finish times\.")
    matches = re.findall(pattern, data.decode())
    core.require(len(matches) == 1, "Missing unique Task46 root exit observation")
    fields = matches[0]
    groups = [(fields[0:3], fields[3], fields[3]), (fields[4:7], fields[10], fields[11]),
              (fields[7:10], fields[10], fields[11]), (fields[12:15], fields[15], fields[15])]
    core.require(len({key[0] for key, _, _ in groups}) == 4, "Repeated caller ordinal")
    for (n, handle, tool), first, last in groups:
        if int(n) == original:
            core.require(first <= last, "Reversed caller observation interval")
            return {"source": ref, "ordinal": original, "handle": int(handle), "tool": tool, "exit_code": 0,
                    "observed_from_utc": "2026-12-10T" + first + "Z", "observed_through_utc": "2026-12-10T" + last + "Z",
                    "exact_outer_finish_timestamp": None}
    raise ValueError("No caller observation for this original")


def confirm_observer_caller(details, later):
    """Match the subsequent root observation to the named caller in the independent original."""
    if "observer_scope" in details:
        previous = details["observer_scope"]
        checked_value(previous["outer_handle"], later["handle"], "independent outer handle")
        if previous["outer_status"] == "pending_at_independent_cutoff":
            return
        checked_value(previous["outer_status"], "coordinator_reported_exit_zero", "earlier outer result")
        clock = r"(\d{2}:\d{2}:\d{2})"
        pattern = r"exit0 (?:in )?tool([0-9a-f]{6}) observed(?: within)?" + clock + "(?:–" + clock + r")?Z[,;]"
        match = re.match(pattern, previous["outer_statement"])
        core.require(match, "Missing observed exit, tool or clock in the independent final")
        tool, first, last = match.groups()
        observed = ("2026-12-10T" + first + "Z", "2026-12-10T" + (last or first) + "Z")
    else:
        previous = details["independent_scope"]["/outer_terminal_attributed_to_Root"]
        checked_value(previous["handle"], later["handle"], "independent outer handle")
        checked_value(previous["exit_code"], later["exit_code"], "independent outer exit")
        tool = previous["tool"]
        observed = (previous["observed_utc"], previous["observed_utc"])
    checked_value(tool, later["tool"], "independent outer tool")
    checked_value(observed, (later["observed_from_utc"], later["observed_through_utc"]), "independent outer window")


def check_startup(spec, startup, prep, refs, reviewer, session, turn):
    prior = core.at_pointer(startup, spec["prior"])
    if isinstance(prior, dict):
        check_predecessor(prior, prep, refs)
    else:
        checked_value(prior, refs[prep]["sha256"], "startup prospective review hash")
    checked_value(startup["reviewer"], reviewer, "same independent observer")
    checked_value(core.at_pointer(startup, spec["session"]), session, "actual startup session")
    checked_value(core.at_pointer(startup, spec["turn"]), turn, "actual startup turn")
    pointer, decision = spec["decision"]
    checked_value(core.at_pointer(startup, pointer), decision, "actual startup decision")
    checked_value(startup["acceptance"]["sha256"], refs["ACCEPTANCE.json"]["sha256"],
                  "independently observed acceptance")
    checked_value(core.at_pointer(startup, spec["issuance"]), refs["ISSUANCE.md"]["sha256"],
                  "independently observed issuance")


def verify(cfg, data, refs, entry, row, details):
    original, identifier = core.identify(entry)
    task, registration = f"TASK-{original}-01.md", f"REGISTRATION-{original}-01.json"
    reg, ac, rb, end, final = (json.loads(data[name]) for name in
                               (registration, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json", cfg["final"]))
    checked_value(json.loads(data["ASSESSMENT.json"]), row, "original assessment")
    for doc in (reg, ac, rb, end, row):
        checked_value(doc["ordinal"], original, "source ordinal")
        checked_value(doc.get("occurrence_id", doc.get("target_id")), identifier, "source occurrence")
        check_zero(doc)
    if "approval_fields" in cfg:
        for doc, key in zip((reg, end), cfg["approval_fields"], strict=True):
            checked_value(doc[key], False, "formal approval")
            for credit in ("calibration_credit", "production_credit"):
                checked_value(doc[credit], 0, credit)
    else:
        for doc in (reg, end):
            check_zero(doc, required=True)
    inputs = members(data["INPUTS.sha256"])
    check_controls(ac, reg, task, registration, inputs, data, refs)
    source_files = {n for n, ref in refs.items() if "/reviewer-input/" in ref["path"]}
    core.require({"RELEASE-ROW.tsv", "RELEASE-OBJECT.tsv", "RELEASE-SUBJECT.tsv",
                  "EDGE-HEADER.tsv", "NODE-HEADER.tsv"} <= source_files, "Missing release inputs")
    for name in source_files:
        checked_value(inputs[name], refs[name]["sha256"], "registered source " + name)
    digest = inputs["RELEASE-ROW.tsv"]
    checked_value(reg["original_release_row_sha256"], digest, "registered release")
    checked_value(core.at_pointer(row, cfg["row_digest_pointer"]), digest, "authored release")
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    checked_value(len(edge), 30, "release columns")
    checked_value(edge["object"], cfg["target_term"], "enrolled released target")
    if "nonempty_edge_fields" in cfg:
        authored_edge = core.at_pointer(row, cfg["nonempty_edge_fields"])
        populated = {k: v for k, v in edge.items() if v}
        checked_value({k: authored_edge[k] for k in populated}, populated, "authored nonempty original fields")
    if "release_fields" in cfg:
        checked_value(core.at_pointer(row, cfg["release_fields"]), edge, "all authored release fields")
    if "split_release_fields" in cfg:
        fields = core.at_pointer(row, cfg["split_release_fields"])
        checked_value(fields["populated"], {k: v for k, v in edge.items() if v}, "nonempty released fields")
        checked_value(sorted(fields["empty"]), sorted(k for k, v in edge.items() if not v), "empty released fields")
    comparison = reg.get("comparison_only_ordinal", reg.get("comparison_only_not_assigned"))
    checked_value(comparison, cfg["comparison"], "comparison-only enrollment")
    core.require(comparison != original, "Self comparison")
    for side in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", "RELEASE-" + side.upper() + ".tsv")
        checked_value((len(node), node["id"]), (13, edge[side]), "released endpoint")
    checked_value(core.at_pointer(final, cfg["decision"][0]), cfg["decision"][1], "independent disposition")
    for pointer, want in cfg["claims"].items():
        checked_value(core.at_pointer(final, pointer), want, pointer)
    axes = core.categories(row["axes"])
    checked_value(core.at_pointer(final, cfg["axis_pointer"]), axes, "six independently observed categories")
    checked_value(core.categories(core.at_pointer(rb, cfg["readback_categories"])), axes, "reopened six categories")
    for key, axis in row["axes"].items():
        verify_authored_axis_evidence(key, {**axis, "sources": axis.get("source_pointers", axis.get("sources"))},
                                     structured=False)
        core.require(set(axis["details"]) == DETAILS[key] and all(axis["details"].values()),
                     "Missing required authored detail for " + key)
    required = {"ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md"}
    reopened = verify_pins(core.at_pointer(rb, cfg["readback_table"]), data, refs, required)
    observed = verify_pins(core.at_pointer(final, cfg["output_pins"]), data, refs,
                           reopened | {"READBACK.json", "COMPLETION.json", "NATIVE-FINAL.md", "ISSUANCE.md"})
    checked_value(observed, {n for n, ref in refs.items() if f"/reviewer-output-{original}-01/" in ref["path"]}
                  - set(cfg.get("separate_output_pins", [])), "complete observer output roster")
    if "events.jsonl" in cfg.get("separate_output_pins", []):
        checked_value(final["native"]["events_sha256"], refs["events.jsonl"]["sha256"], "CLI event digest")
        checked_value(final["native"]["events_bytes"], len(data["events.jsonl"]), "CLI event bytes")
        checked_value(final["native"]["cli_stderr_bytes"], len(data["cli.stderr"]), "CLI error bytes")
    rd = end.get("readback", end.get("readback_sha256"))
    if "completion_pin_table" in cfg:
        signed = core.at_pointer(end, cfg["completion_pin_table"])
        verify_pins(signed, data, refs, reopened | {"READBACK.json"})
        rd = signed["READBACK.json"]
    if "completion_sidecar" in cfg:
        sidecar_files = {"COMPLETION.json"}
        if cfg.get("sidecar_includes_reopened_outputs"):
            sidecar_files |= reopened | {"READBACK.json"}
        checked_value(members(data["COMPLETION.sha256"]), {k: refs[k]["sha256"] for k in sidecar_files},
                      "detached completion files")
        for pointer, name in cfg["completion_sidecar"].items():
            checked_value(core.at_pointer(final, pointer), refs[name]["sha256"], "observed detached " + name)
    if isinstance(rd, dict):
        checked_value(rd["file"], "READBACK.json", "completion readback name")
        checked_value(rd["bytes"], len(data["READBACK.json"]), "completion readback size")
        rd = rd["sha256"]
    checked_value(rd, refs["READBACK.json"]["sha256"], "completion readback hash")
    for pointer, expected in cfg.get("completion_claims", {}).items():
        checked_value(core.at_pointer(end, pointer), expected, "saved completion " + pointer)
    for pointer, name in cfg["prior_pins"].items():
        reference = core.at_pointer(final, pointer)
        if isinstance(reference, dict):
            check_predecessor(reference, name, refs)
        else:
            checked_value(reference, refs[name]["sha256"], "prior observer hash")
    if "prospective_decision" in cfg:
        prep = json.loads(data[cfg["prep"]])
        checked_value(prep["reviewer"], final["reviewer"], "independent prospective reviewer")
        checked_value(prep["disposition"], cfg["prospective_decision"], "independent prospective decision")
        checked_value(core.identify(prep["case"]), (original, identifier), "prospectively enrolled original")
        checked_value(prep["case"]["original_release_row_sha256"], digest, "prospective original digest")
    session = core.at_pointer(final, cfg["session_pointer"])
    turn = core.at_pointer(final, cfg["turn_pointer"])
    core.require(re.fullmatch(UUID, session) and re.fullmatch(UUID, turn), "Missing observer session or turn")
    if "startup" in cfg:
        spec = cfg["startup"]
        startup = json.loads(data[spec["name"]])
        check_startup(spec, startup, cfg["prep"], refs, final["reviewer"], session, turn)
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    observed_terminal = core.at_pointer(final, cfg["terminal_pointer"])
    scope = {"input_review": refs[cfg["prep"]], "independent_final": refs[cfg["final"]],
             "native_final": refs["NATIVE-FINAL.md"], "assessor_session": session, "assessor_turn": turn,
             "input_count": len(inputs), "qualified_source_projections": sorted(source_files),
             "comparison_only": comparison,
             "independent_scope": recorded(final, cfg["scope_pointers"]),
             "assessor_scope": recorded(row, cfg["author_scope_pointers"]), "final_observation": observed_terminal}
    if "later" in cfg:
        later = json.loads(data[cfg["later"]])
        pointer = later.get("prior_review", later.get("prior_report"))
        check_predecessor(pointer, cfg["final"], refs)
        checked_value(pointer.get("unchanged", pointer.get("preserved")), True, "unchanged original")
        scope["later_report"] = refs[cfg["later"]]
        scope["later_scope"] = recorded(later, cfg["later_scope_pointers"])
        for pointer, want in cfg.get("later_claims", {}).items():
            checked_value(core.at_pointer(later, pointer), want, "later " + pointer)
        if "later_terminal_pointer" in cfg:
            checked_value(observed_terminal, "completed", "initial terminal status")
            checked_value(later["thread_id"], session, "later native session")
            checked_value(later["turn_id"], turn, "later native turn")
            observed_terminal = core.at_pointer(later, cfg["later_terminal_pointer"])
    completed = core.at_pointer(end, cfg["completed_pointer"])
    if "startup" in cfg:
        scope["actual_startup_review"] = refs[spec["name"]]
        scope["actual_startup_limits"] = recorded(startup, spec["scope"])
    core.require(datetime.fromisoformat(completed) <= datetime.fromisoformat(observed_terminal),
                 "Saved completion after native terminal")
    scope["assessor_completion_utc"] = completed
    scope["native_task_complete_utc"] = observed_terminal
    if "supplements" in cfg:
        scope["separate_operator_followups"] = cfg["supplements"]
    details["independent_disposition"] = scope
    return digest, axes
