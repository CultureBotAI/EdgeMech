"""Verify the enrolled Task47 Markdown observer, native outputs and per-case limits (2026-12-10).

Inputs are the existing private file manifest and its authenticated bytes. Return one
original row digest and the author's six categories to the maintained nonblind ledger.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_certificate_20261210 import (
    DETAILS,
    check_controls,
    check_terminal,
    verify_pins,
)
from verified_native_comparison_review_20261210 import UUID, read_fields
from verified_native_table_20261210 import checked_value, verify_authored_axis_evidence
from verified_native_task46_markdown_20261210 import AXES, CLOCK, SHA, check_labeled_hash, one

OUTPUTS = {"ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "EVIDENCE-PINS.sha256"}
FINAL_OUTPUTS = OUTPUTS | {"READBACK.json", "COMPLETION.json", "ISSUANCE.md", "events.jsonl", "cli.stderr", "NATIVE-FINAL.md"}
HOLD = "PASS for own-case source-bound six-axis artifact consistency and actual native completion; HOLD for the separate explicit no-inline-program provenance requirement."
DAY = r"\d{4}-\d\d-\d\d"
STAMP = rf"{DAY}T{CLOCK}"


def singleton(pattern, text, label):
    values = re.findall(pattern, text, re.MULTILINE)
    core.require(len(values) == 1, "Missing or ambiguous " + label)
    return values[0]


def check_source_axes(row, readback):
    axes = core.categories(row["axes"])
    for name, axis in row["axes"].items():
        checked_value(set(axis["details"]), DETAILS[name], "required details for " + name)
        verify_authored_axis_evidence(name, axis, structured=True)
        for detail in axis["details"].values():
            if isinstance(detail, str):
                core.require(detail.strip(), "Empty native detail")
            else:
                verify_authored_axis_evidence(name, detail, structured=True)
    saved = one(readback, "categories_reopened", "categories", "verified_axes")
    if "verified_axes" in readback:
        checked_value({k: v["category"] for k, v in saved.items()}, axes, "reopened categories")
        for k in axes:
            checked_value(sorted(saved[k]["details"]), sorted(DETAILS[k]), "reopened detail names")
    else:
        checked_value(saved, axes, "reopened categories")
    return axes


def check_observed_axes(text, axes):
    values = [axes[key] for key in AXES]
    labeled = [key + " " + value for key, value in zip(AXES, values, strict=True)]
    forms = [", ".join(labeled[:-1]) + " and " + labeled[-1],
             ", ".join(values[:-1]) + " and " + values[-1] + " for claim/literature/relation/subject/object/source_fidelity",
             "/".join(values) + " for claim/literature/relation/subject/object/source_fidelity",
             ", ".join(values) + " in claim/literature/relation/subject/object/source_fidelity order"]
    checked_value(sum(text.count(value + ".") for value in forms), 1, "independently read six categories")


def check_named_hashes(text, refs, names, *, labels_at_line_start=False):
    for name in names:
        pattern = (r"^- (?:control/)?" if labels_at_line_start else r"(?<![-a-zA-Z0-9_.])") + re.escape(name)
        found = re.findall(pattern + rf":? (?:SHA)?({SHA})\b", text, re.MULTILINE)
        checked_value(found, [refs[name]["sha256"]], "independent named hash for " + name)


def validate_startup(observed, ordinal, session, turn, refs):
    if observed.startswith(f"# Task47 {ordinal} actual startup\n"):
        core.require(re.search(r"^Observed .+?\. PASS for actual startup/identity/control issuance and "
                               r"acceptance-before-science only;", observed, re.MULTILINE), "Missing actual startup acceptance")
        checked_value(re.findall(rf"\b(?:[Aa]ctual (?:native )?)?UUID({UUID})(?:, | and )turn({UUID})\b", observed),
                      [(session, turn)], "one startup identity")
        check_named_hashes(observed, refs, {"ISSUANCE.md", "ACCEPTANCE.json"})
        return
    core.require(re.search(r"^Observed [^\n]*?\. PASS for these actual identities, issued controls and "
                           r"acceptance-before-scientific-reading only\.", observed, re.MULTILINE),
                 "Missing scoped startup acceptance")
    line = singleton(rf"^{ordinal}: (.+)$", observed, "startup enrollment")
    checked_value(re.findall(rf"\b(?:fresh )?UUID({UUID}), turn({UUID})\b", line), [(session, turn)], "startup native identity")
    checked_value(len(re.findall(UUID, line)), 2, "unique startup UUID/turn")
    check_named_hashes(line, refs, {"ISSUANCE.md", "ACCEPTANCE.json"})


def validate_hold(n, observed, data, refs):
    name = f"INDEPENDENT-TASK47-{n}-INLINE-VERIFIER-FINDING-01.md"
    held = HOLD in observed
    checked_value(name in data, held, "procedural hold and separate finding")
    if not held:
        return None
    evidence = [name, "call-and-output.raw.jsonl", "executed-source.js"]
    check_named_hashes(observed, refs, evidence)
    finding = data[name].decode()
    core.require("HOLD for the explicit no-inline-program process requirement" in finding, "Missing explicit finding")
    return {key: refs[key] for key in evidence}


def observer_scope(n, final, data, refs, clocks, axes):
    observed = data[final].decode()
    paragraphs = observed.strip().split("\n\n")
    checked_value(paragraphs[0], f"# Independent Task47 {n} actual final readback", "final original")
    match = re.match(rf"Observed ({STAMP})(?: and (?:bounded subsequent verification|subsequent bounded checks))?\. (.+?\.)", paragraphs[1])
    core.require(match, "Missing observed final cutoff")
    decision = match[2]
    permits = {HOLD, "PASS for actual own-case source/input/process and six-axis artifact consistency, within the explicit nonblind limits below.",
               "PASS within actual own-case source/process and six-axis artifact/terminal scope.",
               "PASS for actual own-case source/process, six-axis persisted artifacts and native terminal at this nonblind private scope."}
    core.require(decision in permits, "Missing bounded actual final acceptance")
    held = validate_hold(n, observed, data, refs)
    session, turn = singleton(rf"^(?:Actual(?: native)?|Native) UUID({UUID})(?:, | and )turn({UUID})\b", observed, "final native identity")
    core.require(session != turn, "Session reused as turn")
    time = singleton(rf"^[Nn]ative task_complete(?: is )?((?:{DAY}T)?{CLOCK})\b", observed, "native terminal")
    terminal = time if "T" in time else match[1][:10] + "T" + time
    chronology = [datetime.fromisoformat(v) for v in (*clocks, terminal, match[1])]
    checked_value(chronology, sorted(chronology), "acceptance/readback/completion/native/observer clocks")
    source, = [s for s in paragraphs if s.startswith(("Actual personal source work ", "Actual source depth ", "Actual source access ", "Actual PDF reading "))]
    handle, statement = singleton(r"\bRoot (?:caller|owns outer)(\d+)([^.\n]*\.(?: No outer handle was polled here\.)?)",
                                 observed, "outer caller status")
    core.require("not yet been supplied" in statement or "no actual outer" in statement, "Unqualified pending outer")
    check_observed_axes(observed, axes)
    check_named_hashes(observed, refs, FINAL_OUTPUTS | ({"COMPLETION.sha256"} & data.keys()))
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    limits = [s for s in paragraphs if s.startswith(("Paper PDF", "Abstract "))]
    return {"source_extent": source, "additional_source_limits": limits, "outer_handle": int(handle),
            "outer_status": "pending_at_independent_cutoff", "outer_statement": statement,
            "disposition": decision, "artifact_status": "PASS", "process_status": "HOLD" if held else "PASS",
            "inline_verifier_finding": held}, session, turn, terminal


def verify(cfg, data, refs, entry, row, details):
    n, oid = core.identify(entry)
    task, registration = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json"
    prospective = f"INDEPENDENT-TASK47-{n}-PROSPECTIVE-INPUT-CALLER-01.md"
    final = f"INDEPENDENT-TASK47-{n}-ACTUAL-FINAL-01.md"
    startup, = [key for key in data if key.endswith("ACTUAL-STARTUP-01.md")]
    reg, ac, rb, end = (json.loads(data[key]) for key in (registration, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json"))
    checked_value(row, json.loads(data["ASSESSMENT.json"]), "saved native assessment")
    for doc in (reg, ac, rb, end, row):
        checked_value(core.identify(doc), (n, oid), "registered original")
    for doc in (reg, end, row.get("scope", row.get("boundary", row))):
        check_zero(doc, required=True)
        checked_value(doc["scientific_approval"], False, "zero scientific approval")

    inputs = members(data["INPUTS.sha256"])
    # One author used 'measured' for their freshly calculated digest.
    if "control_pins" in ac:
        pins = ac["control_pins"]
        core.require(all(set(v) == {"expected", "measured"} for v in pins.values()), "Ambiguous control pins")
        accepted = dict(ac, control_pins={k: {"expected": v["expected"], "actual": v["measured"]} for k, v in pins.items()})
    elif "pins" in ac:
        accepted = dict(ac, controls=ac["pins"])
    else:
        accepted = ac
    check_controls(accepted, reg, task, registration, inputs, data, refs)
    verification = ac.get("verification", ac)
    checked_value(one(verification, "verification_outcome", "outcome", "result").lower(), "pass", "acceptance")
    counts = ac.get("positive_inputs", verification)
    checked_value(one(counts, "sha256_matches", "manifest_digest_matches", "positive_sha256_checks_passed", "matching_input_sha256_count"), len(inputs),
                  "number of actual verified inputs")
    checked_value(row["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "author acceptance")
    checked_value(data["EVIDENCE-PINS.sha256"], data["INPUTS.sha256"], "full source manifest")
    for key, ref in refs.items():
        if "/reviewer-input/" in ref["path"]:
            checked_value(ref["sha256"], inputs[key], "enrolled evidence " + key)
    digest = inputs["RELEASE-ROW.tsv"]
    for doc in (reg, row):
        checked_value(doc["original_release_row_sha256"], digest, "original row digest")
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    checked_value(len(edge), 30, "merged edge width")
    core.require(edge["object"] in {"METPO:1000698", "METPO:1000699"}, "Wrong signed Gram endpoint")
    if "target_term" in cfg:
        checked_value(edge["object"], cfg["target_term"], "expected signed endpoint")
    released = one(row, "original", "released_assertion", "original_row")
    for key, value in edge.items():
        if value:
            checked_value(released[key], value, "release field " + key)
    for side in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", f"RELEASE-{side.upper()}.tsv")
        checked_value((len(node), node["id"]), (13, edge[side]), "original endpoint")

    axes = check_source_axes(row, rb)
    check_result = rb.get("verification_outcome", rb.get("status", rb.get("result", rb.get("checks", {}))))
    if isinstance(check_result, dict):
        check_result = check_result["result"]
    checked_value(check_result.lower(), "pass", "reopened result")
    table = one(rb, "verified_regular_files", "observed_files", "measured_files")
    checked_value(verify_pins(table, data, refs, OUTPUTS), OUTPUTS, "readback file pins")
    core.require(one(end, "outcome", "status") in {"COMPLETE", "private_assessment_complete", "case-local assessment and readback complete"},
                 "Incomplete native assessment")
    if "files" in end or "measured_sha256_after_readback" in end:
        checked_value(verify_pins(one(end, "files", "measured_sha256_after_readback"), data, refs, OUTPUTS),
                      OUTPUTS | {"READBACK.json"}, "completion files")
    else:
        for key, name in (("assessment_sha256", "ASSESSMENT.json"), ("readback_sha256", "READBACK.json")):
            checked_value(end[key], refs[name]["sha256"], "completion " + key)
        checked_value(end["readback_bytes"], len(data["READBACK.json"]), "readback size")
        for key, name in (("acceptance_sha256", "ACCEPTANCE.json"), ("report_sha256", "REPORT.md"),
                          ("evidence_pins_sha256", "EVIDENCE-PINS.sha256")):
            if key in end:
                checked_value(end[key], refs[name]["sha256"], "additional named completion pin")

    prep = data[prospective].decode()
    header = re.match(rf"(?:Task47 original{n} prospective input/caller PASS|Prospective input/caller boundary PASS "
                      rf"for Task47 original{n}), observed{STAMP}", prep)
    alternate = re.match(rf"# Independent Task47 {n} prospective input/caller review\n\nObserved {STAMP} "
                         r"and subsequent finite reopen\. PASS at prospective source/input/task/registration/caller scope only\.", prep)
    core.require(header or alternate, "Missing case-specific prospective pass")
    caller = f"INVOKE-ASSESSMENT-{n}-01.sh"
    check_named_hashes(prep, refs, [task, registration, "INPUTS.sha256", caller], labels_at_line_start=True)
    observed = data[final].decode()
    check_labeled_hash(observed, r"ACTUAL-STARTUP-01\.md SHA|Startup (?:receipt)?|Startup", refs[startup]["sha256"], "startup pin")
    check_labeled_hash(observed, r"prospective(?: review)?|source boundary remains SHA", refs[prospective]["sha256"], "prospective pin")
    clocks = [one(doc, *aliases) for doc, aliases in ((ac, ("accepted_at_utc", "actual_utc")),
              (rb, ("readback_at_utc", "actual_utc")), (end, ("completed_at_utc", "actual_utc")))]
    extent, session, turn, terminal = observer_scope(n, final, data, refs, clocks, axes)
    validate_startup(data[startup].decode(), n, session, turn, refs)
    details["independent_disposition"] = {
        "input_review": refs[prospective], "startup_review": refs[startup], "independent_final": refs[final],
        "native_final": refs["NATIVE-FINAL.md"], "assessor_session": session, "assessor_turn": turn,
        "native_task_complete_utc": terminal, "assessor_completion_utc": clocks[-1], "input_count": len(inputs),
        "observer_scope": extent, "assessor_paper_scope": row["paper_inspection"], "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row.get("relation_basis", row["axes"]["relation"])}
    return digest, axes
