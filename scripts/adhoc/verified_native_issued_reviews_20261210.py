"""Bind previously issued native nonblind reviews to their original rows and caller receipts.

Private inputs are enrolled Task 34 case bundles. Outputs are the authored categories,
publication-access limits and terminal dispositions for the existing census. 2026-12-10.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
import task19_deposit_assessments_20261210 as prior
from task18_deposit_assessments_20261210 import members
from verified_native_continuation_20261210 import check_saved_cli_terminal
from verified_native_table_20261210 import checked_value, tsv

START = "INDEPENDENT-TASK34-THREE-ACTUAL-STARTS-04.md"
CALLERS = "INDEPENDENT-TASK34-THREE-CALLERS-ISSUANCE-REVIEW-03.md"
PREP = "INDEPENDENT-TASK34-THREE-INPUTS-AND-PREPARATION-FINAL-02.md"
RELEASE_FILES = ("EDGE-HEADER.tsv", "RELEASE-ROW.tsv", "NODE-HEADER.tsv", "RELEASE-SUBJECT.tsv",
                 "RELEASE-OBJECT.tsv", "PRODUCER-HEADER.tsv", "PRODUCER-PROJECTION.tsv")


def verify_release(view, layout, data, inputs):
    for name in RELEASE_FILES:
        checked_value(core.sha(data[name]), inputs[name], name)
    fields = data["EDGE-HEADER.tsv"].decode().removesuffix("\n").split("\t")
    values = data["RELEASE-ROW.tsv"].decode().removesuffix("\n").split("\t")
    original = dict(zip(fields, values, strict=True))
    core.require(len(original) == 30, "Different original edge layout")
    expected = original if layout == "full" else {k: v for k, v in original.items() if v}
    if layout == "named_blanks":
        expected["empty_columns"] = [k for k, v in original.items() if not v]
    checked_value(view, expected, "authored original edge")
    for role in ("subject", "object"):
        node = dict(zip(data["NODE-HEADER.tsv"].decode().removesuffix("\n").split("\t"),
                        data[f"RELEASE-{role.upper()}.tsv"].decode().removesuffix("\n").split("\t"), strict=True))
        core.require(len(node) == 13 and node["id"] == original[role], "Different released endpoint")
    producer = data["PRODUCER-HEADER.tsv"].decode().removesuffix("\n").split("\t")
    core.require(len(set(producer)) == 13 and tsv(original[k] for k in producer) == data["PRODUCER-PROJECTION.tsv"],
                 "Different retained producer projection")


def check_issuance(task, issued, controls):
    prefix = task + b"\nIndependent caller-issued SHA256 bindings for this unchanged case task:\n"
    core.require(issued.startswith(prefix), "Different original task delivered to native reviewer")
    expected = [f"{k} {v}" for k, v in controls.items()] + [
        "Verify these exact expected values before saved acceptance and scientific inspection. "
        "This binding block adds no evidence, rating, quotation allowance or credit."]
    checked_value(issued[len(prefix):].decode().splitlines(), expected, "literal issuance block")


def verify_version(cfg, data, refs, row, final, original_session, original_turn):
    patch_name, finding_name, correction_name = cfg["files"]
    patch = json.loads(data[patch_name])
    finding, correction = data[finding_name].decode(), data[correction_name].decode()
    uuid = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
    turns = re.findall(rf"(?m)^Same native UUID({uuid}); correction turn({uuid}) started", correction)
    core.require(len(turns) == 1 and turns[0][0] == original_session and turns[0][1] != original_turn,
                 "Different correction owner or reused original turn")
    checked_value(core.identify(patch), core.identify(row), "correction occurrence")
    checked_value(patch["original_file"], "ASSESSMENT.json", "corrected member")
    checked_value(patch["original_sha256"], refs["ASSESSMENT.json"]["sha256"], "corrected original")
    checked_value(patch["corrected_utc"], cfg["measured_utc"], "measured correction time")
    paths = [f"/axes/{role}/details/authority_version" for role in ("subject_node", "object_node")]
    checked_value([p["path"] for p in patch["patch"]], paths, "two corrected authority paths")
    for op in patch["patch"]:
        checked_value(set(op), {"op", "path", "value"}, "correction fields")
        core.require(op["op"] == "replace" and op["value"].startswith("September release ")
                     and core.at_pointer(row, op["path"]) == "30 " + op["value"], "Different metadata correction")
    core.require(f"{finding_name}, SHA{refs[finding_name]['sha256']}" in final
                 and f"ASSESSMENT.json, SHA256{refs['ASSESSMENT.json']['sha256']}" in finding
                 and f"original finding{refs[finding_name]['sha256']}" in correction
                 and f"final review{refs[cfg['original_review']]['sha256']}" in correction
                 and f"{patch_name}, SHA256{refs[patch_name]['sha256']}" in correction
                 and f"Native task_complete{cfg['completed']}" in correction
                 and f"measured correction time is{cfg['measured_utc'].split('T')[1]}" in correction
                 and "PASS for the additive correction to the two unsupported day labels" in correction,
                 "Different independent version disposition")
    return {"original_assessment": refs["ASSESSMENT.json"], "finding": refs[finding_name], "patch": refs[patch_name],
            "independent_correction": refs[correction_name], "measured_utc": patch["corrected_utc"],
            "native_task_complete_utc": cfg["completed"], "patch_operations": patch["patch"],
            "scientific_version_increment": 0}


def verify(authority, data, refs, entry, row, details):
    n, identifier = core.identify(entry)
    profile = authority["issued_review"]
    regname, task = f"REGISTRATION-{n}-01.json", f"TASK-{n}-01.md"
    pinname, finalname = profile["pins"], f"INDEPENDENT-{n}-FINAL-34-05.md"
    output_names = {"ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "READBACK.json", "COMPLETION.json",
                    "NATIVE-FINAL.md", "events.jsonl", pinname}
    checked_value(set(data), {regname, task, "INPUTS.sha256", START, CALLERS, PREP, finalname, "ISSUANCE.md",
                              *output_names, *RELEASE_FILES, *profile.get("version_correction", {}).get("files", [])},
                  "enrolled native bundle")
    reg, accept, rb, end = (json.loads(data[x]) for x in (regname, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json"))
    checked_value(row, json.loads(data["ASSESSMENT.json"]), "authored assessment")
    for record in (reg, accept, rb, end, row):
        checked_value(core.identify(record), (n, identifier), "registered native identity")
        prior.check_zero(record, required=record in (reg, row, end))
        for key in ("new_literal_quotes", "new_literal_quotations"):
            if key in record:
                checked_value(record[key], 0, key)
    controls = {f"control/{key}": refs[key]["sha256"] for key in (task, regname, "INPUTS.sha256")}
    inputs = members(data["INPUTS.sha256"])
    checked_value(reg["research_files"], len(inputs), "registered input count")
    core.require(len(inputs) == 23 and reg["dispatch_owner"] == "Root" and reg["assessment_targets"] == 1
                 and reg["new_literal_quote_allowance"] == 0 and sorted(reg["readable_controls"]) == sorted(controls)
                 and reg["task_sha256"] == refs[task]["sha256"] and reg["manifest_sha256"] == refs["INPUTS.sha256"]["sha256"]
                 and accept["accepted"] is True, "Different task, scope or acceptance")
    for name, key in ((task, "task_sha256"), (regname, "registration_sha256"), ("INPUTS.sha256", "manifest_sha256")):
        checked_value(accept[key], refs[name]["sha256"], "accepted " + name)
    check_issuance(data[task], data["ISSUANCE.md"], controls)
    verify_release(row[profile["assertion"]], profile["layout"], data, inputs)
    digest = inputs["RELEASE-ROW.tsv"]
    core.require(digest == reg["original_release_row_sha256"] == row[profile["row_digest"]], "Different original digest")
    pin_text = data[pinname]
    expected_pins = dict(controls, **{f"reviewer-input/{name}": sha for name, sha in inputs.items()})
    if profile["pins_from_output"]:
        # These are literal paths recorded by the native owner. Do not resolve them against the filesystem.
        pin_text = re.sub(rb"(?m)^([0-9a-f]{64}  )\.\./(?=(?:control|reviewer-input)/)", rb"\1", pin_text)
        expected_pins.update({k: refs[k]["sha256"] for k in ("ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md")})
        expected_text = {f"{sha}  " + ("../" if "/" in k else "") + k for k, sha in expected_pins.items()}
        checked_value(set(data[pinname].decode().splitlines()), expected_text, "output-relative native paths")
    checked_value(members(pin_text), expected_pins, "native evidence pins")
    four = {k: refs[k]["sha256"] for k in ("ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", pinname)}
    if "saved_output_sha256" in rb:
        checked_value(rb["saved_output_sha256"], four, "reopened artifacts")
    elif "readback" in rb:
        table = {v["file"]: v for v in rb["readback"]}
        core.require(len(table) == len(rb["readback"]) and set(table) == set(four)
                     and all(x["bytes"] == len(data[k]) and four[k] == x["sha256"] and x["result"] for k, x in table.items()),
                     "Different authored readback rows")
    else:
        for key, name in (("acceptance", "ACCEPTANCE.json"), ("assessment", "ASSESSMENT.json"), ("report", "REPORT.md"),
                          ("pins", pinname)):
            checked_value(rb[key + "_sha256"], four[name], "reopened " + name)
    for key, name in (("assessment_sha256", "ASSESSMENT.json"), ("acceptance_sha256", "ACCEPTANCE.json"),
                      ("readback_sha256", "READBACK.json"), ("report_sha256", "REPORT.md"), ("pins_sha256", pinname)):
        for record in (rb, end):
            if key in record:
                checked_value(record[key], refs[name]["sha256"], name)
    core.require(end["readback_sha256"] == refs["READBACK.json"]["sha256"] and end.get("completed", True) is True
                 and end.get("status", "COMPLETED") == "COMPLETED"
                 and ("completed" in end or "status" in end), "Failed native completion")
    axes = core.categories(row["axes"])
    for item in row["axes"].values():
        core.require(item.get("details") and item.get("uncertainty")
                     and any(item.get(k) for k in ("evidence", "locators", "justification")), "Missing authored evidence")
    start_doc, final = data[START].decode(), data[finalname].decode()
    section = start_doc.split(f"\n## {n}\n", 1)[1].split("\n## ", 1)[0]
    core.require(f"frozen input review{refs[PREP]['sha256']}" in start_doc and f"static caller review{refs[CALLERS]['sha256']}" in start_doc
                 and all(re.search(rf"\b{label}{refs[doc]['sha256'][:8]}\b", final, re.I)
                         for doc, label in ((START, "actual-start"), (CALLERS, "caller"), (PREP, "frozen input")))
                 and identifier in section and identifier in final and f"ISSUANCE SHA{refs['ISSUANCE.md']['sha256']}" in section
                 and f"ACCEPTANCE SHA{refs['ACCEPTANCE.json']['sha256']}" in section,
                 "Different independent issuance/acceptance binding")
    triples = " | ".join(controls.values())
    core.require(f"| {n} | {triples} |" in data[CALLERS].decode(), "Different caller-issued controls")
    actor = re.search(r"Actual UUID([0-9a-f-]{36}); turn([0-9a-f-]{36})\.", section)
    core.require(actor is not None and all(k in final for k in actor.groups()), "Different independent native turn")
    check_saved_cli_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], actor.group(1))
    clock = r"(\d\d:\d\d:\d\d(?:\.\d{3})?Z)"
    accepted = accept[profile["accepted_clock"]]
    completed = end[profile["complete_clock"]]
    for record in (rb, end):
        if profile["accepted_clock"] in record:
            checked_value(record[profile["accepted_clock"]], accepted, "native acceptance clock")
    checked_value(re.findall(r"(?:measured clock|[Mm]easured acceptance clock)" + clock, section),
                  [accepted.split("T")[1]], "measured before access")
    reopened = re.findall(r"reopen/hash(?: check)?" + clock, section)
    first_source = re.findall(r"First scientific(?: content|-source) call" + clock, section)
    checked_value(len(reopened), 1, "single acceptance readback")
    checked_value(len(first_source), 1, "single first content read")
    native = re.findall(r"(?i)native task_complete" + clock, final)
    checked_value(native, [profile["native_terminal"]], "independent native completion")
    checked_value(re.findall(r"COMPLETION measured" + clock, final), [completed.split("T")[1]], "authored completion clock")
    whole_date = accepted.split("T")[0] + "T"
    times = [datetime.fromisoformat(x) for x in (accepted, whole_date + reopened[0], whole_date + first_source[0],
                                                  completed, whole_date + native[0])]
    core.require(all(a < b for a, b in zip(times, times[1:])), "Different real clock order")
    if "elapsed_seconds" in end:
        checked_value(end["elapsed_seconds"], int((times[3] - times[0]).total_seconds()), "elapsed seconds")
    caller = re.findall(r"Root (?:separately observed|independently observed|independently reports original) "
                        r"outer(\d+) exit0 in([0-9a-f]{6})\b", final)
    checked_value(caller, [(str(profile["caller"]), profile["tool"])], "independent outer exit")
    core.require(f"Root owns outer{profile['caller']}," in section and "CLI turn.completed" in final
                 and profile["scope"] in final.split("\n\n")[1] and inputs["PRIMARY.pdf"] in final,
                 "Different runtime, source or final scope")
    for k in output_names:
        checked_value(re.findall(rf"(?m)^- {re.escape(k)}[ \t]*([0-9a-f]{{64}})$", final),
                      [refs[k]["sha256"]], "independent " + k)
    if profile["category_layout"] == "ordered":
        vector = " / ".join(axes[k] for k in ("claim", "literature", "relation", "subject_node", "object_node", "source_fidelity"))
        core.require(f"The six saved enums are {vector} for claim/literature/relation/subject/object/source_fidelity." in final,
                     "Different six ordered judgments")
    else:
        for k, v in axes.items():
            checked_value(re.findall(rf"\b{k} ([A-Z][A-Z_]+)\b", final), [v], "independent " + k)
    details["independent_disposition"] = {
        "independent_final": refs[finalname], "original_cli_final": refs["NATIVE-FINAL.md"], "input_review": refs[PREP],
        "prospective_review": refs[START], "caller_issuance_review": refs[CALLERS], "delivered_issuance": refs["ISSUANCE.md"],
        "registered_research_inputs": len(inputs), "session": actor.group(1), "turn": actor.group(2),
        "caller": {"id": profile["caller"], "exit_code": 0, "tool": profile["tool"], "task_complete_utc": native[0]},
        "measured_acceptance_utc": accepted, "measured_completion_utc": completed, "first_source_clock": first_source[0],
        "verdict": final.split("\n\n")[1], "personally_read_extent": core.at_pointer(row, profile["paper_extent"]),
        "literature": row["axes"]["literature"], "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row["axes"]["relation"], "source_provenance": refs[pinname],
    }
    if "version_correction" in profile:
        details["independent_disposition"]["metadata_addendum"] = verify_version(
            profile["version_correction"], data, refs, row, final, actor.group(1), actor.group(2))
    return digest, axes
