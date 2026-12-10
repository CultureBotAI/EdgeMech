"""Read the original signed Task19 deposit decisions for the private nonblind ledger, 2026-12-10.

Inputs are private native files and independent reports. The public manifest contains
only identifiers, relative evidence paths and hashes. Archived decisions stay intact.
"""

import argparse
import json
import re
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from wave_nonblind_decisions_20261209 import check_credit

FORMAT = "edgemech-task19-native-deposit/v1"
DIRECTORY = "m5-task19-deposit-followons-20261210"
PREVIOUS = "m5-task18-deposit-followons-20261210/append-full-01.json"
PREVIOUS_SHA = "3c89ceb2326e7d47a9a2e7f53cd62b4e479d80d010ecdb54d8ded55055573218"
PREVIOUS_MANIFEST = "22ebd98b8e3c924d60ce09c917fe00cb25b9322121912f4330d5af03d8b17d3f"
BUNDLES = {
    6611523: "6c2e6e2c58b955da2c13eb676f717fce5bf19d9e7d5f911a7fee539188fa530e",
    4381752: "4656e229951d631815a6863da92ca4e6ee0d7d9b72c3144ba77a1ed36abd540b",
    5826716: "de15e4e9b6dd428fb5c826cc023c55eb21cdd125eb0c8520f11dc514f1c35bf5",
    5991605: "e9837c81ee40a9d4b163d64e221539ba843515f5962d1e3176bbecc52ee6fd3b",
    6746419: "af20ffb22cf9689637498b3b088310235a26f8e4817099b288a992fe31146962",
}
HOLD = "INDEPENDENT-TASK19-INLINE-PRODUCER-FINDING-01.md"


def identity(doc):
    values = [doc[k] for k in ("ordinal", "original_row_number", "row_number") if k in doc]
    core.require(
        values and all(type(v) is int and v == values[0] for v in values),
        "Missing or conflicting original row",
    )
    return core.identify({"ordinal": values[0], "occurrence_id": doc["occurrence_id"]})


def bundle(root, number, directory=DIRECTORY, bundles=BUNDLES):
    ref = {"path": f"{directory}/{number}.sha256", "sha256": bundles[number]}
    paths = members(core.pinned(root / ref["path"], ref["sha256"]))
    named = {
        Path(path).name: {"path": f"{directory}/{path}", "sha256": sha}
        for path, sha in paths.items()
    }
    core.require(len(named) == len(paths), "Repeated artifact basename")
    return ref, named


def signed_outputs(final, named, pins_name, extra=()):
    filenames = [
        "ASSESSMENT.json",
        "completion.json",
        "REPORT.md",
        "READBACK.json",
        "NATIVE-FINAL.md",
        pins_name,
        *extra,
    ]
    for name in filenames:
        digests = re.findall(rf"^\|\s*{re.escape(name)}\s*\|\s*([a-f0-9]{{64}})\s*\|$", final, re.M)
        core.require(digests == [named[name]["sha256"]], f"Independent digest differs for {name}")


def check_completion(doc, named, pins_name):
    expected = {
        "assessment": "ASSESSMENT.json",
        "report": "REPORT.md",
        "readback": "READBACK.json",
        "owner_acceptance": "OWNER-ACCEPTANCE.md",
        "evidence_pins": pins_name,
    }
    for label, name in expected.items():
        if "files" in doc:
            filename, digest = doc["files"][label], doc[f"{label}_sha256"]
        else:
            record = doc[label]
            filename, digest = record.get("file", record.get("path")), record["sha256"]
        core.require((filename, digest) == (name, named[name]["sha256"]), "Wrong completion member")


def check_zero(doc, required=False):
    # These native records also use the literal "scientific" alias in a credit object.
    check_credit(doc, required=False)
    scientific = []
    for part in [doc] + [doc[k] for k in ("credit", "credits") if k in doc]:
        if "scientific" in part:
            scientific.append(part["scientific"])
    core.require(
        all(type(v) is int and v == 0 for v in scientific), "Conflicting scientific credit"
    )
    check_credit(dict(doc, formal_scientific_credit=0) if scientific else doc, required=required)


def verify_evidence_pins(data, inputs, controls, suffix=""):
    expected = {f"../reviewer-input{suffix}/{name}": sha for name, sha in inputs.items()}
    expected.update({f"../control{suffix}/{name}": sha for name, sha in controls.items()})
    rows = [line.split(maxsplit=1) for line in data.decode().splitlines()]
    core.require(
        all(len(row) == 2 for row in rows)
        and len(rows) == len(expected)
        and {path: digest for digest, path in rows} == expected,
        "Evidence pins differ from the complete registered inputs and controls",
    )


def verify_lmg_terminal(end, readback, data, categories, inputs, registration):
    pin_sets = [
        (end["pins"], ("ASSESSMENT.json", "REPORT.md", "READBACK.json")),
        (
            readback["output_pins"],
            ("ASSESSMENT.json", "REPORT.md", "OWNER-ACCEPTANCE.md", "EVIDENCE-PINS.sha256"),
        ),
    ]
    for pins, names in pin_sets:
        core.require(
            set(pins) == set(names)
            and all(
                pins[name]["sha256"] == core.sha(data[name])
                and type(pins[name]["bytes"]) is int
                and pins[name]["bytes"] == len(data[name])
                for name in names
            ),
            "LMG terminal member differs",
        )
    core.require(
        end["status"] == "completed_nonblind_assessment"
        and end["verification_failures"] == readback["verification_failures"] == []
        and type(end["verified_inputs"]) is int
        and end["verified_inputs"] == len(inputs)
        and type(end["verified_category_paths"]) is int
        and end["verified_category_paths"] == len(categories) == 6
        and readback["verified_category_paths"]
        == {f"axes.{k}.category": v for k, v in categories.items()}
        and all(
            doc["original_release_row_sha256"] == inputs["RELEASE-ROW.tsv"]
            for doc in (end, readback)
        )
        and end["manifest_sha256"]
        == readback["registered_manifest_sha256"]
        == registration["manifest_sha256"]
        and all(
            type(doc["new_literal_quotations"]) is int and doc["new_literal_quotations"] == 0
            for doc in (end, readback)
        ),
        "LMG terminal and category readback differ",
    )


def verify(root, entry, row, read, detail):
    n, oid = core.identify(entry)
    ref, named = bundle(root, n)
    core.require(
        entry["native"] == {"format": FORMAT, "bundle": ref}
        and entry["source"] == named["ASSESSMENT.json"]
        and entry["case_pointer"] == ""
        and entry["supersedes_sha256"] is None,
        "Wrong scoped native authority",
    )
    data = {name: read(root, item) for name, item in named.items()}
    lmg = n == 6746419
    version = "02" if lmg else "01"
    case_name = "LMG" if lmg else "ACCESSION"
    final_name = f"INDEPENDENT-{case_name}{n}-FINAL-19-{version}.md"
    registration_name = f"REGISTRATION-{n}-{version}.json"
    final = data[final_name].decode()
    reg = json.loads(data[registration_name])
    readback = json.loads(data["READBACK.json"])
    end = json.loads(data["completion.json"])
    core.require(
        json.loads(data["ASSESSMENT.json"]) == row
        and oid in final
        and all(identity(d) == (n, oid) for d in (row, reg, end, readback)),
        "Case identity differs across the signed sources",
    )
    for doc in (reg, end, row, readback):
        check_zero(doc, required=doc is reg or doc is end)
    signed = final.split("\n\n")[1]
    core.require(
        "PASS at " in signed and "HOLD" in final and named[HOLD]["sha256"] in final,
        "Missing scope-limited independent pass or historical hold",
    )
    inputs = members(data["INPUTS.sha256"])
    row_hashes = [
        row[k]
        for k in ("release_row_sha256", "row_sha256", "original_release_row_sha256")
        if k in row
    ]
    core.require(
        row_hashes
        and all(
            h == inputs["RELEASE-ROW.tsv"] == reg["original_release_row_sha256"] for h in row_hashes
        )
        and reg["state"] == "prospective_nonblind_assessment"
        and type(reg["new_literal_quote_allowance"]) is int
        and reg["new_literal_quote_allowance"] == 0
        and type(reg["research_files"]) is int
        and reg["research_files"] == len(inputs)
        and reg["manifest_sha256"] == named["INPUTS.sha256"]["sha256"],
        "Registered original, allowed source boundary or manifest differs",
    )
    (pins_name,) = [name for name in named if name in ("EVIDENCE.sha256", "EVIDENCE-PINS.sha256")]
    controls = {
        "INPUTS.sha256": reg["manifest_sha256"],
        registration_name: named[registration_name]["sha256"],
        f"TASK-{n}-{version}.md": reg["task_sha256"],
    }
    core.require(
        sorted(reg["readable_controls"]) == sorted(controls), "Registered control list differs"
    )
    categories = core.categories(row["axes"])
    verify_evidence_pins(data[pins_name], inputs, controls, "-02" if lmg else "")
    signed_outputs(final, named, pins_name, ("OWNER-ACCEPTANCE.md",) if lmg else ())
    if lmg:
        verify_lmg_terminal(end, readback, data, categories, inputs, reg)
    else:
        check_completion(end, named, pins_name)
    fields = (
        ("judgment", "source_role", "locators", "uncertainty")
        if lmg
        else ("explanation", "source_role", "locator", "uncertainty")
    )
    for axis, category in categories.items():
        independent_axis = (
            rf"^\| {axis} \| {category} \|$" if lmg else rf"\b{axis}(?:\.category=| ){category}\b"
        )
        core.require(
            re.search(independent_axis, final, re.M)
            and all(row["axes"][axis].get(k) for k in fields),
            f"Missing authored or independently read axis {axis}",
        )
    detail["independent_disposition"] = {
        "verdict": signed,
        "unqualified_process_pass": False,
        "independent_final": named[final_name],
        "preparation_chronology_hold": named[HOLD],
        "registered_input_count": len(inputs),
        "source_access": row["axes"]["literature"],
        "source_fidelity": row["axes"]["source_fidelity"],
        "recorded_qualifications": [
            p for p in final.split("\n\n") if "HOLD" in p or p.startswith("Draft chronology:")
        ],
        "native_readback": named["READBACK.json"],
    }
    return row_hashes[0], categories


def require_task18_predecessor(directory, data, expected=PREVIOUS_MANIFEST):
    """Follow the bytes chosen by the generator to the complete, expected manifest."""
    seen = set()
    while core.sha(data) != expected:
        parent = json.loads(data)["previous"]
        core.require(
            parent
            and set(parent) == {"path", "sha256"}
            and Path(parent["path"]).name == parent["path"]
            and re.fullmatch(r"[0-9a-f]{64}", parent["sha256"])
            and parent["sha256"] not in seen,
            "Task19 requires the complete Task18 predecessor" if expected == PREVIOUS_MANIFEST
            else "Additional Task19 cases require the complete #545 predecessor",
        )
        seen.add(parent["sha256"])
        data = core.pinned(directory / parent["path"], parent["sha256"])


def prior_rows(root, manifests, ledger, hashes):
    """Require the real #539 manifest and independently replayed original/decision bindings."""
    prefix = [i for i, (ref, _) in enumerate(manifests) if ref["sha256"] == PREVIOUS_MANIFEST]
    core.require(
        len(prefix) == 1
        and all(
            entry["ordinal"] not in BUNDLES
            for _, entries in manifests[: prefix[0] + 1]
            for entry in entries
        ),
        "Task19 requires the complete Task18 predecessor",
    )
    report = json.loads(core.pinned(root / PREVIOUS, PREVIOUS_SHA))
    prior = {r["ordinal"]: r for r in report["rows"]}
    for n, old in prior.items():
        current = ledger.get(n)
        core.require(
            current
            and current["occurrence_id"] == old["occurrence_id"]
            and hashes[n] == old["row_sha256"]
            and current["versions"][: len(old["versions"])] == old["versions"],
            "A required Task18 predecessor occurrence or decision differs",
        )
    return prior


def manifest(
    root, previous, ordinals, *, resolve=bundle, expected=PREVIOUS_MANIFEST, native_format=FORMAT
):
    previous_bytes = previous.read_bytes()
    require_task18_predecessor(previous.parent, previous_bytes, expected)
    entries = []
    for number in ordinals:
        ref, named = resolve(root, number)
        source = named["ASSESSMENT.json"]
        row = json.loads(core.pinned(root / source["path"], source["sha256"]))
        n, oid = identity(row)
        core.require(n == number, "Wrong original assessment")
        entries.append(
            {
                "ordinal": n,
                "occurrence_id": oid,
                "role": "M5 independently accepted nonblind",
                "source": source,
                "case_pointer": "",
                "supersedes_sha256": None,
                "native": {"format": native_format, "bundle": ref},
            }
        )
    return {
        "format": "edgemech-nonblind-append-manifest/v1",
        "anchor_sha256": json.loads(previous_bytes)["anchor_sha256"],
        "previous": {"path": previous.name, "sha256": core.sha(previous_bytes)},
        "entries": entries,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "previous", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ordinal", action="append", type=int, choices=BUNDLES, required=True)
    args = parser.parse_args()
    result = manifest(args.root, args.previous, args.ordinal)
    with args.out.open("x") as output:
        output.write(json.dumps(result, indent=2) + "\n")
