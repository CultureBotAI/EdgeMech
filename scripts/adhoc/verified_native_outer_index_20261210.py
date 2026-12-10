"""Verify native nonblind reviews whose independent outer exit arrived in a separate index.

Inputs are individually enrolled local artifacts. Return the original row digest, six saved
categories and attributed source and caller receipts for the cumulative ledger, 2026-12-10.
"""

import json
import re
from datetime import datetime

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero
from verified_native_continuation_20261210 import check_saved_cli_terminal
from verified_native_issued_reviews_20261210 import check_issuance
from verified_native_table_20261210 import checked_value


def outer_disposition(index, number, finalname, digest):
    (line,) = [s for s in index.splitlines() if s.startswith(f"| {number} |")]
    _, _, native, caller, reference, _ = [s.strip() for s in line.split("|")]
    checked_value(reference, f"{finalname} — {digest}", "independent final in caller index")
    match = re.fullmatch(r"caller(\d+) exit0,\s*([a-f0-9]{6})(?:,|;) (.+)", caller)
    core.require(
        match and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", native),
        "Missing independent caller or native completion",
    )
    return {
        "id": int(match[1]),
        "tool": match[2],
        "exit_code": 0,
        "task_complete_utc": native,
        "outer_observation": match[3],
    }


def direct_outer(final, day):
    ((native_day, native),) = re.findall(
        r"(?:actual |Genuine native )task_complete(?: is )?\s*(?:(\d{4}-\d\d-\d\d)T)?(\d\d:\d\d:\d\d\.\d{3}Z)",
        final,
    )
    core.require(not native_day or native_day == day, "Different native completion date")
    ((caller, tool),) = re.findall(
        r"Root separately report(?:s its sole caller|ed actual outer)(\d+) exit(?:ed)?0 (?:in|tool)([a-f0-9]{6})\b",
        final,
    )
    return {
        "id": int(caller),
        "tool": tool,
        "exit_code": 0,
        "task_complete_utc": day + "T" + native,
        "outer_observation": "No exact observation time supplied",
    }


def check_final(final, outputs, refs, data, axes):
    for name in outputs:
        checked_value(
            re.findall(rf"(?m)^- {re.escape(name)}:?[ \t]*([a-f0-9]{{64}})\b", final),
            [refs[name]["sha256"]],
            "independent " + name,
        )
    (choices,) = re.findall(
        r"(?m)^(?:The (?:six )?saved (?:categories|choices) are:? |Saved choices: )([^.]+)\.", final
    )
    for axis, category in axes.items():
        label = {
            "subject_node": "subject(?:_node)?",
            "object_node": "object(?:_node)?",
            "source_fidelity": "source[ _]fidelity",
        }.get(axis, axis)
        checked_value(
            re.findall(rf"\b{label}\s*([A-Z][A-Z_]+)\b", choices), [category], "independent " + axis
        )
    actor = re.findall(r"\bUUID\s*`?([0-9a-f-]{36})`?(?:, |/)turn\s*`?([0-9a-f-]{36})`?", final)
    core.require(len(actor) == 1, "Missing independent native session and turn")
    check_saved_cli_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], actor[0][0])
    return actor[0]


def check_start_owner(startup, number, session, turn):
    sections = re.split(
        r"(?m)^(\d+:|## [^\n]+|# Independent actual startup and acceptance: Task36 original\d+)$",
        startup,
    )
    headings = {
        f"{number}:",
        f"## {number}",
        f"# Independent actual startup and acceptance: Task36 original{number}",
    }
    matched = [
        body
        for heading, body in zip(sections[1::2], sections[2::2], strict=True)
        if heading in headings
    ]
    core.require(len(matched) == 1, "Missing or duplicate startup section for original")
    uuid = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
    pairs = re.findall(
        rf"(?:Native|Actual)\s*UUID\s*({uuid}), turn\s*({uuid})(?![a-f0-9-])", matched[0]
    )
    checked_value(pairs, [(session, turn)], "original session and turn in its own startup section")


def check_clocks(final, accepted, completed, terminal):
    clock = r"\s*(\d\d:\d\d:\d\d(?:\.\d{3})?)Z?"

    def observed(label):
        (match,) = re.findall(label + clock, final, re.IGNORECASE)
        return accepted.split("T")[0] + "T" + match + "Z"

    checked_value(
        observed(r"(?:acceptance clock|Literal acceptance measured|Measured acceptance)"),
        accepted,
        "independent acceptance",
    )
    checked_value(
        observed(r"(?:Measured completion(?: is)?|Saved completion clock)"),
        completed,
        "independent completion",
    )
    reopened = observed(
        r"(?:successful reopen/hash at|reopened/validated/hashed|reopened/hash|"
        r"Literal acceptance measured[0-9:.]+Z, written[0-9:.]+Z and reopened|parsed/rehashed at)"
    )
    first = observed(
        r"(?:first scientific input reading|first science|precedes science|first scientific input inspection began)"
    )
    times = [datetime.fromisoformat(t) for t in (accepted, reopened, first, completed, terminal)]
    core.require(all(a < b for a, b in zip(times, times[1:])), "Unordered independent event times")
    return reopened, first


def check_prospective_sources(final, cfg, refs):
    for role, prose in (
        ("prep", r"prospective(?: input/caller)?(?: review)?"),
        ("start", r"actual\s*startup(?: review)?"),
    ):
        name = cfg[role]
        # Some independent writers name the full file, others explicitly label its role.
        label = rf"(?:{re.escape(name)}`?\s*\(|{prose}\s*)"
        checked_value(
            re.findall(label + r"([a-f0-9]{64})\b", final, re.I),
            [refs[name]["sha256"]],
            "independently named " + role + " source",
        )


def check_release(row, cfg, data, inputs, reg):
    for name in (
        "EDGE-HEADER.tsv",
        "RELEASE-ROW.tsv",
        "NODE-HEADER.tsv",
        "RELEASE-SUBJECT.tsv",
        "RELEASE-OBJECT.tsv",
    ):
        checked_value(core.sha(data[name]), inputs[name], name)

    def fields(name):
        return data[name].decode().removesuffix("\n").split("\t")

    edge = dict(zip(fields("EDGE-HEADER.tsv"), fields("RELEASE-ROW.tsv"), strict=True))
    digest = inputs["RELEASE-ROW.tsv"]
    core.require(
        len(edge) == 30
        and digest == reg["original_release_row_sha256"] == core.at_pointer(row, cfg["row_digest"]),
        "Different enrolled original release row",
    )
    observed = core.at_pointer(row, cfg["row_fields"])
    nonempty = {k: v for k, v in edge.items() if v}
    if cfg["layout"] == "nonempty":
        checked_value(observed, nonempty, "authored non-empty columns")
    elif cfg["layout"] in ("inline", "positions", "ranges"):
        projected = {k: v for k, v in observed.items() if k in edge}
        if cfg["layout"] == "positions":
            checked_value(
                projected["publications"],
                edge["publications"].split("|"),
                "released publications list",
            )
            projected["publications"] = "|".join(projected["publications"])
        checked_value(projected, nonempty, "authored non-empty columns")
        if cfg["layout"] == "inline":
            checked_value(observed["columns"], len(edge), "complete original header")
        elif cfg["layout"] == "positions":
            checked_value(
                observed["nonempty_edge_columns_one_based"],
                [i for i, v in enumerate(edge.values(), 1) if v],
                "positions",
            )
        else:
            checked_value(observed["field_count"], len(edge), "field count")
            checked_value(observed["bytes"], len(data["RELEASE-ROW.tsv"]), "row bytes")
            cleared = [
                i
                for lo, hi in observed["empty_field_positions_one_based"]
                for i in range(lo, hi + 1)
            ]
            checked_value(
                cleared, [i for i, v in enumerate(edge.values(), 1) if not v], "empty positions"
            )
    else:
        checked_value(observed, edge, "authored full original row")
    for role in ("subject", "object"):
        node = dict(
            zip(fields("NODE-HEADER.tsv"), fields("RELEASE-" + role.upper() + ".tsv"), strict=True)
        )
        core.require(len(node) == 13 and node["id"] == edge[role], "Different released endpoint")
    return digest


def check_artifacts(cfg, data, refs, inputs, controls, accepted, row, rb, end, pins):
    regular = {"ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", pins}
    if cfg.get("final_caller"):
        regular.add("ACCEPTANCE-READBACK.json")
        expected = {k: {"expected_sha256": v, "actual_sha256": v} for k, v in controls.items()}
        checked_value(accepted["controls"], expected, "caller's expected and measured controls")
        ar = json.loads(data["ACCEPTANCE-READBACK.json"])
        checked_value(
            (ar["artifact"], ar["sha256"]),
            ("ACCEPTANCE.json", refs["ACCEPTANCE.json"]["sha256"]),
            "reopened acceptance",
        )
        hashes = {k: refs[k]["sha256"] for k in regular}
        sizes = {k: len(data[k]) for k in regular}
        if pins.endswith(".json"):
            check = json.loads(data[pins])
            checked_value(check["packet_sha256"], inputs, "25 registered input digests")
            checked_value(
                check["input_manifest_sha256"], refs["INPUTS.sha256"]["sha256"], "input manifest"
            )
            checked_value(
                accepted["positive_manifest_member_count"], len(inputs), "accepted input count"
            )
            core.require(
                all(
                    accepted[k] is True
                    for k in (
                        "registration_matched_assignment",
                        "actual_input_names_match_positive_manifest",
                        "all_control_and_input_files_regular_nonsymlinks",
                        "all_member_hashes_verified",
                    )
                )
                and accepted["evidence_opened_for_scientific_inspection"] is False,
                "Incomplete preflight",
            )
            checked_value(rb["artifact_sha256"], hashes, "reopened hashes")
            checked_value(rb["artifact_bytes"], sizes, "reopened bytes")
            core.require(
                end["readback_hashes_and_six_categories_verified"] is True
                and end["readback_sha256"] == refs["READBACK.json"]["sha256"],
                "Incomplete saved review",
            )
        else:
            # Compare the recorded output-relative names as text. Never open these paths.
            pin_lines = [f"{sha}  ../reviewer-input/{name}" for name, sha in inputs.items()]
            checked_value(
                sorted(data[pins].decode().splitlines()),
                sorted(pin_lines),
                "25 registered source paths",
            )
            preflight = accepted["preflight"]
            checked_value(
                preflight["positive_members_registered"], len(inputs), "accepted input count"
            )
            core.require(
                all(
                    preflight[k] is True
                    for k in (
                        "registered_case_verified",
                        "positive_member_names_exact_cmp",
                        "all_25_regular_nonsymlinks",
                        "all_25_member_hashes_verified",
                    )
                )
                and preflight["scientific_evidence_opened"] is False
                and preflight["original_row_expected_sha256"]
                == preflight["original_row_actual_sha256"]
                == inputs["RELEASE-ROW.tsv"],
                "Incomplete preflight",
            )
            checked_value(
                sorted(rb["artifacts"], key=lambda x: x["path"]),
                [{"path": k, "bytes": sizes[k], "sha256": hashes[k]} for k in sorted(regular)],
                "saved five artifacts",
            )
            checked_value(
                end["readback"],
                {
                    "path": "READBACK.json",
                    "bytes": len(data["READBACK.json"]),
                    "sha256": refs["READBACK.json"]["sha256"],
                },
                "completion readback",
            )
            checked_value(end["categories_verified"], 6, "six categories verified")
            checked_value(
                end["status"],
                "Reviewer assessment and artifact verification complete",
                "finished review",
            )
        checked_value(
            rb[cfg["rb_categories"]], core.categories(row["axes"]), "six categories from disk"
        )
    elif pins.endswith(".json"):
        doc = json.loads(data[pins])
        checked_value(doc[cfg["pin_inputs"]], inputs, "author's complete source manifest")
        checked_value(doc[cfg["pin_controls"]], controls, "author's control manifest")
        for key, name in (
            ("task_sha256", cfg["task"]),
            ("registration_sha256", cfg["registration"]),
            ("manifest_sha256", "INPUTS.sha256"),
        ):
            checked_value(accepted[key], refs[name]["sha256"], "accepted " + name)
        core.require(
            accepted["accepted"] is True and end["status"].casefold() == "completed",
            "Unfinished review",
        )
        checked_value(
            doc["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "pin source acceptance"
        )
        checked_value(
            row["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "author's acceptance"
        )
        saved = {name: refs[name]["sha256"] for name in regular}
        checked_value(rb[cfg["readback"]], saved, "all reopened artifacts")
        if "reviewer_artifact_sha256" in end:
            checked_value(
                end["reviewer_artifact_sha256"],
                dict(saved, **{"READBACK.json": refs["READBACK.json"]["sha256"]}),
                "complete final readback",
            )
        else:
            checked_value(
                end["readback_sha256"], refs["READBACK.json"]["sha256"], "completion readback"
            )
        checked_value(end[cfg["n_orig"]], 1, "one completed original")
        checked_value(end[cfg["n_axes"]], 6, "six completed axes")
    else:
        checked_value(members(data[pins]), inputs, "complete native pin file")
        expected = {k: {"expected_sha256": v, "measured_sha256": v} for k, v in controls.items()}
        checked_value(accepted["controls"], expected, "accepted measured and expected controls")
        checked_value(rb["reopened_controls_sha256"], controls, "reopened controls")
        checks = accepted["input_checks"]
        core.require(
            checks["registered"] == checks["listed"] == len(inputs)
            and all(
                checks[k] is True
                for k in (
                    "all_regular_nonsymlink",
                    "complete_directory_matches_positive_member_list",
                    "all_member_sha256_match",
                )
            ),
            "Incomplete accepted input checks",
        )
        regular.add("ACCEPTANCE-READBACK.json")
        checked_value(
            rb["reopened_outputs"],
            {k: {"sha256": refs[k]["sha256"], "bytes": len(data[k])} for k in regular},
            "reopened outputs",
        )
        checked_value(
            end["readback_sha256"], refs["READBACK.json"]["sha256"], "completion readback"
        )
        proof = json.loads(data["ACCEPTANCE-READBACK.json"])
        checked_value(
            (proof["file"], proof["sha256"]),
            ("ACCEPTANCE.json", refs["ACCEPTANCE.json"]["sha256"]),
            "acceptance readback",
        )
        checked_value(
            row["acceptance"]["sha256"], refs["ACCEPTANCE.json"]["sha256"], "authored acceptance"
        )
    return regular | {"READBACK.json", "COMPLETION.json", "events.jsonl", "NATIVE-FINAL.md"}


def verify(cfg, data, refs, entry, row, details):
    n, identifier = core.identify(entry)
    task, registration = f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json"
    cfg = dict(cfg, task=task, registration=registration)
    reg, accept, rb, end = (
        json.loads(data[k])
        for k in (registration, "ACCEPTANCE.json", "READBACK.json", "COMPLETION.json")
    )
    checked_value(row, json.loads(data["ASSESSMENT.json"]), "original assessment")
    for rec in (reg, accept, row, rb, end):
        checked_value(
            (rec.get("ordinal", rec.get("case")), rec["occurrence_id"]),
            (n, identifier),
            "original identity",
        )
        check_zero(rec, required=rec is reg or rec is end)
        for key in ("new_literal_quotations", "new_literal_quotation_count"):
            if key in rec:
                checked_value(rec[key], 0, "new literal quotations")
    controls = {"control/" + k: refs[k]["sha256"] for k in (task, registration, "INPUTS.sha256")}
    inputs = members(data["INPUTS.sha256"])
    core.require(
        reg["dispatch_owner"] == "Root"
        and reg["assessment_targets"] == 1
        and reg["new_literal_quote_allowance"] == 0
        and reg["research_files"] == len(inputs)
        and set(reg["readable_controls"]) == set(controls)
        and reg["task_sha256"] == refs[task]["sha256"]
        and reg["manifest_sha256"] == refs["INPUTS.sha256"]["sha256"],
        "Changed control manifest or scope",
    )
    check_issuance(data[task], data["ISSUANCE.md"], controls)
    digest = check_release(row, cfg, data, inputs, reg)
    axes = core.categories(row["axes"])
    for item in row["axes"].values():
        core.require(
            item["details"]
            and (item.get("evidence") or item.get("evidence_locators"))
            and (item.get("uncertainty") or (item.get("reason") and item.get("limits"))),
            "Missing original evidence or limits",
        )
    outputs = check_artifacts(cfg, data, refs, inputs, controls, accept, row, rb, end, cfg["pins"])
    final_name = cfg["final"]
    final = data[final_name].decode()
    check_prospective_sources(final, cfg, refs)
    if cfg.get("final_caller"):
        caller = direct_outer(final, accept["accepted_at_utc"].split("T")[0])
    else:
        caller = outer_disposition(
            data[cfg["index"]].decode(), n, final_name, refs[final_name]["sha256"]
        )
    session, turn = check_final(final, outputs, refs, data, axes)
    startup = data[cfg["start"]].decode()
    check_start_owner(startup, n, session, turn)
    core.require(
        identifier in final
        and cfg["scope"] in final.split("\n\n")[1]
        and re.search(
            r"(?:native (?:genuine )?|actual )task_complete(?: is )?\s*(?:\d{4}-\d\d-\d\dT)?"
            + re.escape(caller["task_complete_utc"].split("T")[1]),
            final,
            re.I,
        )
        and cfg["access"] in final
        and cfg["qualification"] in final,
        "Different independent scope, runtime, access or limitation",
    )
    reopened, first = check_clocks(
        final, accept["accepted_at_utc"], end["completed_at_utc"], caller["task_complete_utc"]
    )
    details["independent_disposition"] = {
        "independent_final": refs[final_name],
        "original_cli_final": refs["NATIVE-FINAL.md"],
        "prospective_review": refs[cfg["start"]],
        "input_review": refs[cfg["prep"]],
        "delivered_issuance": refs["ISSUANCE.md"],
        **(
            {"outer_observer_report": refs[final_name]}
            if cfg.get("final_caller")
            else {"outer_index": refs[cfg["index"]]}
        ),
        "session": session,
        "turn": turn,
        "caller": caller,
        "registered_research_inputs": len(inputs),
        "measured_acceptance_utc": accept["accepted_at_utc"],
        "measured_completion_utc": end["completed_at_utc"],
        "acceptance_reopened_utc": reopened,
        "first_scientific_access_utc": first,
        "verdict": final.split("\n\n")[1],
        "personally_read_extent": row["axes"]["literature"]["details"]["search_scope"],
        "independent_access": cfg["access"],
        "process_qualification": cfg["qualification"],
        "source_provenance": refs[cfg["pins"]],
        "literature": row["axes"]["literature"],
        "relation_basis": row["axes"]["relation"],
        "source_fidelity": row["axes"]["source_fidelity"],
    }
    return digest, axes
