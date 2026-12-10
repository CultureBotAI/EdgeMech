"""Verify one Task48 successor enrollment, saved axes and scoped native final (2026-12-10).

The ledger supplies original private manifest bytes. The later root caller index is
checked separately by its owner. Return only the enrolled physical row and six axes.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero, verify_evidence_pins
from verified_native_certificate_20261210 import check_controls, check_terminal, verify_pins
from verified_native_comparison_review_20261210 import UUID, read_fields
from verified_native_table_20261210 import checked_value
from verified_native_task46_markdown_20261210 import AXES, CLOCK, SHA, check_labeled_hash, one
from verified_native_task47_markdown_20261210 import OUTPUTS, check_source_axes, singleton

DELTA = "INDEPENDENT-TASK48-SCAFFOLD-SUCCESSOR-02-DELTA-REVIEW-01.md"
DATE = "2026-12-10T"
# Bind the independent observer's complete, case-specific process paragraph.
# Hashes include the source line ending. The numeric inventory is verified again
# against the enrolled writer's native CLI rather than inferred from the digest.
PROCESS_PARAGRAPHS = {
    3109976: "0095560d6a4b3714933ae1d5f132a1b8e548d04357c198ee7d1ef19d762f9afb",
    3118179: "4e0d101e62e3484d489b0ea0fbf6dca0d0f3d269e575f55812ac906e0d1b3124",
    5986434: "c5911486488ac72a02aaf48cc1548fb9f6d1d5194980c4f859c3ade25b2a8df0",
}


def finite_inventory(n, paragraphs, events):
    summaries = [s for s in paragraphs if s.startswith((
        "Actual completed inventory ", "Completed actual command inventory ",
        "The complete actual event command inventory ",
    ))]
    checked_value(len(summaries), 1, "one independent finite process observation")
    paragraph = summaries[0]
    checked_value(core.sha((paragraph + "\n").encode()), PROCESS_PARAGRAPHS[n], "case-specific finite scope")
    expected_count = int(singleton(r"(\d+) (?:commands|command executions|executions)", paragraph, "observed command count"))
    cases = [json.loads(line) for line in events.splitlines()]
    commands = [event["item"] for event in cases if event["type"] == "item.completed"
                and event["item"]["type"] == "command_execution"]
    checked_value(len(commands), expected_count, "actual completed command count")
    items = {item["id"]: item for item in commands}
    checked_value(len(items), len(commands), "unique completed command identities")
    failures = []
    for item in commands:
        status = item["exit_code"]
        core.require(type(status) is int, "Missing physical command exit")
        checked_value(item["status"], "completed" if status == 0 else "failed", "command completion status")
        if status != 0:
            failures.append({"id": item["id"], "exit_code": status})
    if "One preserved item11 cmp -n EOF failure" in paragraph:
        checked_value(failures, [{"id": "item_11", "exit_code": 1}], "preserved reported command failure")
        core.require("cmp -n " in items["item_11"]["command"] and "cmp: EOF" in items["item_11"]["aggregated_output"]
                     and "head -c " in items["item_14"]["command"] and "| cmp " in items["item_14"]["command"]
                     and list(items).index("item_11") < list(items).index("item_14"), "reported comparison recovery")
    else:
        checked_value(failures, [], "reported zero failed commands")
    if "initial3813-byte count" in paragraph:
        core.require("head -c 3813 " in items["item_13"]["command"] and "| wc -c" in items["item_13"]["command"]
                     and "head -c 3963 " in items["item_19"]["command"] and "| cmp " in items["item_19"]["command"]
                     and list(items).index("item_13") < list(items).index("item_19"), "corrected comparison length")
    return {"process_status": "finite_observed_command_inventory", "process_observation": paragraph,
            "actual_completed_commands": len(commands), "failed_commands": failures}


def observe_enrollment(n, oid, digest, data, refs):
    prep = f"INDEPENDENT-TASK48-{n}-PROSPECTIVE-INPUT-CALLER-01.md"
    text = data[prep].decode()
    checked_value(text.splitlines()[0], f"# Task48 original{n} independent prospective review", "prospective original")
    core.require(re.match(r"Observed [^\n.]+Z\. PASS at (?:exact )?frozen source/input/assignment/static-caller scope only\.",
                          text.split("\n\n")[1]) and oid in text and digest in text, "Missing enrolled source boundary")
    for name in (f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json", "INPUTS.sha256", f"INVOKE-ASSESSMENT-{n}-01.sh"):
        check_labeled_hash(text, re.escape(name) + r"[, ]*(?:SHA(?:256)?|hashes)?", refs[name]["sha256"], name)
    delta = data[DELTA].decode()
    core.require(delta.split("\n\n")[1].startswith("Disposition: PASS at prospective source, control and input-boundary scope "),
                 "Missing performed successor control review")
    hashes = singleton(rf"^\| {n} \| ({SHA}) \| ({SHA}) \| ({SHA}) \|$", delta, "successor control row")
    names = (f"TASK-{n}-02.md", f"REGISTRATION-{n}-02.json", f"INVOKE-ASSESSMENT-{n}-02.sh")
    checked_value(hashes, tuple(refs[k]["sha256"] for k in names), "successor issued inputs")
    return prep


def check_startup(text, n, session, turn, refs):
    sections = text.split("\n\n")
    if sections[0] == f"# Task48 {n} actual successor02 startup":
        core.require(sections[1].startswith("PASS at observed native startup, issuance, control/input verification and saved acceptance-before-evidence scope."),
                     "Single startup scope did not pass")
        block = text
    else:
        core.require(sections[0] == "# Task48 first two actual successor02 startups" and
                     sections[1].startswith("PASS at the observed native startup, issuance, control/input verification and acceptance-before-evidence boundary for"),
                     "Shared startup scope did not pass")
        block = singleton(rf"^##{n}\n([\s\S]*?)(?=^##|\Z)", text, "startup occurrence")
    checked_value(re.findall(rf"Native UUID({UUID})[,;] turn({UUID})", block), [(session, turn)], "one actual startup identity")
    check_labeled_hash(block, r"ISSUANCE\.md SHA256", refs["ISSUANCE.md"]["sha256"], "issued startup")
    check_labeled_hash(block, r"current file agree:|actual output:|current acceptance agrees with actual SHA256",
                       refs["ACCEPTANCE.json"]["sha256"], "saved startup acceptance")


def accepted_sources(n, reg, ac, data, refs, inputs):
    names = (f"TASK-{n}-02.md", f"REGISTRATION-{n}-02.json", "INPUTS.sha256")
    controls = {name: refs[name]["sha256"] for name in names}
    if "expected_sha256" in ac:
        accepted = dict(ac, expected_sha256_from_caller=ac["expected_sha256"])
        checked_value(ac["status"], "accepted", "acceptance decision")
        checked_value(ac["verification"]["scientific_inspection_started"], False, "pre-evidence acceptance")
        count = ac["verification"]["sha256_matches"]
    else:
        pins = one(ac, "pins", "controls")
        checked_value(pins, {"control/" + k: {"expected": v, "measured": v} for k, v in controls.items()}, "actual accepted controls")
        accepted = dict(ac, control_pins={k: {"expected": v["expected"], "actual": v["measured"]} for k, v in pins.items()})
        accepted.pop("controls", None)
        if "verification_outcome" in ac:
            checked_value(ac["verification_outcome"], "Accepted the bound inputs and exclusive output for one independent assessment. Scientific contents unopened at acceptance.", "acceptance decision")
            count = ac["positive_files_sha256_verified"]
        else:
            checked_value((ac["status"], ac["verification"]["outcome"]), ("accepted_for_case_inspection", "pass"), "acceptance decision")
            count = ac["verification"]["positive_sha256_checks_passed"]
    checked_value(count, len(inputs), "number of accepted sources")
    check_controls(accepted, reg, *names[:2], inputs, data, refs)
    pins = data["EVIDENCE-PINS.sha256"]
    if pins != data["INPUTS.sha256"]:
        acceptance_line = (refs["ACCEPTANCE.json"]["sha256"] + "  ACCEPTANCE.json\n").encode()
        if "expected_sha256" in ac:
            checked_value(pins.count(acceptance_line), 1, "one named acceptance source pin")
            pins = pins.replace(acceptance_line, b"")
        verify_evidence_pins(pins, inputs, controls)
    for k, ref in refs.items():
        if "/reviewer-input/" in ref["path"]:
            checked_value(ref["sha256"], inputs[k], "input source " + k)


def reopened(row, rb, data, refs, entry):
    if "categories" in rb:
        axis_projection = {"categories": rb["categories"]}
    elif "axes" in rb:
        axis_projection = {"verified_axes": rb["axes"]}
    else:
        axis_projection = {"categories": rb["verification"]["categories"]}
    # An author used a single literal locator string for each detail. Preserve
    # the source spelling and adapt only the copy supplied to the shared check.
    normalized = {}
    for name, axis in row["axes"].items():
        details = {}
        for key, value in axis["details"].items():
            if isinstance(value, dict) and "locator" in value:
                core.require("locators" not in value and isinstance(value["locator"], str), "Ambiguous detail locator")
                value = dict(value, locators=[value["locator"]])
            details[key] = value
        normalized[name] = dict(axis, details=details)
    axes = check_source_axes(dict(row, axes=normalized), axis_projection)
    core.require(one(rb, "result", "outcome", "status") in {"pass", "verified"}, "Readback did not pass")
    table = one(rb, "measurements", "reopened_artifacts", "measured_artifacts")
    if isinstance(table, list):
        table = [dict(record, file=record["path"]) for record in table]
    checked_value(verify_pins(table, data, refs, OUTPUTS), OUTPUTS, "reopened outputs")
    completion = one({k: k for k in data}, "COMPLETION.json", "COMPLETION.sha256")
    complete_time = None
    if completion.endswith(".json"):
        document = json.loads(data[completion])
        checked_value(core.identify(document), core.identify(entry), "completion identity")
        checked_value(document["status"], "complete", "completion decision")
        check_zero(document, required=True)
        table = document["sha256"]
        complete_time = one(document, "completion_measured_utc", "completion_measurement_utc")
    else:
        table = members(data[completion])
    expected = OUTPUTS | {"READBACK.json"}
    checked_value(verify_pins(table, data, refs, expected), expected, "completed outputs")
    return axes, completion, complete_time


def verify(cfg, data, refs, entry, row, details):
    n, oid = core.identify(entry)
    reg, ac, rb, saved = (json.loads(data[k]) for k in (f"REGISTRATION-{n}-02.json", "ACCEPTANCE.json", "READBACK.json", "ASSESSMENT.json"))
    checked_value(row, saved, "saved assessment")
    inputs = members(data["INPUTS.sha256"])
    digest = inputs["RELEASE-ROW.tsv"]
    for doc in (reg, ac, rb, row):
        checked_value(core.identify(doc), (n, oid), "enrolled original")
        if doc is not rb or "original_release_row_sha256" in doc:
            checked_value(doc["original_release_row_sha256"], digest, "original row digest")
    for doc in (reg, one(row, "scope", "disposition")):
        check_zero(doc, required=True)
        checked_value(doc["scientific_approval"], False, "scientific approval")
    checked_value(row["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "accepted assessment")
    accepted_sources(n, reg, ac, data, refs, inputs)
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    checked_value(len(edge), 30, "edge width")
    checked_value((edge["predicate"], edge["object"], edge["primary_knowledge_source"]),
                  ("biolink:has_phenotype", cfg.get("target_term", "METPO:1000699"), "infores:bacdive"), "target assertion")
    released = one(row, "release_assertion", "release_observation")
    for key, value in edge.items():
        if value:
            checked_value(released[key], value, "original field " + key)
    for side in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", f"RELEASE-{side.upper()}.tsv")
        checked_value((len(node), node["id"]), (13, edge[side]), "original endpoint")
    prep = observe_enrollment(n, oid, digest, data, refs)
    axes, completion, completion_time = reopened(row, rb, data, refs, entry)
    final = f"INDEPENDENT-TASK48-{n}-SUCCESSOR02-FINAL-01.md"
    text = data[final].decode()
    paragraphs = text.strip().split("\n\n")
    checked_value(paragraphs[0], f"# Task48 {n} successor02 final readback", "independent final original")
    decision = paragraphs[1].split(". ")[0] + "."
    core.require(re.fullmatch(r"PASS at actual own-case (?:source|evidence)/artifact consistency and native terminal scope\.", decision),
                 "Missing affirmative own-case final")
    session, turn, time = singleton(rf"^Native UUID({UUID})/turn({UUID}) genuinely (?:task_complete|completed)({CLOCK})", text, "native terminal")
    core.require(session != turn, "Repeated session and turn")
    terminal = DATE + time
    handle = singleton(r"(?:Outer|Root owns outer)(\d+)", paragraphs[1], "root outer handle")
    core.require(re.search(r"not claimed closed here|unclaimed here|no outer closure is claimed here", paragraphs[1]), "Missing pending caller qualification")
    targets = OUTPUTS | {"READBACK.json", completion, "ISSUANCE.md", "events.jsonl", "NATIVE-FINAL.md", "cli.stderr"}
    observed = re.findall(rf"^\| (\S+) \| ({SHA}) \|$", text, re.MULTILINE)
    checked_value(sorted(observed), sorted((k, refs[k]["sha256"]) for k in targets), "independently measured outputs")
    checked_value(singleton(r"^claim [^\n]+\.$", text, "reported categories"),
                  "; ".join(f"{k} {axes[k]}" for k in AXES) + ".", "authored category vector")
    startup, = [k for k in data if k.endswith("ACTUAL-SUCCESSOR02-STARTUP-01.md")]
    check_labeled_hash(text, re.escape(startup) + r" SHA", refs[startup]["sha256"], "actual startup predecessor")
    check_startup(data[startup].decode(), n, session, turn, refs)
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    refusal = f"INDEPENDENT-TASK48-{n}-ACTUAL-STARTUP-REFUSAL-01.md"
    prior_refused = refusal in data
    if prior_refused:
        before = data[refusal].decode()
        checked_value(before.splitlines()[0], f"# Task48 original{n} actual startup and refusal", "prior refusal original")
        core.require(re.search(r"Actual (?:scientific-)?assessment acceptance/result:? HOLD", before), "Missing prior refusal")
        core.require(re.search(r"(?:old01 refusal remains|Old01 native refusal stays)", text), "Missing independent confirmation of refused01")
    else:
        core.require(f"{n} had no attempted01 launch; this02 is its first actual assessment." in text, "Undemonstrated first attempt")
    chronological = [one(ac, "verified_at_utc", "verified_utc", "verification_utc"), one(rb, "verified_utc", "readback_utc", "verified_at_utc")]
    if completion_time is not None:
        chronological.append(completion_time)
    clocks = list(map(datetime.fromisoformat, [*chronological, terminal]))
    checked_value(clocks, sorted(clocks), "acceptance/readback/completion/native chronology")
    extent, = [s for s in paragraphs if s.startswith(("Actual tools inspected ", "Actual commands read full layout ", "These are the assessor's recorded choices. Actual tools "))]
    details["independent_disposition"] = {
        "input_review": refs[prep], "successor_control_review": refs[DELTA], "startup_review": refs[startup],
        "independent_final": refs[final], "native_final": refs["NATIVE-FINAL.md"], "assessor_session": session,
        "assessor_turn": turn, "native_task_complete_utc": terminal, "assessor_completion_utc": completion_time,
        "prior_attempt": "refused_before_scientific_inspection" if prior_refused else "never_launched",
        "prior_refusal": refs.get(refusal), "input_count": len(inputs), "assessor_paper_scope": row["paper_inspection"],
        "source_fidelity": row["axes"]["source_fidelity"], "relation_basis": row["axes"]["relation"],
        "observer_scope": {"artifact_status": "PASS", **finite_inventory(n, paragraphs, data["events.jsonl"]),
                           "disposition": decision,
                           "source_extent": extent, "outer_handle": int(handle), "outer_status": "pending_at_independent_cutoff"}}
    return digest, axes
