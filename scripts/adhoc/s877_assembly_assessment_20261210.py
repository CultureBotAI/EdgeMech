"""Read the S-877 native attempt-04 evidence and independent caller index, 2026-12-10.

Inputs are the private 15-file mirror, a manifest entry and its original assessment.
Return the physical row hash and six saved judgments to the nonblind ledger.
"""

import json

import nonblind_six_axis_coverage_20261209 as core
import task19_deposit_assessments_20261210 as prior
from task18_deposit_assessments_20261210 import members

ORDINAL = 8289997
PREVIOUS_MANIFEST = "a6e5b68e82bc005c3a142c6bd5cebf51da2182c454b0bfc2eaed6ecb046afbb1"
FORMAT = "edgemech-native-s877-attempt04/v1"
DIRECTORY = "m5-s877-8289997-ledger-20261210"
BUNDLES = {ORDINAL: "49256fa978f2d93e289e0bdea45690a97e371b09bcbdaa39c0a9581f2be095f1"}
PREFIX = "INDEPENDENT-S877-8289997-"
FINAL = PREFIX + "FINAL-19-04.md"
INDEX = PREFIX + "FINAL-INDEX-19-04.md"
BOUNDARIES = [
    PREFIX + v
    for v in ("INPUT-CALLER-19-03.md", "ATTEMPT04-DELTA-19-01.md", "ACTUAL-START-19-04.md")
]
RESULTS = ("ACCEPTANCE.json", "ASSESSMENT.json", "EVIDENCE-PINS.json", "REPORT.md")


def finalized(results, data, refs):
    """Reopen every output named by this author, including the byte length."""
    return {name: {"sha256": refs[name]["sha256"], "bytes": len(data[name])} for name in results}


def require_predecessor(processed):
    core.require(PREVIOUS_MANIFEST in processed, "S-877 requires the complete #558 predecessor")


def signed_index(final, index, refs):
    outputs = (*RESULTS, "READBACK.json", "completion.json", "NATIVE-FINAL.md")
    for document, filenames in ((final, outputs), (index, [*BOUNDARIES, FINAL])):
        for name in filenames:
            core.require(
                document.splitlines().count(f"| {name} | {refs[name]['sha256']} |") == 1,
                "Independent output or review pin differs",
            )
    core.require(
        "PASS at actual native/task/input-isolation, source-bound artifact and terminal-readback scope."
        in final
        and "Root reported caller47358 actually exited0 in tool1a9c46" in index
        and "Failed attempt03 remains a separate initialization failure" in index
        and refs["completion.json"]["sha256"] in index
        and refs["ASSESSMENT.json"]["sha256"] in index
        and refs["NATIVE-FINAL.md"]["sha256"] in index,
        "Independent verdict, earlier failure or outer caller differs",
    )


def verify(root, entry, row, read, detail):
    ref, refs = prior.bundle(root, ORDINAL, DIRECTORY, BUNDLES)
    core.require(
        entry["native"] == {"format": FORMAT, "bundle": ref}
        and entry["case_pointer"] == ""
        and entry["source"] == refs["ASSESSMENT.json"],
        "Different S-877 native authority",
    )
    data = {name: read(root, value) for name, value in refs.items()}
    regname = "REGISTRATION-8289997-04.json"
    reg, accept, evidence, rb, end = [
        json.loads(data[name])
        for name in (
            regname,
            "ACCEPTANCE.json",
            "EVIDENCE-PINS.json",
            "READBACK.json",
            "completion.json",
        )
    ]
    identity = core.identify(entry)
    inputs = members(data["INPUTS.sha256"])
    row_hash = inputs["SEPTEMBER-ROW.tsv"]
    controls = {
        "control-04/" + name: digest
        for name, digest in (
            (regname, refs[regname]["sha256"]),
            ("INPUTS.sha256", refs["INPUTS.sha256"]["sha256"]),
            ("TASK-8289997-04.md", reg["task_sha256"]),
        )
    }
    core.require(
        identity[0] == ORDINAL
        and all(core.identify(r) == identity for r in (reg, accept, row, evidence, rb, end))
        and json.loads(data["ASSESSMENT.json"]) == row
        and row["exposure"] == rb["exposure"] == end["exposure"] == "nonblind"
        and reg["state"] == accept["state"] == "prospective_nonblind_assessment"
        and accept["accepted"] is True
        and reg["original_release_row_sha256"]
        == accept["original_release_row_sha256"]
        == end["original_release_row_sha256"]
        == row["september"]["row_sha256"]
        == row_hash
        and list(evidence["files"].items()) == list(inputs.items())
        and reg["manifest_sha256"]
        == evidence["positive_manifest_sha256"]
        == end["manifest_sha256"]
        == refs["INPUTS.sha256"]["sha256"]
        and accept["controls_sha256"] == rb["controls_sha256"] == controls
        and type(reg["research_files"]) is int
        and reg["research_files"] == len(inputs) == 26,
        "Different native occurrence, controls or registered inputs",
    )
    for record in (reg, accept["registered_scope"], row, end):
        prior.check_zero(record, required=True)
    for value in (
        reg["new_literal_quote_allowance"],
        row["rights"]["new_literal_quotation"],
        end["new_literal_quotation"],
    ):
        core.require(type(value) is int and value == 0, "Unexpected quotation")
    axes = core.categories(row["axes"])
    core.require(
        end["status"] == "complete"
        and end["readback_passed"] is True
        and rb["passed"] is True
        and rb["reopened_results"] == finalized(RESULTS, data, refs)
        and end["results"] == finalized((*RESULTS, "READBACK.json"), data, refs)
        and rb["category_paths"] == {f"axes.{k}.category": v for k, v in axes.items()}
        and all(
            all(axis.get(k) for k in ("evidence", "reasoning", "uncertainty"))
            for axis in row["axes"].values()
        ),
        "Different terminal, saved results or six judgments",
    )
    final, index = data[FINAL].decode(), data[INDEX].decode()
    signed_index(final, index, refs)
    core.require(
        identity[1] in final
        and row_hash in final
        and all(f"{k} {v}" in final for k, v in axes.items()),
        "Different independently observed axes",
    )
    detail["independent_disposition"] = {
        "independent_final": refs[FINAL],
        "caller_index": refs[INDEX],
        "earlier_input_and_attempt_reviews": [refs[name] for name in BOUNDARIES],
        "prior_preparation_chronology_hold": refs[prior.HOLD],
        "native_attempt": "04",
        "initialization_failure_without_decision": "03",
        "caller": {"id": 47358, "exit_code": 0, "observer": "native Root", "tool": "1a9c46"},
        "verdict": final.split("\n\n")[1],
        "registered_research_inputs": len(inputs),
        "source_access": rb["content_checks"],
        "literature": row["axes"]["literature"],
        "relation_basis": row["relation_basis"],
        "source_fidelity": row["axes"]["source_fidelity"],
    }
    return row_hash, axes
