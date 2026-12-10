"""Bind individually reviewed native paper-reading receipts to a single release original (Task 40).

Inputs are the privately enrolled assessment, registered rows, exact CLI terminal and independent
reports. Return the original author's six choices and extent to the frozen-September ledger.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_comparison_review_20261210 import UUID, one, read_fields
from verified_native_continuation_20261210 import check_saved_cli_terminal
from verified_native_issued_reviews_20261210 import check_issuance
from verified_native_table_20261210 import checked_value

CLOCK = r"\d\d:\d\d:\d\d(?:\.\d+)?Z"
NODE_SHA = "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"


def signed_file(final, name, digest):
    checked_value(one(rf"(?m)^- {re.escape(name)} — ([0-9a-f]{{64}})(?=$|[, (])", final, name), digest, name)


def affirmative_pass(scope, expected):
    decisions = [s.strip().rstrip(".") for s in re.split(r"(?<=\.)\s+", scope)
                 if re.search(r"\b(?:PASS|FAIL|FAILED|HOLD|REFUSED|REJECTED)\b", s, re.I)]
    checked_value(decisions, [expected], "one affirmative independent disposition")


def scope_paragraphs(final, prefixes):
    paragraphs = final.split("\n\n")
    selected = []
    for prefix in prefixes:
        matched = [p for p in paragraphs if p.startswith(prefix)]
        core.require(len(matched) == 1 and matched[0] not in selected, "Missing or repeated scope paragraph")
        selected.append(matched[0])
    return selected


def measured_clocks(final, accepted, reopened, completed):
    pair = one(rf"(?i)(?:literal acceptance measured |literal measured acceptance)({CLOCK})(?: and |, )reopened ?({CLOCK})",
               final, "acceptance and reopen clocks")
    checked_value(pair, (accepted.split("T")[1], reopened.split("T")[1]), "labeled pre-access clocks")
    checked_value(one(rf"(?i)(?:the saved completion clock is |actual saved completion clock)({CLOCK})", final,
                      "author completion"), completed.split("T")[1], "saved completion clock")
    terminal = one(rf"(?i)(?:actual native task_complete is |native task_complete)(20\d\d-\d\d-\d\dT{CLOCK})",
                   final, "native completion")
    clocks = [datetime.fromisoformat(v) for v in (accepted, reopened, completed, terminal)]
    core.require(all(a < b for a, b in zip(clocks, clocks[1:])), "Incorrect original clock order")
    return terminal


def outer_observation(cfg, data, refs, n, end_time, final_name, final):
    index_name = cfg.get("index")
    if index_name:
        record = data[index_name].decode()
        checked_value(one(rf"(?m)^- Task40 [^\n]*? original{n} completed natively{re.escape(end_time.split('T')[1])}; "
                          rf"outer(\d+) exit0 ([0-9a-f]{{6}})\. Independent final([0-9a-f]{{64}})\.", record, "later caller"),
                      (str(cfg["caller"]), cfg["tool"], refs[final_name]["sha256"]), "later observed original exit")
        core.require(f"Root outer caller{cfg['caller']} remains a separately owned observation; no outer exit is inferred"
                     in final, "Different original independent caller scope")
        return refs[index_name]
    checked_value(one(r"Root separately reports outer caller(\d+) exit0 in tool ([0-9a-f]{6});", final, "observed caller"),
                  (str(cfg["caller"]), cfg["tool"]), "original independent caller")
    return refs[final_name]


def check_author_rows(data, inputs, row, pins, cfg):
    for name in ("EDGE-HEADER.tsv", "NODE-HEADER.tsv", "RELEASE-ROW.tsv", "RELEASE-SUBJECT.tsv", "RELEASE-OBJECT.tsv"):
        checked_value(core.sha(data[name]), inputs[name], name)
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    core.require(len(edge) == 30, "Incomplete released edge")
    for name in ("subject", "object"):
        endpoint = read_fields(data, "NODE-HEADER.tsv", f"RELEASE-{name.upper()}.tsv")
        core.require(len(endpoint) == 13 and endpoint["id"] == edge[name], "Different endpoint")
    if "edge" in row:
        checked_value(row["edge"], {k: v for k, v in edge.items() if v}, "nonempty signed fields")
        for name, key in (("row", "ROW"), ("subject", "SUBJECT"), ("object", "OBJECT")):
            checked_value(pins["original_tsv_with_line_endings"][name].encode(), data["RELEASE-" + key + ".tsv"], name)
    else:
        for key in ("subject", "predicate", "object", "relation"):
            checked_value(row[key], edge[key], "issued " + key)
    source = pins[cfg["release_provenance"]]
    checked_value(tuple(source[k] for k in cfg["release_keys"]), (core.MANIFEST, core.MEMBER_SHA, NODE_SHA),
                  "release manifest and both member identities")


def verify(cfg, data, refs, entry, row, details):
    n, identifier = core.identify(entry)
    task, register = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json"
    prep, start, finish = (f"INDEPENDENT-{n}-{suffix}.md" for suffix in
                           ("TASK40-INPUT-CALLER-01", "ACTUAL-START-40-02", "FINAL-40-03"))
    reg, ac, before, rb, end, pins = (json.loads(data[k]) for k in
        (register, "ACCEPTANCE.json", "ACCEPTANCE-READBACK.json", "READBACK.json", "COMPLETION.json", cfg["pins"]))
    checked_value(json.loads(data["ASSESSMENT.json"]), row, "saved decisions")
    for doc in (row, reg, ac, rb, end, pins):
        checked_value(core.identify(doc), (n, identifier), "registered original")
        check_zero(doc, required=doc in (row, reg, rb, end))
        for key in ("new_literal_quote_allowance", "fresh47_words_used"):
            if key in doc:
                checked_value(doc[key], 0, key)
    inputs = members(data["INPUTS.sha256"])
    controls = {"control/" + k: refs[k]["sha256"] for k in (task, register, "INPUTS.sha256")}
    check_issuance(data[task], data["ISSUANCE.md"], controls)
    checked_value(ac["controls"], {k: {"expected_sha256": v, "measured_sha256": v} for k, v in controls.items()},
                  "three accepted controls")
    checked_value((reg["assessment_targets"], reg["research_files"], reg["task_sha256"], reg["manifest_sha256"]),
                  (1, len(inputs), refs[task]["sha256"], refs["INPUTS.sha256"]["sha256"]), "frozen registration")
    checked_value(set(reg["readable_controls"]), set(controls), "allowed controls")
    original = inputs["RELEASE-ROW.tsv"]
    for digest in (reg["original_release_row_sha256"], row["original_release_row_sha256"], *(ac[k] for k in cfg["row_sha_keys"])):
        checked_value(digest, original, "original row")
    checked_value(pins[cfg["manifest_sha_key"]], refs["INPUTS.sha256"]["sha256"], "source manifest")
    checked_value(pins[cfg["input_map"]], inputs, "all registered source files")
    check_author_rows(data, inputs, row, pins, cfg)
    final, started = data[finish].decode(), data[start].decode()
    for name in (prep, start):
        core.require(re.search(re.escape(name) + r",? SHA256 " + refs[name]["sha256"] + r"\b", final),
                     "Independent final does not bind " + name)
    core.require(refs[prep]["sha256"] in started and refs["ISSUANCE.md"]["sha256"] in started
                 and re.search(rf"\bowns (?:caller|outer){cfg['caller']}\b", started), "Different original startup")
    actor = one(rf"Actual (?:fresh )?UUID({UUID}), turn({UUID})\.", started, "observed startup identity")
    checked_value(one(rf"(?:Actual native|Native) UUID ({UUID})(?:, | / )turn ?({UUID}):", final,
                      "independent terminal identity"), actor, "actual owner and turn")
    check_saved_cli_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], actor[0])
    scope = final.split("\n\n")[1]
    affirmative_pass(scope, cfg["pass_sentence"])
    core.require(identifier in final and original in final
                 and inputs["PRIMARY.pdf"] in final, "Different independent original or scope")
    reopened = {k: {"bytes": len(data[k]), "sha256": refs[k]["sha256"]} for k in
                ("ACCEPTANCE.json", "ACCEPTANCE-READBACK.json", "ASSESSMENT.json", "REPORT.md", cfg["pins"])}
    actual = rb[cfg["reopened"]]
    if isinstance(actual, list):
        checked_value(sorted(actual, key=lambda x: x["file"]),
                      [dict(file=k, **reopened[k]) for k in sorted(reopened)], "all reopened rows")
    else:
        checked_value(actual, reopened, "all reopened outputs")
    for k in set(reopened) | {"READBACK.json", "COMPLETION.json", "NATIVE-FINAL.md", "events.jsonl", "cli.stderr"}:
        signed_file(final, k, refs[k]["sha256"])
    axes = core.categories(row["axes"])
    checked_value(rb[cfg["categories"]], axes, "six reopened decisions")
    for axis, item in row["axes"].items():
        core.require(item["details"] and item["reasoning"] and item["uncertainty"] and item[cfg["locators"]],
                     "Missing required axis evidence for " + axis)
    vector = ", ".join(k + " " + axes[k] for k in ("claim", "literature", "relation", "subject_node", "object_node",
                                                     "source_fidelity"))
    core.require(vector + "." in final, "Different signed category vector")
    checked_value(end["readback_sha256"], refs["READBACK.json"]["sha256"], "saved completion readback")
    checked_value(end[cfg["status_field"]], cfg["status_value"], "completed nonblind assessment")
    accepted = ac["accepted_at_utc"]
    reopened_at = before[cfg["reopen_clock"]]
    checked_value((rb[cfg["accepted_clock"]], rb[cfg["reopened_clock"]], before["sha256_on_reopen"]),
                  (accepted, reopened_at, refs["ACCEPTANCE.json"]["sha256"]), "measured acceptance before science")
    core.require(before.get("before_scientific_reading") is True or before.get("phase") == "before scientific reading",
                 "Different pre-reading acceptance")
    clock = measured_clocks(final, accepted, reopened_at, end["completed_at_utc"])
    caller_ref = outer_observation(cfg, data, refs, n, clock, finish, final)
    qualified = scope_paragraphs(final, cfg["paragraphs"])
    details["independent_disposition"] = {"independent_final": refs[finish], "prospective_review": refs[start],
        "input_review": refs[prep], "original_cli_final": refs["NATIVE-FINAL.md"], "delivered_issuance": refs["ISSUANCE.md"],
        "source_provenance": refs[cfg["pins"]], "session": actor[0], "turn": actor[1], "registered_research_inputs": len(inputs),
        "measured_acceptance_utc": accepted, "acceptance_reopened_utc": reopened_at, "measured_completion_utc": end["completed_at_utc"],
        "caller": {"id": cfg["caller"], "tool": cfg["tool"], "exit_code": 0, "task_complete_utc": clock,
                   "outer_evidence": caller_ref}, "verdict": scope, "independent_access_and_process": qualified,
        "personally_read_extent": core.at_pointer(row, cfg["extent"]), "relation_basis": row["axes"]["relation"],
        "source_fidelity": row["axes"]["source_fidelity"], "literature": row["axes"]["literature"]}
    return original, axes
