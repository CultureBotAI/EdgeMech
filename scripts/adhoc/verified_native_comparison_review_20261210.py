"""Read one enrolled native target with a separate, comparison-only signed row (December 10).

Inputs are the private registered outputs, original target/comparator rows and independent
startup/final. Return only the target decision to the existing cumulative append verifier.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from kg_microbe_curation.identity import occurrence_id
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_continuation_20261210 import check_saved_cli_terminal
from verified_native_issued_reviews_20261210 import check_issuance
from verified_native_table_20261210 import checked_value

SAVED = {"ACCEPTANCE.json", "ACCEPTANCE-READBACK.json", "ASSESSMENT.json", "REPORT.md", "SOURCE-PROVENANCE.json"}
RELEASE = {"RELEASE-ROW.tsv", "RELEASE-SUBJECT.tsv", "RELEASE-OBJECT.tsv", "COMPARATOR-ONLY-ROW.tsv",
           "COMPARATOR-ONLY-OBJECT.tsv"}
UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"


def one(pattern, text, label):
    hits = re.findall(pattern, text)
    core.require(len(hits) == 1, "Expected one " + label)
    return hits[0]


def independent_files(final, refs, outputs):
    for name in outputs:
        digest = one(rf"(?m)^- {re.escape(name)}\s*([a-f0-9]{{64}})\b", final, name)
        checked_value(digest, refs[name]["sha256"], "independent output " + name)


def read_fields(data, header, name):
    def split(key):
        return data[key].decode().removesuffix("\n").split("\t")
    return dict(zip(split(header), split(name), strict=True))


def check_pair(data, inputs, src, reg, row, cmp_n):
    for name in RELEASE | {"EDGE-HEADER.tsv", "NODE-HEADER.tsv"}:
        checked_value(core.sha(data[name]), inputs[name], "registered " + name)
    digest = inputs["RELEASE-ROW.tsv"]
    checked_value(reg["original_release_row_sha256"], digest, "registered target row")
    checked_value(row["original_release_row_sha256"], digest, "authored target row")
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    other = read_fields(data, "EDGE-HEADER.tsv", "COMPARATOR-ONLY-ROW.tsv")
    subject = read_fields(data, "NODE-HEADER.tsv", "RELEASE-SUBJECT.tsv")
    target = read_fields(data, "NODE-HEADER.tsv", "RELEASE-OBJECT.tsv")
    cmp_obj = read_fields(data, "NODE-HEADER.tsv", "COMPARATOR-ONLY-OBJECT.tsv")
    core.require(len(edge) == len(other) == 30 and len(subject) == len(target) == len(cmp_obj) == 13
                 and edge["subject"] == other["subject"] == subject["id"]
                 and edge["predicate"] == other["predicate"] == "biolink:has_phenotype"
                 and edge["object"] == target["id"] and other["object"] == cmp_obj["id"]
                 and {target["id"], cmp_obj["id"]} == {"METPO:1000698", "METPO:1000699"},
                 "Different signed target or comparator")
    view = row["release_edge"]
    checked_value({k: v for k, v in view.items() if k in edge}, {k: v for k, v in edge.items() if v},
                  "authored nonempty fields")
    checked_value([i for a, b in view["blank_columns_one_based_inclusive"] for i in range(a, b + 1)],
                  [i for i, v in enumerate(edge.values(), 1) if not v], "authored empty columns")
    release = src["release"]
    checked_value((release["manifest_sha256"], release["edge_member_sha256"]), (core.MANIFEST, core.MEMBER_SHA),
                  "release identity")
    cmp_sha = inputs["COMPARATOR-ONLY-ROW.tsv"]
    cmp_id = occurrence_id(manifest_sha256=core.MANIFEST, member="merged-kg_edges.tsv", member_sha256=core.MEMBER_SHA,
                           row_number=cmp_n, row_sha256=cmp_sha)
    compared = row["comparison_only"]
    checked_value((compared["ordinal"], compared["physical_line"], compared["occurrence_id"], compared["row_sha256"],
                   compared["object"]), (cmp_n, cmp_n + 1, cmp_id, cmp_sha, cmp_obj["id"]), "comparison-only identity")
    selected = release["measured_row_selections"]
    checked_value(sorted((x["file"], x["sha256"]) for x in selected), sorted((k, inputs[k]) for k in RELEASE),
                  "five original source pins")
    lines = {x["file"]: x["line"] for x in selected}
    checked_value(lines, {"RELEASE-ROW.tsv": row["ordinal"] + 1,
                          "RELEASE-SUBJECT.tsv": view["endpoint_physical_lines"]["subject"],
                          "RELEASE-OBJECT.tsv": view["endpoint_physical_lines"]["object"],
                          "COMPARATOR-ONLY-ROW.tsv": cmp_n + 1, "COMPARATOR-ONLY-OBJECT.tsv": compared["object_physical_line"]},
                  "five source physical lines")
    checked_value(view["physical_line"], row["ordinal"] + 1, "authored physical line")
    return digest, compared


def verify(cfg, data, refs, entry, row, details):
    n, identifier = core.identify(entry)
    task, registration = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json"
    reg, accept, ar, rb, end, src = (json.loads(data[k]) for k in (registration, "ACCEPTANCE.json",
        "ACCEPTANCE-READBACK.json", "READBACK.json", "COMPLETION.json", "SOURCE-PROVENANCE.json"))
    checked_value(row, json.loads(data["ASSESSMENT.json"]), "original saved assessment")
    for record in (reg, accept, row, rb, end, src):
        checked_value(core.identify(record), (n, identifier), "original")
        check_zero(record, required=record in (reg, row, end))
        for k in ("new_literal_quote_allowance", "fresh47_words_used"):
            if k in record:
                checked_value(record[k], 0, k)
    controls = {"control/" + k: refs[k]["sha256"] for k in (task, registration, "INPUTS.sha256")}
    inputs = members(data["INPUTS.sha256"])
    cmp_n = cfg["comparison"]
    checked_value((reg["task_sha256"], reg["manifest_sha256"], reg["comparison_only_ordinal"], reg["assessment_targets"],
                   reg["research_files"], reg["dispatch_owner"]),
                  (refs[task]["sha256"], refs["INPUTS.sha256"]["sha256"], cmp_n, 1, len(inputs), "Root"), "controls")
    checked_value(set(reg["readable_controls"]), set(controls), "readable controls")
    checked_value(accept["controls"], {k: {"expected_sha256": v, "measured_sha256": v} for k, v in controls.items()},
                  "accepted control identities")
    checked_value(accept["input_check"], {"expected_members": len(inputs), "distinct_manifest_names": len(inputs),
                  "exact_member_set_including_hidden": True, "regular_nonsymlink_members_only": True,
                  "all_hashes_verified": True}, "input checks")
    checked_value((accept["accepted_assessment_targets"], accept["comparison_only_ordinal"],
                   accept["original_release_row_sha256"]), (1, cmp_n, inputs["RELEASE-ROW.tsv"]), "accepted target")
    checked_value(src["verified_input_manifest"]["sha256"], refs["INPUTS.sha256"]["sha256"], "source inventory")
    checked_value(src["verified_input_manifest"]["members_verified"], len(inputs), "source inventory length")
    check_issuance(data[task], data["ISSUANCE.md"], controls)
    digest, compared = check_pair(data, inputs, src, reg, row, cmp_n)
    axes = core.categories(row["axes"])
    core.require(all(x["details"] and x["source_pointers"] and x["uncertainty"] and x["reasoning"]
                     for x in row["axes"].values()), "Missing per-axis evidence")
    checked_value(rb["verified_categories"], axes, "reopened six categories")
    checked_value(sorted(rb["files"], key=lambda x: x["file"]),
                  [{"file": k, "bytes": len(data[k]), "sha256": refs[k]["sha256"]} for k in sorted(SAVED)],
                  "all reopened outputs")
    check_zero(rb["checks"], required=True)
    checks = rb["checks"]
    for k in ("json_parsed", "report_reopened", "ordinary_regular_files_verified",
              "target_identity_and_row_digest_compared_to_registration",
              "six_reopened_axis_categories_compared_to_decisions_and_issued_enum_excerpt",
              "required_axis_details_pointers_reasoning_and_uncertainty_inspected",
              "all_five_release_row_and_endpoint_pins_rechecked", "five_raw_doi_spellings_compared_to_source"):
        core.require(checks[k] is True, "Failed readback: " + k)
    checked_value((checks["assessment_targets"], checks["comparison_only_ordinal"]), (1, cmp_n), "saved target count")
    checked_value((end["assessment_count"], end["readback_file"], end["readback_sha256"], end["readback_bytes"]),
                  (1, "READBACK.json", refs["READBACK.json"]["sha256"], len(data["READBACK.json"])), "completion")
    checked_value((ar["file"], ar["sha256"], ar["parsed_and_reopened_before_substantive_reading"]),
                  ("ACCEPTANCE.json", refs["ACCEPTANCE.json"]["sha256"], True), "pre-access readback")
    start, final = data[cfg["start"]].decode(), data[cfg["final"]].decode()
    core.require(start.startswith(f"# Actual startup and acceptance · {n}\n")
                 and final.startswith(f"# Independent final readback · {n} / Task38\n") and identifier in final
                 and cfg["scope"] in final.split("\n\n")[1], "Different independent target or disposition")
    for role in ("prep", "start"):
        name = cfg[role]
        core.require(final.count(f"{name} SHA{refs[name]['sha256']}") == 1, "Different independent " + role)
    session, turn = one(rf"Actual native UUID({UUID}), turn({UUID})\.", start, "startup owner")
    checked_value(one(rf"(?m)^UUID({UUID}), turn({UUID})\.", final, "final owner"), (session, turn), "unchanged owner")
    check_saved_cli_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    outputs = SAVED | {"READBACK.json", "COMPLETION.json", "NATIVE-FINAL.md", "events.jsonl", "cli.stderr"}
    independent_files(final, refs, outputs)
    terms = ", ".join(f"{k.replace('_node', '').replace('_', ' ')} {axes[k]}" for k in
                      ("claim", "literature", "relation", "subject_node", "object_node", "source_fidelity"))
    core.require("The saved six-axis values are " + terms + "." in final, "Different independent category vector")
    elapsed = one(r"Measured completion clock(\S+Z) is separate from genuine native task_complete(\S+Z)\.", final,
                  "native completion")
    caller, tool = one(r"Root separately reports actual outer(\d+) exit0 tool([a-f0-9]{6});", final, "caller exit")
    accepted = accept["accepted_utc"]
    day = accepted.split("T")[0] + "T"
    first = one(r"First science commands(\S+Z) read", final, "first evidence access")
    checked_value((rb["acceptance_utc"], rb["pre_evidence_acceptance_readback_utc"]), (accepted, ar["readback_utc"]),
                  "author acceptance clocks")
    core.require("Measured acceptance" + accepted.split("T")[1] + " was written" in final
                 and f"immediately reopened/hashed at{ar['readback_utc'].split('T')[1][:-1]}." in final
                 and f"-{first} first scientific reads:" in start and f"outer{caller};" in start
                 and f"ISSUANCE.md {refs['ISSUANCE.md']['sha256']}" in start, "Different pre-access attribution")
    checked_value(day + elapsed[0], end["completed_utc"], "measured completion clock")
    clocks = [datetime.fromisoformat(t) for t in (accepted, ar["readback_utc"], day + first, rb["readback_utc"],
                                                  end["completed_utc"], elapsed[1])]
    core.require(all(a < b for a, b in zip(clocks, clocks[1:])), "Different clock order")
    core.require(cfg["limits"] in final and cfg["access"] in final, "Different independent evidence scope")
    details["independent_disposition"] = {"independent_final": refs[cfg["final"]], "input_review": refs[cfg["prep"]],
        "prospective_review": refs[cfg["start"]], "original_cli_final": refs["NATIVE-FINAL.md"],
        "source_provenance": refs["SOURCE-PROVENANCE.json"], "delivered_issuance": refs["ISSUANCE.md"],
        "session": session, "turn": turn, "measured_acceptance_utc": accepted, "acceptance_reopened_utc": ar["readback_utc"],
        "first_scientific_access_utc": day + first, "measured_completion_utc": end["completed_utc"],
        "caller": {"id": int(caller), "exit_code": 0, "tool": tool, "task_complete_utc": elapsed[1],
                   "outer_observation": "No precise UTC supplied"}, "comparison_only": compared,
        "registered_research_inputs": len(inputs), "verdict": final.split("\n\n")[1],
        "personally_read_extent": row["axes"]["literature"]["details"]["search_scope"], "independent_access": cfg["access"],
        "process_qualification": cfg["limits"], "literature": row["axes"]["literature"],
        "relation_basis": row["axes"]["relation"], "source_fidelity": row["axes"]["source_fidelity"]}
    return digest, axes
