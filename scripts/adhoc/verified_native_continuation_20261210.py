"""Verify a resumed native review separately from the earlier refused CLI, December 10, 2026.

Inputs are frozen case files, the original refusal, recorded caller issuance, scoped startup
and independent continuation final. Output is provenance for one nonblind census entry.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from verified_native_table_20261210 import checked_value, tsv

OUTPUTS = ("ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "READBACK.json", "COMPLETION.json")
PINS = "EVIDENCE-PINS.sha256"


def source_projection(reading, inputs, data, number, comparator):
    """Verify the author's numbered cells against the registered raw TSV bytes."""
    members = {"EDGE-HEADER.tsv", "NODE-HEADER.tsv"}
    rows = {}
    for role, filename in (("target", "released-original.tsv"), ("comparator", f"comparator-only-{comparator}.tsv"),
                           ("subject", "released-subject.tsv"), ("object", "released-object.tsv")):
        members.add(filename)
        header = "EDGE-HEADER.tsv" if role in ("target", "comparator") else "NODE-HEADER.tsv"
        names = data[header].decode().removesuffix("\n").split("\t")
        raw = data[filename]
        cells = raw.decode().removesuffix("\n").split("\t")
        row = dict(zip(names, cells, strict=True))
        checked_value(tsv(row.values()), raw, filename)
        checked_value(reading[role]["file"], filename + ":1", "authored row location")
        checked_value(reading[role]["bytes"], len(raw), "authored bytes")
        checked_value(reading[role]["columns"], len(row), "authored columns")
        if role != "comparator":
            for field, nonempty in (("populated", True), ("blank", False)):
                positions = [i for i, cell in enumerate(cells, 1) if bool(cell) == nonempty]
                checked_value(json.dumps(reading[role][field]), json.dumps(positions), f"{role} {field}")
        rows[role] = row
    for name in members:
        checked_value(core.sha(data[name]), inputs[name], name)
    target, companion = rows["target"], rows["comparator"]
    checked_value(reading["target"]["values_in_populated_order"], [v for v in target.values() if v], "target values")
    checked_value(reading["comparator"]["ordinal"], comparator, "comparison ordinal")
    checked_value(reading["comparator"]["predicate"], companion["predicate"], "comparison predicate")
    checked_value(reading["comparator"]["role"], "context only", "comparison role")
    difference = [i for i, key in enumerate(target, 1) if target[key] != companion[key]]
    core.require(number != comparator and difference == [list(target).index("predicate") + 1]
                 and difference == [reading["comparator"]["only_different_column"]], "Different comparison row")
    for role in ("subject", "object"):
        checked_value(rows[role]["id"], target[role], role)
    checked_value(reading["subject"]["provider"], rows["subject"]["provided_by"], "subject provider")
    checked_value(reading["object"]["providers"], rows["object"]["provided_by"].split("|"), "object providers")
    checked_value(reading["object"]["same_as"], rows["object"]["same_as"], "object identifier")
    return target, members


def check_saved_cli_terminal(events_bytes, saved_final, session):
    events = [json.loads(line) for line in events_bytes.splitlines()]
    messages = [e["item"]["text"] for e in events if e.get("type") == "item.completed"
                and e["item"]["type"] == "agent_message"]
    core.require(events[0] == {"type": "thread.started", "thread_id": session}
                 and events[-1]["type"] == "turn.completed" and messages
                 and saved_final.decode().removesuffix("\n") == messages[-1], "Different saved CLI terminal")


def check_received_controls(start, controls, number):
    for label, key in (("task", f"TASK-{number}-01.md"), ("registration", f"REGISTRATION-{number}-01.json"),
                       ("manifest", "INPUTS.sha256")):
        checked_value(re.findall(rf"(?<![\w-]){label}([0-9a-f]{{64}})\b", start), [controls["control/" + key]],
                      f"received {label} pin")


def check_observed_order(start, final, measured):
    core.require(all(t.startswith(measured[0][:10] + "T") and t.endswith("Z") for t in measured),
                 "Different registered event date")
    clocks = [datetime.fromisoformat(t) for t in measured]
    core.require(all(a < b for a, b in zip(clocks, clocks[1:])), "Different measured event order")
    clock = r"(\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z)"
    expressions = (
        (start, r"received codex_tui\.send_message_to_thread (?:item|record) at" + clock),
        (start, r"(?:measured the actual clock|actual date -u value)" + clock),
        (start, r"(?:matching digest returned at|Paired output[0-9a-f]+ at)" + clock
         + r"(?:\. The saved ACCEPTANCE\.json| returned0 and saved hash)"),
        (start, r"(?:Only afterward, call_[0-9a-f]+ at|The first own-source/rubric read followed at)"
         + clock + r"(?: began scientific reading|, call_)"),
        (final, r"(?:COMPLETION records measured |COMPLETION measured)" + clock),
        (final, r"native task_complete(?: is " + re.escape(measured[0][:10]) + r"T)?" + clock),
    )
    for (document, expression), stamp in zip(expressions, measured, strict=True):
        checked_value(re.findall(expression, document), [stamp.split("T")[1]], "clock attached to registered event")
    confirmations = (
        r"(?:literal acceptance, measured |Literal ACCEPTANCE was measured)" + clock,
        r"(?:written/reopened/hash-read at |written/reopened/hash-verified)" + clock,
        r"(?:First source-content read followed at |before first scientific-source call)" + clock,
    )
    for expression, stamp in zip(confirmations, measured[1:4], strict=True):
        checked_value(re.findall(expression, final), [stamp.split("T")[1]], "independent final chronology")


def read_continuation(authority, data, refs, row, inputs, controls, axes, value, extra_inputs):
    profile = authority["receipt_table"]
    cfg = authority["continuation"]
    number, identifier = core.identify(row)
    names = {k: authority[k] for k in ("prospective", "independent_final")}
    names.update({k: cfg[k] for k in ("refusal", "checkpoint")})
    start, final, refusal, checkpoint = (data[names[k]].decode()
                                         for k in ("prospective", "independent_final", "refusal", "checkpoint"))
    checkpoint = checkpoint.split("## Actual Task33 refusals and ordinary same-thread continuation\n", 1)[1].split("\n## ", 1)[0]
    segment = refusal.split(f"\n## Actual {number}\n", 1)[1].split("\n## ", 1)[0]
    checkpoint_rows = re.findall(rf"(?m)^-{number}: ([^\n]+)$", checkpoint)
    core.require(len(checkpoint_rows) == 1, "Missing or repeated coordinator continuation row")
    checkpoint_row = checkpoint_rows[0]
    session, first, resumed = (cfg[k] for k in ("session", "refused_turn", "resumed_turn"))
    core.require(first != resumed and all(session in s for s in (start, final, segment, checkpoint_row))
                 and first in segment and all(resumed in s for s in (start, final, checkpoint_row)),
                 "Different first or resumed owner")
    refused_hash = refs[names["refusal"]]["sha256"]
    core.require(all(refused_hash in t for t in (checkpoint, start, final))
                 and cfg["refused_terminal"] in checkpoint
                 and "both outer callers ended0" in checkpoint and "before scientific reading" in checkpoint
                 and "three unchanged expected task/registration/manifest hashes" in checkpoint
                 and refs[names["prospective"]]["sha256"] in final,
                 "Different refusal, issuance or prospective review")
    approval = final.split("\n\n")[1]
    core.require(profile["scope_statement"] in approval and cfg["unobserved_outer"] in final and identifier in final
                 and cfg["refused_terminal"] in segment and authority["completed"] in final
                 and f"task_complete{cfg['terminal_separator']}{cfg['terminal_prefix']}{authority['completed']}" in final,
                 "Different original refusal or resumed terminal scope")
    check_received_controls(start, controls, number)
    accept = value("ACCEPTANCE.json#/accepted_at_utc")
    digest = refs["ACCEPTANCE.json"]["sha256"]
    measured = [cfg["issuance_utc"], accept, cfg["acceptance_reopened_utc"], cfg["first_source_utc"],
                value("COMPLETION.json#/completed_at_utc"), cfg["date"] + "T" + authority["completed"]]
    check_observed_order(start, final, measured)
    core.require(digest in start and identifier in start, "Different acceptance or occurrence")

    streams = {"events.jsonl", "NATIVE-FINAL.md"}
    if "BINDING-REFUSAL.json" in data:
        streams.add("BINDING-REFUSAL.json")
        original = json.loads(data["BINDING-REFUSAL.json"])
        core.require(original["accepted"] is False and original["evidence_content_inspected"] is False
                     and original["status"] == "BINDING_REFUSED" and original["observed_sha256"] == controls,
                     "Different first-turn refusal")
    check_saved_cli_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    for name in streams:
        sha = refs[name]["sha256"]
        core.require(f"| {name}, {len(data[name])} bytes | {sha} |" in segment
                     and f"- Original {name} unchanged: {sha}" in final.splitlines(),
                     "Crossed original refusal artifact")
    saved = set(OUTPUTS) | {PINS}
    core.require(set(data) == saved | streams | set(names.values()) | {n.split("/")[-1] for n in controls}
                 | extra_inputs, "Different continuation bundle members")
    for name in OUTPUTS:
        checked_value(re.findall(rf"(?m)^- {re.escape(name)}: ([0-9a-f]{{64}})$", final),
                      [refs[name]["sha256"]], "resumed output " + name)
    core.require(data[PINS] == data["INPUTS.sha256"]
                 and re.findall(r"(?m)^- EVIDENCE-PINS\.sha256 equals (?:control/INPUTS\.sha256|registered manifest): ([0-9a-f]{64})$", final)
                 == [refs[PINS]["sha256"]], "Different independently saved evidence inventory")
    outputs = {k: refs[k]["sha256"] for k in ("ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", PINS)}
    checked_value(value(profile["reopened_authored"]), outputs, "native reopened outputs")
    for tag, category in axes.items():
        core.require(re.findall(rf"\b{tag} ([A-Z][A-Z_]+)\b", final) == [category], "Different independent " + tag)
    return {
        "independent_final": refs[names["independent_final"]], "prospective_review": refs[names["prospective"]],
        "original_refusal": {"index": refs[names["refusal"]], "session": session, "turn": first,
                             "task_complete_utc": cfg["refused_terminal"], "outer_exit_code": 0,
                             "caller_record": refs[names["checkpoint"]], "saved_originals": {n: refs[n] for n in sorted(streams)}},
        "resumed_turn": {"turn": resumed, "issuance_utc": measured[0], "accepted_utc": measured[1],
                         "acceptance_reopened_utc": measured[2], "first_source_utc": measured[3],
                         "completion_readback_utc": measured[4], "native_task_complete_utc": measured[5],
                         "new_outer_exit_code": None, "outer_disposition": cfg["unobserved_outer"]},
        "verdict": approval, "registered_research_inputs": len(inputs),
        "source_provenance": refs[PINS], "literature": row["axes"]["literature"],
        "relation_basis": row["axes"]["relation"], "source_fidelity": row["axes"]["source_fidelity"],
        **{k: value(p) for k, p in profile["additional_scope"].items()},
    }
