"""Verify Task 46's private Markdown observer reports, original edge and six saved axes, 2026-12-10.

The parent bundle reader authenticates all input bytes. This reader cross-checks their
internal links and preserves the source and caller limits of each private report.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_certificate_20261210 import DETAILS, check_terminal, verify_pins
from verified_native_comparison_review_20261210 import UUID, read_fields
from verified_native_issued_reviews_20261210 import check_issuance
from verified_native_table_20261210 import checked_value, verify_authored_axis_evidence

SHA = r"[a-f0-9]{64}"
CLOCK = r"\d\d:\d\d:\d\d(?:\.\d+)?Z"
OUTPUT_ROW = re.compile(rf"^- (\S+) (?:/ control/INPUTS\.sha256 |empty/)?({SHA})$", re.MULTILINE)
AXES = ("claim", "literature", "relation", "subject_node", "object_node", "source_fidelity")


def one(mapping, *keys):
    found = [mapping[key] for key in keys if key in mapping]
    core.require(len(found) == 1, "Missing or ambiguous original field: " + ", ".join(keys))
    return found[0]


def check_acceptance(ac, controls, count):
    if "expected_pins_from_caller" in ac:
        checked_value(ac["expected_pins_from_caller"], controls, "issued control set")
        checked_value(ac["measured_sha256"], controls, "measured control set")
    elif "pins" in ac:
        checked_value(ac["pins"], [{"path": path, "expected_sha256": digest, "measured_sha256": digest}
                                   for path, digest in controls.items()], "measured control rows")
    else:
        checked_value(ac["controls"], {path: {"expected": digest, "measured": digest}
                                      for path, digest in controls.items()}, "accepted control hashes")
    if "verification" in ac:
        verification = ac["verification"]
        checked_value(verification["outcome"], "pass", "acceptance outcome")
        checked_value(verification["scientific_inspection_started"], False, "prospective acceptance")
        checked_value(one(verification, "matching_input_sha256", "verified_input_sha256"), count, "verified inputs")
    else:
        core.require(ac["verification_outcome"].startswith("PASS."), "Acceptance did not pass")
        checked_value(ac["positive_inputs"]["sha256_matches"], count, "verified inputs")


def check_md_table(text, expected):
    pairs = OUTPUT_ROW.findall(text)
    checked_value(len(pairs), len(dict(pairs)), "unique source report output rows")
    checked_value(dict(pairs), expected, "exact named report hashes")


def check_labeled_hash(text, label_pattern, wanted, field):
    found = re.findall(rf"(?i)\b(?:{label_pattern})[ ]*({SHA})(?![a-f0-9])", text)
    checked_value(found, [wanted], "observer's " + field)


def check_startup_decision(startup, original):
    header, _, _ = startup.partition("\n\n")
    core.require(header in {f"# Task46 {original} actual startup", f"# Task46 {original} actual startup and acceptance"},
                 "Wrong original in independent startup")
    declarations = re.findall(r"(?m)^Observed \d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC\. ([^\n]+)", startup)
    scope = (r"(?:PASS for the bounded observed startup/acceptance sequence; final scientific/artifact/terminal readback remains pending"
             r"|Bounded startup/acceptance PASS, final result/terminal still pending"
             r"|Bounded startup/acceptance PASS; final result/terminal pending)\.")
    core.require(len(declarations) == 1 and re.match(scope, declarations[0]),
                 "No unique bounded independent startup acceptance")


def check_observed_axes(text, axes):
    """Require the one positively attributed list, preserving the observer's role labels or explicit order."""
    values = [axes[k] for k in AXES]
    brief_names = ("claim", "literature", "relation", "subject", "object", "source_fidelity")
    forms = ("Six saved categories are " + ", ".join(k + v for k, v in zip(brief_names, values, strict=True)),
             "Saved categories, not new independent judgments, are " + "; ".join(
                 k + " " + v for k, v in zip(AXES, values, strict=True)),
             "Saved categories are " + ", ".join(values) + " in claim/literature/relation/subject/object/fidelity order")
    checked_value(sum(text.count(form + ".") for form in forms), 1, "observer's six source categories")


def observer_extent(text, startup):
    paragraphs = text.split("\n\n")
    source = [p for p in paragraphs if p.startswith(("Actual assessor tools reopened ", "Actual PDF-reading qualification:",
                                                     "Actual personal paper reading "))]
    caller = re.findall(r"\bRoot (?:reports )?outer(\d+) ([^.\n]+)\.", text)
    core.require(len(source) == len(caller) == 1, "Expected one source extent and one outer-caller observation")
    handle, statement = caller[0]
    core.require(re.search(rf"\bouter{handle}\b", startup), "Outer handle differs from the actual startup")
    if statement.startswith("was not polled"):
        core.require("later exit observation is separate" in statement, "Unqualified pending caller status")
        status = "pending_at_independent_cutoff"
    else:
        core.require(statement.startswith("exit0 ") and re.search(r"\btool[0-9a-f]{6}\b", statement)
                     and "did not poll" in statement, "Unattributed outer exit")
        status = "coordinator_reported_exit_zero"
    return {"source_extent": source[0], "outer_handle": int(handle), "outer_status": status, "outer_statement": statement}


def verify(cfg, data, refs, entry, row, details):
    n, identifier = core.identify(entry)
    task, registration = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json"
    prefix = f"INDEPENDENT-TASK46-{n}-"
    prep, start, final = (prefix + label + "-01.md" for label in ("INPUT-CALLER-REVIEW", "ACTUAL-STARTUP", "ACTUAL-FINAL"))
    reg, ac, rb, end = (json.loads(data[name]) for name in (registration, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json"))
    checked_value(row, json.loads(data["ASSESSMENT.json"]), "stored assessment")
    for doc in (reg, ac, rb, end, row):
        checked_value(core.identify(doc), (n, identifier), "source occurrence")
    for doc in (reg, end, row.get("scope", row)):
        check_zero(doc, required=True)
        checked_value(doc["scientific_approval"], False, "scientific approval")
    inputs = members(data["INPUTS.sha256"])
    control = {"control/" + name: refs[name]["sha256"] for name in (task, registration, "INPUTS.sha256")}
    checked_value(reg["research_files"], len(inputs), "registered input count")
    checked_value(reg["assessment_targets"], 1, "one target")
    checked_value(reg["readable_controls"], list(control), "control paths")
    checked_value(reg["manifest_sha256"], refs["INPUTS.sha256"]["sha256"], "registered manifest")
    checked_value(reg["task_sha256"], refs[task]["sha256"], "registered task")
    check_issuance(data[task], data["ISSUANCE.md"], control)
    check_acceptance(ac, control, len(inputs))
    checked_value(row["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "authored acceptance")
    evidence = one({key: key for key in data}, "EVIDENCE-PINS.sha256", "EVIDENCE.sha256")
    checked_value(data[evidence], data["INPUTS.sha256"], "all source evidence pins")
    for name, ref in refs.items():
        if "/reviewer-input/" in ref["path"]:
            checked_value(ref["sha256"], inputs[name], "registered source " + name)

    digest = inputs["RELEASE-ROW.tsv"]
    for doc in (reg, row):
        checked_value(doc["original_release_row_sha256"], digest, "released row digest")
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    checked_value(len(edge), 30, "complete original row")
    checked_value(edge["object"], cfg.get("target_term", "METPO:1000699"), "registered target")
    released = one(row, "release_assertion", "row", "original")
    for key, value in edge.items():
        if value:
            checked_value(released[key], value, "original column " + key)
    for side in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", f"RELEASE-{side.upper()}.tsv")
        checked_value((len(node), node["id"]), (13, edge[side]), "source endpoint")

    axes = core.categories(row["axes"])
    for key, axis in row["axes"].items():
        checked_value(set(axis["details"]), DETAILS[key], "required details for " + key)
        for piece in (axis, *axis["details"].values()):
            verify_authored_axis_evidence(key, piece, structured=True)
    checked_value(str(one(rb, "outcome", "result")).lower(), "pass", "source readback result")
    if "axes_read_back" in rb:
        checked_value(rb["axes_read_back"], {k: [v, sorted(DETAILS[k])] for k, v in axes.items()}, "reopened axes/details")
    else:
        checked_value(one(rb, "category_check", "categories_reopened"), axes, "reopened axes")
    required = {"ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", evidence}
    table = one(rb, "regular_files", "measured_files", "measured_output_files")
    if isinstance(table, list):
        table = [dict(r, file=r["path"]) for r in table]
    checked_value(verify_pins(table, data, refs, required), required, "exact readback outputs")
    final_table = one(end, "measured_sha256", "output_sha256", "reopened_output_sha256")
    checked_value(verify_pins(final_table, data, refs, required | {"READBACK.json"}), required | {"READBACK.json"},
                  "exact completion pins")
    core.require(end["status"].lower() in ("complete", "completed"), "Completion did not pass")

    startup, observed = data[start].decode(), data[final].decode()
    check_startup_decision(startup, n)
    first, *rest = observed.split("\n\n")
    issued_pass = (first == f"# Task46 {n} final native/artifact review" and rest
                   and re.match(r"Observed [\d: -]+ UTC\. PASS for ", rest[0]))
    inline_pass = re.match(rf"Independent final readback for Task46 case{n}, observed [\d:T-]+Z\. "
                           r"(?:Disposition: )?PASS (?:at|for) ", first)
    core.require(issued_pass or inline_pass, "Independent acceptance missing for original")
    check_observed_axes(observed, axes)
    expected = required | {"READBACK.json", "COMPLETION.json", "NATIVE-FINAL.md", "events.jsonl", "cli.stderr"}
    check_md_table(observed, {name: refs[name]["sha256"] for name in expected})
    check_labeled_hash(startup, r"prospective(?: review)?", refs[prep]["sha256"], "prospective review")
    check_labeled_hash(startup, r"ISSUANCE\.md SHA", refs["ISSUANCE.md"]["sha256"], "actual issuance")
    check_labeled_hash(startup, r"ACCEPTANCE\.json SHA", refs["ACCEPTANCE.json"]["sha256"], "actual acceptance")
    check_labeled_hash(observed, r"(?:actual-startup review|sealed in startup)", refs[start]["sha256"], "actual startup")
    if inline_pass:
        check_labeled_hash(observed, r"independent prospective review", refs[prep]["sha256"], "final's prospective review")
        check_labeled_hash(observed, r"TASK", refs[task]["sha256"], "final's task")
        check_labeled_hash(observed, r"REGISTRATION", refs[registration]["sha256"], "final's registration")
    session, turn, terminal = observer_terminal(observed, startup, end["completed_at_utc"])
    source_and_caller = observer_extent(observed, startup)
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    details["independent_disposition"] = {"input_review": refs[prep], "startup_review": refs[start],
        "independent_final": refs[final], "native_final": refs["NATIVE-FINAL.md"], "assessor_session": session,
        "assessor_turn": turn, "native_task_complete_utc": terminal, "assessor_completion_utc": end["completed_at_utc"],
        "input_count": len(inputs), "observer_scope": source_and_caller, "assessor_paper_scope": row.get("paper_inspection",
        row["axes"]["literature"]), "source_fidelity": row["axes"]["source_fidelity"], "relation_basis": row["axes"]["relation"]}
    return digest, axes


def observer_terminal(observed, startup, completed):
    identities = re.findall(rf"(?m)^(?:Actual|Native) UUID({UUID})(?:/|, )turn({UUID})\b", observed)
    times = re.findall(rf"(?:completed natively at|[Nn]ative task_complete(?: is )?)({CLOCK})\b", observed)
    core.require(len(identities) == len(times) == 1, "No unique independent native terminal")
    session, turn = identities[0]
    time = times[0]
    startup_ids = re.findall(rf"(?i)\bActual (?:native )?UUID\s*({UUID})(?:/|,\s*)turn\s*({UUID})\b", startup)
    core.require(startup_ids == [(session, turn)] and session != turn, "No unique matching actual startup identity")
    dates = re.findall(r"(?im)\bobserved (\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)(?:Z| UTC)\.", observed)
    core.require(len(dates) == 1 and dates[0][0] == completed[:10], "No matching same-day observer cutoff")
    day, observed_time = dates[0]
    terminal = day + "T" + time
    core.require(datetime.fromisoformat(completed) <= datetime.fromisoformat(terminal)
                 <= datetime.fromisoformat(day + "T" + observed_time + "Z"), "Incorrect saved/native/observer order")
    return session, turn, terminal
