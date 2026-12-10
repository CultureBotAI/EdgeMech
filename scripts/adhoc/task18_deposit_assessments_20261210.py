"""Verify the five Task18 native deposit bundles for the nonblind ledger, 2026-12-10.

Inputs are dated M5 files copied to the private evidence root and the #534 baseline.
Return authored categories, signed evidence scope and source-access limits.
"""

import json
import re
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from wave_nonblind_decisions_20261209 import check_credit

FORMAT = "edgemech-task18-native-deposit/v1"
DIRECTORY = "m5-task18-deposit-followons-20261210"
BUNDLES = {
    6559546: "fb394a0d6ff3d409c8e4c9416e77063cb9108c4110290f674b786db928c746a8",
    3401972: "69f6e856b8d334a3200286bc131847d117bde527c6a37d075c63f0322944f8b0",
    4391466: "c4d8e58a1879513115e66235f491916236725ea8ba6227df45aadda96d48dd4c",
    6594946: "1427d378842150da4f08042b896dc6eba07d81fba8f037750149c84ea493af8a",
    6943852: "591767d6c2be3da72e48b1294a4059df0db4ae4ac92e49eac6a5a4b231dc8ddd",
}
PRIOR = "native-authored-coverage-20261210/reconcile-full-535.json"
PRIOR_SHA = "229c229e06a996094c13ebbb196dc2d7b852fb47613ee6aefd3306dfaeb21343"
VERSIONED = "drc1506-bcrc-4391464-deposit-20261209/ledger-append-01.json"
VERSIONED_SHA = "15dac0be86fa047acbee356c94ddec77daedbb51192f64a9e7f1341afb621f98"
PASS_SCOPE = "SOURCE-BOUND ASSESSMENT ARTIFACT / ACTUAL INPUT-ACCESS / NATIVE TERMINAL"
PROSPECTIVE = "8edadea60c2452e8c88fcad09f276c0f04c66824ffc5b4cb131dfbcefbc749b1"
FINAL_LIST = "d64251622e0ede8ea265bf749f5325401a2cdb0d062616d0b8555f2b61e77531"
STARTS = {
    "01": "91082303589fc9ff17d7df62b36480d81cad1a69ecf6b6b683f59db9077a3080",
    "02": "8c7dee9c7f6f4b81060235e49758cd0aded9ed6ec3a255fe9859d18d82e69bb6",
}


def members(data):
    output = {}
    for line in data.decode().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        core.require(match, "Invalid SHA-256 list")
        digest, name = match.groups()
        path = Path(name)
        core.require(
            not path.is_absolute() and ".." not in path.parts and name not in output,
            "Unsafe or repeated SHA-256 entry",
        )
        output[name] = digest
    return output


def signed_decision(text, number, identifier, names, axes):
    paragraphs = text.split("\n\n")
    core.require(
        re.fullmatch(
            rf"# Independent final (?:readback|review) — Task18 occurrence ?{number}", paragraphs[0]
        )
        and (
            f"PASS at {PASS_SCOPE} scope." in paragraphs[1]
            or "PASS at source-bound assessment-artifact, actual input-access and native-terminal scope."
            in paragraphs[1]
        )
        and identifier in text,
        "Independent approval does not bind this case and scope",
    )
    for name, digest in names.items():
        found = re.findall(rf"^\| {re.escape(name)} \| ([0-9a-f]{{64}}) \|$", text, re.M)
        core.require(found == [digest], f"Independent seven-artifact table differs for {name}")
    hits = [
        p
        for p in paragraphs
        if all(re.search(rf"\b{axis} {re.escape(value)}\b", p) for axis, value in axes.items())
    ]
    table = re.findall(
        r"^\| (claim|literature|subject_node|object_node|relation|source_fidelity) \| ([A-Z_]+) \|$",
        text,
        re.M,
    )
    core.require(
        (len(hits) == 1 and not table) or (not hits and len(table) == 6 and dict(table) == axes),
        "Six categories differ from the independent final",
    )
    return paragraphs[1]


def terminal_evidence(root, read, n, registration_name, count, final_ref, outputs, axes):
    receipts = members(
        read(root, {"path": f"{DIRECTORY}/final-index.source.sha256", "sha256": FINAL_LIST})
    )
    by_name = {
        Path(path).name: {"path": f"{DIRECTORY}/{path}", "sha256": digest}
        for path, digest in receipts.items()
    }
    index_ref = by_name["INDEPENDENT-DEPOSIT-FIVE-FINAL-INDEX-18-01.md"]
    root_ref = by_name["ROOT216-ALL-FIVE-TERMINAL-AND-533-UPTAKE-359.md"]
    index = read(root, index_ref).decode().splitlines()
    version = registration_name.removesuffix(".json").rsplit("-", 1)[1]
    labels = [
        axes[name]
        for name in (
            "claim",
            "literature",
            "relation",
            "subject_node",
            "object_node",
            "source_fidelity",
        )
    ]
    core.require(
        f"| {n} v{version},{count} inputs | {Path(final_ref['path']).name} | {final_ref['sha256']} | PASS |"
        in index
        and "| " + " | ".join([str(n), *labels]) + " |" in index
        and f"| {n} | {outputs['ASSESSMENT.json']} | {outputs['completion.json']} |" in index,
        "Final index does not bind this case's scoped pass, vector, boundary and completion",
    )
    checkpoint = read(root, root_ref).decode().splitlines()
    core.require(
        any(
            line.startswith(f"-{n}: ")
            and f"completion{outputs['completion.json']}; assessment{outputs['ASSESSMENT.json']}."
            in line
            for line in checkpoint
        ),
        "Original terminal checkpoint differs",
    )
    return {"five_case_independent_index": index_ref, "native_terminal_checkpoint": root_ref}


def verify(root, entry, row, read, detail):
    n, identifier = core.identify(entry)
    proof = entry["native"]
    ref = {"path": f"{DIRECTORY}/case-{n}.source.sha256", "sha256": BUNDLES[n]}
    core.require(
        proof == {"format": FORMAT, "bundle": ref}
        and entry["case_pointer"] == ""
        and entry["supersedes_sha256"] is None,
        "Wrong Task18 authority or successor",
    )
    paths = members(read(root, ref))
    by_name = {Path(p).name: {"path": f"{DIRECTORY}/{p}", "sha256": h} for p, h in paths.items()}
    core.require(len(paths) == len(by_name) == 10, "Wrong Task18 case-bundle cardinality")
    files = {name: read(root, item) for name, item in by_name.items()}
    core.require(
        by_name["ASSESSMENT.json"] == entry["source"]
        and json.loads(files["ASSESSMENT.json"]) == row,
        "Wrong assessment bytes",
    )
    final_name = f"INDEPENDENT-DEPOSIT{n}-FINAL-ASSESSMENT-18-01.md"
    (registration_name,) = [name for name in files if name.startswith(f"REGISTRATION-{n}-")]
    outputs = {
        name: item["sha256"]
        for name, item in by_name.items()
        if name not in {final_name, registration_name, "INPUTS.sha256"}
    }
    final = files[final_name].decode()
    axes = core.categories(row["axes"])
    verdict = signed_decision(final, n, identifier, outputs, axes)
    reg = json.loads(files[registration_name])
    readback = json.loads(files["READBACK.json"])
    end = json.loads(files["completion.json"])
    for doc in (reg, row, readback, end):
        core.require(core.identify(doc) == (n, identifier), "Case ordinal or ID disagrees")
    for doc in (reg, row, readback, end, row.get("disposition", {})):
        # These native records declare literal proof as a boolean, independently
        # of the three numeric admission counters used by the earlier reader.
        credits = dict(doc)
        if credits.get("native_literal_proof") is False:
            credits["native_literal_proof"] = 0
        check_credit(credits, required=doc is reg or doc is end)
    core.require(
        reg["status"] == "prospective_nonblind_single_case"
        and reg["allow_other_inputs"] is False
        and type(reg["new_literal_quote_allowance"]) is int
        and reg["new_literal_quote_allowance"] == 0,
        "Wrong exposure or prospective input boundary",
    )
    inputs = members(files["INPUTS.sha256"])
    core.require(
        type(reg["research_file_count"]) is int
        and len(inputs) == reg["research_file_count"]
        and reg["positive_manifest_sha256"] == by_name["INPUTS.sha256"]["sha256"]
        and inputs["CASE.json"] == reg["case_sha256"]
        and inputs["RELEASE-ROW.tsv"] == reg["original_release_row_sha256"] == row["row_sha256"]
        and reg["positive_manifest_sha256"] in final
        and by_name[registration_name]["sha256"] in final,
        "Different registered research inputs or original row",
    )
    common = Path(by_name[final_name]["path"]).parent
    (start,) = [suffix for suffix, digest in STARTS.items() if digest in final]
    for filename, digest in (
        ("INDEPENDENT-DEPOSIT-FINAL-INPUT-CALLERS-18-02.md", PROSPECTIVE),
        (f"INDEPENDENT-DEPOSIT-ACTUAL-STARTS-18-{start}.md", STARTS[start]),
    ):
        core.require(
            digest in final
            and str(n) in read(root, {"path": str(common / filename), "sha256": digest}).decode(),
            "Independent final does not bind its actual-start or registration review",
        )
    core.require(
        all(
            (axis.get("reasoning") or (name == "relation" and axis.get("primary_basis")))
            and axis.get("evidence")
            and axis.get("limitations")
            for name, axis in row["axes"].items()
        ),
        "Unexplained or unqualified axis",
    )
    # The signed native decision includes article, collection and access qualifications.
    # Preserve its precise wording privately; the public manifest references only hashes.
    detail.update(
        independent_disposition={
            **terminal_evidence(
                root, read, n, registration_name, len(inputs), by_name[final_name], outputs, axes
            ),
            "scope": PASS_SCOPE,
            "verdict": verdict,
            "unqualified_process_pass": False,
            "final": by_name[final_name],
            "registered_input_count": len(inputs),
            "registered_endpoint_extent": reg["endpoint_extent"],
            "paper_and_collection_evidence": row["axes"]["literature"],
            "source_fidelity_limits": row["axes"]["source_fidelity"].get("limitations"),
            "native_access_readback": by_name["READBACK.json"],
            "prior_hold_mentions_with_source_context": [
                p for p in final.split("\n\n") if re.search(r"\bHOLD\b", p)
            ],
            "authored_endpoint_limits": {
                axis: row["axes"][axis]["limitations"] for axis in ("subject_node", "object_node")
            },
        }
    )
    return row["row_sha256"], axes


def summarize(root, prior_versioned, combined, added, *, prior_count=74, prior_sha=PRIOR_SHA,
              count_key="new_task18_originals"):
    audit = json.loads(core.pinned(root / PRIOR, PRIOR_SHA))
    native = {
        r["ordinal"]: r["occurrence_id"]
        for r in audit["rows"]
        if r["native_extent"] in {"authored_categories", "authored_narrative"}
    }
    prior = {n: r["occurrence_id"] for n, r in prior_versioned.items()} | native
    core.require(len(prior) == len(set(prior.values())) == prior_count, "Wrong prior authored baseline")
    history = core.historical_pairs(root)
    frozen = set(core.pinned(root / core.FROZEN, core.FROZEN_SHA).decode().splitlines())
    seen = set(prior.values()) | set(history.values()) | frozen
    for n in added:
        core.require(
            n not in prior and n not in history and combined[n]["occurrence_id"] not in seen,
            "Follow-on overlaps a prior authored, historical or calibration original",
        )
    current = set(prior.values()) | {r["occurrence_id"] for r in combined.values()}
    return {
        "prior_authored_sha256": prior_sha,
        "prior_distinct_authored": len(prior),
        "distinct_current_authored": len(current),
        "current_authored_or_historical": len(current | set(history.values())),
        count_key: len(added),
    }


def manifest(root, previous, ordinals):
    """Create a public append manifest from the case hashes and original IDs only."""
    previous_bytes = previous.read_bytes()
    entries = []
    for n in ordinals:
        ref = {"path": f"{DIRECTORY}/case-{n}.source.sha256", "sha256": BUNDLES[n]}
        files = members(core.pinned(root / ref["path"], ref["sha256"]))
        (name,) = [p for p in files if Path(p).name == "ASSESSMENT.json"]
        source = {"path": f"{DIRECTORY}/{name}", "sha256": files[name]}
        assessment = json.loads(core.pinned(root / source["path"], source["sha256"]))
        core.require(assessment["ordinal"] == n, "Different original in native source")
        entries.append(
            dict(
                ordinal=n,
                occurrence_id=assessment["occurrence_id"],
                role="M5 independently accepted nonblind",
                case_pointer="",
                supersedes_sha256=None,
                source=source,
                native={"format": FORMAT, "bundle": ref},
            )
        )
    return {
        "format": "edgemech-nonblind-append-manifest/v1",
        "anchor_sha256": json.loads(previous_bytes)["anchor_sha256"],
        "previous": {"path": previous.name, "sha256": core.sha(previous_bytes)},
        "entries": entries,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=manifest.__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--ordinal", action="append", type=int, choices=BUNDLES, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = manifest(args.root, args.previous, args.ordinal)
    with args.out.open("x") as output:
        output.write(json.dumps(result, indent=2) + "\n")
