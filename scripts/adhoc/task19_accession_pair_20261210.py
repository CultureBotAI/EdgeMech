"""Bind two accepted Task19 deposit assessments and their scoped terminal index.

2026-12-10. Inputs are frozen M5 evidence mirrors and the #545/#554 M1 readbacks.
Write only a public manifest with source digests; the maintained appender writes the private ledger.
"""

import argparse
import json
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
import task19_deposit_assessments_20261210 as prior
from task18_deposit_assessments_20261210 import members

CASES = {
    3401982: "8b8015fd01e0d07aa5227f309c9f44bda1878db671817e3c85c68b51562e2902",
    6594947: "3fb8ba128202d140493d2a81558517ceeeac545b05ad368c8e9c2555ce528c3f",
}
DIR = "m5-task19-additional-deposits-20261210"
FORMAT = "edgemech-task19-native-additional-deposits/v1"
PREVIOUS_MANIFEST = "b98908ca1b25e9347824354358eef55ac6effdc42bd1803cfc94dd1548dc8e2e"
PREVIOUS = "m5-task19-deposit-followons-20261210/append-five-v02.json"
PREVIOUS_SHA = "1230deb81a3d537795270165cfc656520030ac3210fc92872ca57b00fbfa878a"
ROSTER = "authored-source-coverage-20261210/full.json"
ROSTER_SHA = "084d9eb552ad4f882ca082b8b05233571b690ee73cf4b5e4f9afd30c2095e8ce"
INDEX = "INDEPENDENT-DEPOSIT-PAIR-FINAL-INDEX-19-01.md"
START = "INDEPENDENT-DEPOSIT-PAIR-ACTUAL-STARTS-19-01.md"
OUTPUTS = {
    "assessment": "ASSESSMENT.json",
    "acceptance": "ACCEPTANCE.json",
    "report": "REPORT.md",
    "source_pins": "SOURCE-PINS.sha256",
    "output_pins": "OUTPUT-PINS.sha256",
    "readback": "READBACK.json",
}


def bundle(root, n):
    return prior.bundle(root, n, DIR, CASES)


def terminal(n, end, rb, data, refs, axes):
    if n == 3401982:
        for key, name in OUTPUTS.items():
            record = end[key]
            core.require(
                record["file"] == name
                and type(record["bytes"]) is int
                and record["bytes"] == len(data[name])
                and record["sha256"] == refs[name]["sha256"],
                "CECT completion member differs",
            )
        checks = rb["checks"]["category_path_checks"]
        core.require(
            len(checks) == 6
            and all(c["member"] is True for c in checks)
            and {c["path"]: c["value"] for c in checks}
            == {f"axes.{k}.category": v for k, v in axes.items()},
            "CECT category readback differs",
        )
    else:
        core.require(
            end["output_sha256"] == {name: refs[name]["sha256"] for name in OUTPUTS.values()}
            and rb["axes"] == {k: {"category": v} for k, v in axes.items()}
            and rb["status"] == "verified"
            and rb["verification_failures"] == [],
            "LMG completion members or categorical readback differ",
        )


def verify(root, entry, row, read, detail):
    n, oid = core.identify(entry)
    ref, refs = bundle(root, n)
    core.require(
        entry["native"] == {"format": FORMAT, "bundle": ref}
        and entry["case_pointer"] == ""
        and entry["source"] == refs["ASSESSMENT.json"],
        "Different deposit authority",
    )
    data = {k: read(root, v) for k, v in refs.items()}
    regname = f"REGISTRATION-{n}-01.json"
    reg, accept, end, rb = [
        json.loads(data[k])
        for k in (regname, "ACCEPTANCE.json", "completion.json", "READBACK.json")
    ]
    core.require(
        json.loads(data["ASSESSMENT.json"]) == row
        and all(prior.identity(d) == (n, oid) for d in (reg, accept, end, rb, row)),
        "Different native original",
    )
    for doc in (reg, accept, end, row, rb):
        prior.check_zero(doc, required=doc is not rb)
    inputs = members(data["INPUTS.sha256"])
    row_hash = inputs["SEPTEMBER-ROW.tsv"]
    controls = {
        regname: refs[regname]["sha256"],
        "INPUTS.sha256": refs["INPUTS.sha256"]["sha256"],
        f"TASK-{n}-01.md": reg["task_sha256"],
    }
    core.require(
        reg["state"] == "prospective_nonblind_assessment"
        and end["status"] == "complete"
        and reg["original_release_row_sha256"] == row["row_sha256"] == row_hash
        and end.get("row_sha256", end.get("original_release_row_sha256")) == row_hash
        and reg["manifest_sha256"] == controls["INPUTS.sha256"]
        and set(reg["readable_controls"]) == set(controls)
        and len(reg["readable_controls"]) == len(controls)
        and type(reg["research_files"]) is int
        and reg["research_files"] == len(inputs) == 16
        and type(reg["new_literal_quote_allowance"]) is int
        and reg["new_literal_quote_allowance"] == 0,
        "Native registration or original input differs",
    )
    # Each signer used the actual source manifest's own relative-path convention.
    relative = "" if n == 3401982 else "../"
    source_pins = {f"{relative}reviewer-input/{k}": v for k, v in inputs.items()} | {
        f"{relative}control/{k}": v for k, v in controls.items()
    }
    core.require(
        sorted(data["SOURCE-PINS.sha256"].decode().splitlines())
        == sorted(f"{v}  {k}" for k, v in source_pins.items()),
        "Different source/control pins",
    )
    core.require(
        members(data["OUTPUT-PINS.sha256"])
        == {
            k: refs[k]["sha256"]
            for k in ("ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "SOURCE-PINS.sha256")
        },
        "Different native output pins",
    )
    name = ("CECT" if n == 3401982 else "LMG") + str(n)
    fname = "INDEPENDENT-" + name + "-FINAL-19-01.md"
    pname = "INDEPENDENT-" + name + "-INPUT-CALLER-19-01.md"
    final, index = data[fname].decode(), data[INDEX].decode()
    own_index = [line for line in index.splitlines() if line.startswith(f"| {n} |")]
    core.require(
        len(own_index) == 1
        and refs[fname]["sha256"] in own_index[0]
        and "exit 0" in own_index[0]
        and refs["completion.json"]["sha256"] in index
        and "PASS at " in final
        and oid in final
        and row_hash in final
        and refs[pname]["sha256"] in final
        and refs[START]["sha256"] in final
        and "HOLD" in index
        and "HOLD" in final,
        "Missing scoped independent terminal or provenance",
    )
    signed_lines = final.splitlines()
    for file in (*OUTPUTS.values(), "completion.json", "NATIVE-FINAL.md"):
        core.require(
            signed_lines.count(f"| {file} | {refs[file]['sha256']} |") == 1,
            "Independent artifact digest differs",
        )
    axes = core.categories(row["axes"])
    terminal(n, end, rb, data, refs, axes)
    supporting = (
        ("reasoning", "evidence", "limitations")
        if n == 3401982
        else ("reasoning", "sources", "limits")
    )
    for k, v in axes.items():
        core.require(
            f"| axes.{k}.category | {v} |" in final
            and all(row["axes"][k].get(field) for field in supporting),
            "Different signed axis",
        )
    detail["independent_disposition"] = {
        "verdict": final.split("\n\n")[1],
        "independent_final": refs[fname],
        "actual_start": refs[START],
        "input_scope": refs[pname],
        "terminal_index": refs[INDEX],
        "registered_input_count": len(inputs),
        "caller_observation": own_index[0],
        "preparation_chronology_hold": refs[prior.HOLD],
        "unqualified_process_pass": False,
        "in_place_assessment_patch_reported": n == 6594947,
        "qualifications": [
            para
            for para in final.split("\n\n")
            if "HOLD" in para or "additive-only" in para or "not yet supplied" in para
        ],
        "source_access": row["axes"]["literature"],
        "relation": row["axes"]["relation"],
        "source_fidelity": row["axes"]["source_fidelity"],
    }
    return row_hash, axes


def summarize(root, manifests, combined, hashes, added):
    core.require(
        any(ref["sha256"] == PREVIOUS_MANIFEST for ref, _ in manifests),
        "Missing accepted #545 predecessor",
    )
    previous = json.loads(core.pinned(root / PREVIOUS, PREVIOUS_SHA))
    for r in previous["rows"]:
        old = combined.get(r["ordinal"])
        core.require(
            old is not None
            and old["occurrence_id"] == r["occurrence_id"]
            and hashes.get(r["ordinal"]) == r["row_sha256"]
            and old["versions"][: len(r["versions"])] == r["versions"],
            "Different prior sparse decision",
        )
    roster = json.loads(core.pinned(root / ROSTER, ROSTER_SHA))["rows"]
    known = {r["ordinal"]: r["occurrence_id"] for r in roster}
    versioned = {
        r["ordinal"]: r["occurrence_id"] for r in roster if r["tier"].startswith("versioned_")
    }
    current = {n: r["occurrence_id"] for n, r in combined.items()}
    core.require(
        len(known) == len(set(known.values())) == 85
        and len(versioned) == 73
        and versioned.items() <= current.items(),
        "Different 85-authored or 73-versioned predecessor",
    )
    # A previously authored-only original can acquire a versioned decision. A distinct
    # later original expands the authored union. Both must preserve the ID/ordinal pair.
    all_authored = known | current
    core.require(
        all(known[n] == current[n] for n in known.keys() & current.keys())
        and len(set(all_authored.values())) == len(all_authored),
        "Later original conflicts with an authored ordinal or occurrence ID",
    )
    history = core.historical_pairs(root)
    frozen = set(core.pinned(root / core.FROZEN, core.FROZEN_SHA).decode().splitlines())
    ids = {current[n] for n in added}
    core.require(
        not added.intersection(known)
        and not added.intersection(history)
        and not ids.intersection(set(known.values()) | set(history.values()) | frozen),
        "Previously represented follow-on",
    )
    total = set(all_authored.values())
    return {
        "prior_authored_sha256": ROSTER_SHA,
        "prior_distinct_authored": len(known),
        "new_additional_task19_originals": len(added),
        "distinct_current_authored": len(total),
        "current_authored_or_historical": len(total | set(history.values())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "previous", "out"):
        parser.add_argument("--" + k, type=Path, required=True)
    parser.add_argument("--ordinal", type=int, required=True, choices=CASES)
    args = parser.parse_args()
    result = prior.manifest(
        args.root,
        args.previous,
        [args.ordinal],
        resolve=bundle,
        expected=PREVIOUS_MANIFEST,
        native_format=FORMAT,
    )
    with args.out.open("x") as f:
        f.write(json.dumps(result, indent=2) + "\n")
