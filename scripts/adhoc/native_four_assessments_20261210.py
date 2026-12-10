"""Reconcile four M5 nonblind terminal receipts against the accepted #560 ledger.

Inputs: frozen case manifests, independent finals and the four-caller index.
Output: the author's six categories and attributable source/terminal limits, 2026-12-10.
"""

import json
import re

import nonblind_six_axis_coverage_20261209 as core
import task19_deposit_assessments_20261210 as prior
from task18_deposit_assessments_20261210 import members

DIRECTORY = "m5-native-four-20261210"
FORMAT = "edgemech-native-four-task19/v1"
PREVIOUS = "12587b17b21003c1abbdecb700c87e7e2ad204fd88f041bea2cf993731db7fd6"
BUNDLES = {
    16051213: "133c98807c6f533482c903d6fa72a4236a101c6cbe001a5f7cbd4bb55a825cd6",
    3490500: "617ff68bb2c4f8d8d8f77c6eb71205cae05d0b83029d8b3c2bc643c7efd524e8",
    4842406: "9bbe6a74fbb6db90e5e9bf0d8affd2b6465ef295735fbf0097a7b762fe44e5d8",
    16841188: "1cec2ef92affd072ecda87bba3a12531a4764bf1e31eebe175dae619d7a984b0",
}
FINAL_INDEX = "INDEPENDENT-FOUR-FINAL-INDEX-19-14.md"
INPUT_INDEX = "INDEPENDENT-FOUR-INPUT-CALLER-INDEX-19-14.md"
START = "INDEPENDENT-FOUR-ACTUAL-STARTS-AND-CHILD-SCOPE-19-14.md"
MODE = "prospective_nonblind_assessment"


def native_field(record, *names):
    """Choose the actual field name in one of the four pinned native formats."""
    present = [record[k] for k in names if k in record]
    core.require(len(present) == 1, f"Expected one field from {names}")
    return present[0]


def terminal(final, index, ref, number, identifier, row_hash, axes):
    """Require the individual PASS and this case's own observed caller and exit."""
    expected = rf"^\|{number}\|{re.escape(ref[0])}\|{ref[1]}\|([\d:.]+)\|(\d+)/0 ([0-9a-f]+)\|$"
    matches = re.findall(expected, index, re.M)
    core.require(len(matches) == 1, "No unique independent terminal and caller")
    clock, caller, tool = matches[0]
    approval = final.split("\n\n")[1]
    core.require(
        approval.startswith(("PASS at own-case", "PASS for own-case"))
        and "source-bound artifact/readback/native-terminal scope" in approval
        and identifier in final
        and row_hash in final
        and clock in final
        and f"caller{caller} exit0" in final
        and tool in final
        and all(re.search(rf"\b{axis}{value}\b", final) for axis, value in axes.items()),
        "Independent final differs from original, judgments or caller",
    )
    return approval, {"id": int(caller), "exit_code": 0, "tool": tool, "task_complete_utc": clock}


def authored_pins(evidence):
    records = native_field(evidence, "files", "verified_reviewer_input")
    if isinstance(records, list):
        result = {r["file"]: r["sha256"] for r in records}
        core.require(len(result) == len(records), "Repeated evidence filename")
        return result
    return {k: v["sha256"] if isinstance(v, dict) else v for k, v in records.items()}


def verify_readback(end, rb, axes, reopened, readback_sha):
    checked = native_field(rb, "enum_checks", "checked_categories")
    if isinstance(checked, list):
        core.require(
            len(checked) == len(axes)
            and all(r["passed"] is True for r in checked)
            and {r["path"]: r["value"] for r in checked}
            == {f"axes.{k}.category": v for k, v in axes.items()},
            "Readback category paths differ",
        )
    else:
        core.require(checked == axes, "Readback categories differ")
    closed = reopened | {"READBACK.json": readback_sha}
    if "readback_sha256" in end:
        names = native_field(end, "reviewer_artifacts", "artifacts")
        listed = list(names.values()) if isinstance(names, dict) else names
        core.require(
            len(listed) == len(closed)
            and set(listed) == closed.keys()
            and end["readback_sha256"] == readback_sha,
            "Completion names or readback differ",
        )
    else:
        core.require(
            native_field(end, "artifact_sha256", "artifacts_sha256") == closed,
            "Completion hashes differ",
        )


def verify(root, entry, row, read, details):
    number, identifier = core.identify(entry)
    bundle, refs = prior.bundle(root, number, DIRECTORY, BUNDLES)
    core.require(
        entry["native"] == {"format": FORMAT, "bundle": bundle}
        and entry["case_pointer"] == ""
        and entry["source"] == refs["ASSESSMENT.json"],
        "Wrong native source or case pointer",
    )
    data = {name: read(root, ref) for name, ref in refs.items()}
    regname = f"REGISTRATION-{number}-01.json"
    task = f"TASK-{number}-01.md"
    pinfile = "PINS.json" if number == 3490500 else "EVIDENCE-PINS.json"
    reg, accept, evidence, rb, end = [
        json.loads(data[name])
        for name in (regname, "ACCEPTANCE.json", pinfile, "READBACK.json", "completion.json")
    ]
    inputs = members(data["INPUTS.sha256"])
    row_hash = native_field(inputs, "RELEASE-ROW.tsv", "release-row.tsv")
    rb_id = rb.get("original_identity", rb)
    core.require(
        all(
            core.identify(item) == (number, identifier)
            for item in (reg, accept, row, evidence, rb_id, end)
        )
        and json.loads(data["ASSESSMENT.json"]) == row
        and all(item["original_release_row_sha256"] == row_hash for item in (reg, row, end))
        and native_field(rb_id, "original_release_row_sha256", "row_sha256") == row_hash
        and end["status"] == "complete"
        and reg["state"] == end["mode"] == MODE
        and native_field(accept, "mode", "review_mode")
        == native_field(row, "mode", "review_mode")
        == MODE
        and (
            accept.get("accepted") is True or native_field(accept, "state", "status") == "accepted"
        )
        and reg["manifest_sha256"] == accept["manifest_sha256"] == refs["INPUTS.sha256"]["sha256"]
        and reg["task_sha256"] == accept["task_sha256"] == refs[task]["sha256"]
        and accept["registration_sha256"] == refs[regname]["sha256"]
        and type(reg["research_files"]) is int
        and reg["research_files"] == len(inputs),
        "Native occurrence, controls, mode or registered scope differs",
    )
    for item in (reg, accept, row, end):
        prior.check_zero(item, required=True)
    for v in (reg["new_literal_quote_allowance"], end["new_literal_quotations"]):
        core.require(type(v) is int and v == 0, "Nonzero or untyped quotation")
    controls = {"control/" + n: refs[n]["sha256"] for n in (task, regname, "INPUTS.sha256")}
    measured = native_field(
        rb,
        "input_sha256",
        "verified_input_sha256",
        "source_sha256",
        "evidence_sha256_relative_to_reviewer_input",
    )
    control_read = native_field(
        rb, "control_sha256", "controls_sha256", "control_sha256_relative_to_case"
    )
    reopened = native_field(
        rb,
        "reopened_output_sha256",
        "verified_output_sha256",
        "output_sha256",
        "saved_sha256_relative_to_reviewer_output",
    )
    outputs = {"ACCEPTANCE.json", "ASSESSMENT.json", pinfile, "REPORT.md"}
    if number == 16841188:
        outputs.add("MANIFEST-VERIFICATION.txt")
    core.require(
        authored_pins(evidence) == measured == inputs
        and control_read == controls
        and set(reg["readable_controls"]) == controls.keys()
        and reopened == {k: refs[k]["sha256"] for k in outputs},
        "Research, control or reopened output digest mismatch",
    )
    axes = core.categories(row["axes"])
    verify_readback(end, rb, axes, reopened, refs["READBACK.json"]["sha256"])
    for axis in row["axes"].values():
        core.require(
            axis["reasoning"]
            and native_field(axis, "locators", "source_locators", "evidence_locators")
            and native_field(axis, "limits", "limitations", "uncertainty"),
            "Incomplete axis",
        )
    (finalname,) = (n for n in refs if n.endswith("-FINAL-19-01.md"))
    (prospective,) = (n for n in refs if n.endswith("-INPUT-CALLER-19-01.md"))
    final = data[finalname].decode()
    index = data[FINAL_INDEX].decode()
    prior.signed_outputs(
        final, refs, pinfile, extra=outputs - {pinfile, "ASSESSMENT.json", "REPORT.md"}
    )
    core.require(
        refs[prospective]["sha256"] in final
        and refs[prospective]["sha256"] in data[INPUT_INDEX].decode()
        and refs[START]["sha256"] in index,
        "Missing source or runtime qualification",
    )
    approval, caller = terminal(
        final, index, (finalname, refs[finalname]["sha256"]), number, identifier, row_hash, axes
    )
    details["independent_disposition"] = {
        "independent_final": refs[finalname],
        "caller_index": refs[FINAL_INDEX],
        "native_start_review": refs[START],
        "prospective_review": refs[prospective],
        "registered_research_inputs": len(inputs),
        "caller": caller,
        "verdict": approval,
        "literature": row["axes"]["literature"],
        "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row.get(
            "relation_analysis", row.get("relation_assessment", row["axes"]["relation"])
        ),
    }
    return row_hash, axes
