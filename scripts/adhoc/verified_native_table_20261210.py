"""Check private native tables of verified artifacts for the nonblind ledger, December 2026.

Inputs are pre-enrolled immutable case files, an explicit receipt layout and a native
final with an independently observed caller. Output is the case-specific review extent.
"""

import json
import re

import nonblind_six_axis_coverage_20261209 as core
import task19_deposit_assessments_20261210 as prior
from task18_deposit_assessments_20261210 import members


def checked_value(observed, expected, label):
    core.require(type(observed) is type(expected) and observed == expected, f"Different {label}")


def tsv(values):
    return ("\t".join(values) + "\n").encode()


def receipt_rows(outputs, final):
    pattern = r"(?m)^\|[ \t]*([^|\s]+)[ \t]*\|[ \t]*(\d+|retained stream)[ \t]*\|[ \t]*([a-f0-9]{64})[ \t]*\|$"
    rows = [
        (n, count, h)
        for n, count, h in re.findall(pattern, final)
        if n not in ("events.jsonl", "cli.stderr")
    ]
    expected = [(n, str(value["bytes"]), value["sha256"]) for n, value in outputs.items()]
    core.require(sorted(rows) == sorted(expected), "Different independent artifact table")


def verified_categories(readback, axes):
    if isinstance(readback, list):
        expected = {f"axes.{key}.category": value for key, value in axes.items()}
        actual = {item["path"]: item["value"] for item in readback if item["valid"] is True}
        core.require(len(actual) == len(readback) and actual == expected, "Different enum readback")
    else:
        if readback and all(isinstance(v, dict) for v in readback.values()):
            core.require(
                all(v["passed"] is True for v in readback.values()), "Failed authored enum check"
            )
            readback = {k: v["category"] for k, v in readback.items()}
        checked_value(readback, axes, "enum readback")


def verify(authority, data, refs, entry, row, details):
    number, identifier = core.identify(entry)
    profile = authority["receipt_table"]
    docs = {name: json.loads(body) for name, body in data.items() if name.endswith(".json")}

    def value(location):
        filename, pointer = location.split("#", 1)
        return core.at_pointer(docs[filename], pointer)

    version = authority.get("attempt", "01")
    regname, task = f"REGISTRATION-{number}-{version}.json", f"TASK-{number}-{version}.md"
    control_dir = profile.get("control_directory", "control")
    endname = profile.get("completion_file", "COMPLETION.json")
    reg = docs[regname]
    inputs = members(data["INPUTS.sha256"])
    controls = {
        control_dir + "/" + name: refs[name]["sha256"] for name in ("INPUTS.sha256", regname, task)
    }
    original = value(profile["ordered_fields"])
    row_bytes = tsv(original.values())
    row_hash = core.sha(row_bytes)
    zeroes = dict(scientific=0, production=0, calibration=0)
    axes = core.categories(row["axes"])
    expected = {
        "inputs": inputs,
        "control_hashes": controls,
        "input_count": len(inputs),
        "input_and_control_count": len(inputs) + len(controls),
        "manifest_sha": refs["INPUTS.sha256"]["sha256"],
        "row_hash": row_hash,
        "row_bytes": len(row_bytes),
        "fields": 30,
        "empty_fields": list(original.values()).count(""),
        "endpoint_count": 2,
        "axis_count": len(axes),
        "case_count": 1,
        "no_new": 0,
        "control_count": len(controls),
        "physical_line": number + 1,
        "enum_sha": inputs["CATEGORIES-excerpt.txt"],
        "zero_credits": zeroes,
        "assessment_sha": refs["ASSESSMENT.json"]["sha256"],
        "readback_sha": refs["READBACK.json"]["sha256"],
    }
    core.require(
        reg["ordinal"] == number
        and reg["occurrence_id"] == identifier
        and reg["state"] == "prospective_nonblind_assessment"
        and row[profile["mode_field"]]
        == profile.get("mode_value", "prospective_nonblind_assessment")
        and row[profile["mode_field"]]
        in (
            "prospective_nonblind_assessment",
            "single nonblind assessment",
            "nonblind, offline, single September original occurrence",
        )
        and row == docs["ASSESSMENT.json"]
        and reg["original_release_row_sha256"] == inputs[profile["release_member"]] == row_hash
        and core.sha(tsv(original)) == inputs["EDGE-HEADER.tsv"]
        and len(original) == 30
        and reg["manifest_sha256"] == expected["manifest_sha"]
        and reg["task_sha256"] == refs[task]["sha256"]
        and sorted(reg["readable_controls"]) == sorted(controls),
        "Different original, registration, or completed case",
    )
    checked_value(reg["research_files"], len(inputs), "registered research input count")
    checked_value(reg["new_literal_quote_allowance"], 0, "new quotation allowance")
    for name, doc in docs.items():
        if "ordinal" in doc:
            core.require(
                core.identify(doc) == (number, identifier), f"Different identity in {name}"
            )
        else:
            core.require(doc.get("occurrence_id") == identifier, f"Different identity in {name}")
        prior.check_zero(doc, required=name in (regname, "ASSESSMENT.json", endname))
        core.require(doc.get("origin", "M5") == "M5", f"Different origin in {name}")
    for field, locations in profile["bind"].items():
        for location in locations:
            checked_value(value(location), expected[field], location)
    if "row_text" in row.get("release", {}):
        checked_value(row["release"]["row_text"], row_bytes.decode(), "literal released row")
    if "owner_acceptance_utc" in row:
        core.require(
            docs["ACCEPTANCE.json"]["accepted_utc"]
            == row["owner_acceptance_utc"]
            == docs[endname]["owner_accepted_utc"],
            "Different accepted native start",
        )
    for location, required in profile["literal"].items():
        checked_value(value(location), required, location)
    if "input_pin_copy" in profile:
        core.require(
            data[profile["input_pin_copy"]] == data["INPUTS.sha256"],
            "Different native research inventory",
        )
    if "scoped_input_pins" in profile:
        expected_sources = dict(controls)
        expected_sources.update({"reviewer-input/" + name: sha for name, sha in inputs.items()})
        core.require(
            members(data[profile["scoped_input_pins"]]) == expected_sources,
            "Different registered source/control pins",
        )
    verified_categories(value(profile["enum_values"]), axes)
    final_name = authority["independent_final"]
    final = data[final_name].decode()
    caller_name = authority["caller_record"]
    caller = data[caller_name].decode()
    prospective = authority["prospective"]
    approval = final.split("\n\n")[1]
    core.require(
        re.search(r"\bPASS at actual own-case (?:input/)?process\b", approval)
        and "SOURCE-BOUND ARTIFACT" in approval
        and "NATIVE TERMINAL" in approval
        and identifier in final
        and refs[prospective]["sha256"] in final
        and "task_complete" in final
        and authority["completed"] in final
        and "turn.completed" in final,
        "Different independent source and terminal review",
    )
    for tag, category in axes.items():
        core.require(re.search(rf"\b{tag}\s+{category}\b", final), f"Independent {tag} differs")
        item = row["axes"][tag]
        core.require(
            any(item.get(k) for k in ("locators", "evidence_locators", "evidence"))
            and any(item.get(k) for k in ("limits", "uncertainty", "limitations"))
            and any(item.get(k) for k in ("reasoning", "finding", "primary_basis")),
            f"Missing author scope or interpretation of {tag}",
        )
    output_names = set(refs) - {
        regname,
        task,
        "INPUTS.sha256",
        final_name,
        caller_name,
        prospective,
        *authority.get("supplements", []),
    }
    outputs = {
        name: {"bytes": len(data[name]), "sha256": refs[name]["sha256"]} for name in output_names
    }
    receipt_rows(outputs, final)
    for location, omit in profile["saved_tables"].items():
        table = value(location)
        if isinstance(table, list):
            named = {r["path"]: {"bytes": r["bytes"], "sha256": r["sha256"]} for r in table}
            core.require(len(named) == len(table), "Repeated native saved artifact")
            table = named
        core.require(
            set(omit) <= output_names
            and table == {n: v for n, v in outputs.items() if n not in omit},
            f"Different saved output table at {location}",
        )
    if caller_name != final_name:
        core.require(
            final_name in caller and refs[final_name]["sha256"] in caller,
            "Different outer-exit final",
        )
    core.require(
        authority["observed_exit"] in caller
        and str(authority["caller"]) in authority["observed_exit"]
        and authority["exit_tool"] in authority["observed_exit"]
        and re.search(r"\bexit(?:ed)?\s*0\b", authority["observed_exit"], re.I),
        "Missing enrolled outer exit zero",
    )
    for name in authority.get("supplements", []):
        core.require(refs[name]["sha256"] in final, "Unbound supplemental process record")
    details["independent_disposition"] = {
        "independent_final": refs[final_name],
        "prospective_review": refs[prospective],
        "caller_record": refs[caller_name],
        "caller": {
            "id": authority["caller"],
            "exit_code": 0,
            "tool": authority["exit_tool"],
            "task_complete_utc": authority["completed"],
        },
        "verdict": approval,
        "registered_research_inputs": len(inputs),
        "literature": row["axes"]["literature"],
        "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row["axes"]["relation"],
        "source_provenance": refs[profile["provenance_file"]],
        "supplements": [refs[name] for name in authority.get("supplements", [])],
    }
    for name, pointer in profile.get("additional_scope", {}).items():
        details["independent_disposition"][name] = value(pointer)
    return row_hash, axes
