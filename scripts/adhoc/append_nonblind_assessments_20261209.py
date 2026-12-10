"""Reconcile explicitly pinned, nonblind assessment manifests with the #494 ledger.

2026-12-09. Inputs are a trusted manifest SHA, the private evidence root, and the
original September release. Output is a private ledger of additions and revisions.
"""

import argparse
import copy
import json
import re
from collections import Counter
from pathlib import Path

import extend_nonblind_six_axis_coverage_20261209 as initial
import native_four_assessments_20261210 as four
import nonblind_six_axis_coverage_20261209 as core
import parallel_nonblind_receipts_20261209 as parallel
import s877_assembly_assessment_20261210 as s877
import scoped_deposit_nonblind_20261210 as deposit
import task18_deposit_assessments_20261210 as task18
import task19_accession_pair_20261210 as pair19
import task19_deposit_assessments_20261210 as task19
import verified_native_batch_20261210 as batch
import wave_nonblind_decisions_20261209 as wave

ANCHOR = "nonblind-assessment-coverage-20261209/increment-full.json"
ANCHOR_SHA = "646bc407247c28963557950b4a2b0a297b400e3b656c71784f6c515e597af66d"
FORMAT = "edgemech-nonblind-append-manifest/v1"


def checked_file(directory, ref):
    core.require(set(ref) == {"path", "sha256"}, "Expected a path and SHA-256")
    name = Path(ref["path"])
    core.require(
        not name.is_absolute() and ".." not in name.parts and name.parts,
        "Input path must be relative",
    )
    core.require(re.fullmatch(r"[0-9a-f]{64}", ref["sha256"]), "Invalid input SHA-256")
    return core.pinned(directory / name, ref["sha256"])


def manifest_chain(path, expected, previous):
    """Follow authenticated predecessor links back to the reviewed 45-case anchor."""
    chain, seen = [], set()
    directory = path.parent
    ref = {"path": path.name, "sha256": expected}
    while ref is not None:
        doc = json.loads(checked_file(directory, ref))
        core.require(ref["sha256"] not in seen, "Repeated manifest in chain")
        seen.add(ref["sha256"])
        core.require(
            set(doc) == {"format", "anchor_sha256", "previous", "entries"}
            and doc["format"] == FORMAT
            and doc["anchor_sha256"] == ANCHOR_SHA
            and isinstance(doc["entries"], list)
            and doc["entries"],
            "Manifest does not extend the reviewed anchor",
        )
        if not chain:
            parent = doc["previous"]
            core.require(
                (parent["sha256"] if parent else ANCHOR_SHA) == previous,
                "Manifest forks from the supplied accepted predecessor",
            )
        chain.append((ref, doc["entries"]))
        ref = doc["previous"]
    return list(reversed(chain))


def source_id(doc):
    ordinal = doc.get("original_ordinal", doc.get("ordinal"))
    core.require("ordinal" not in doc or doc["ordinal"] == ordinal, "Conflicting source ordinal")
    return core.identify({"ordinal": ordinal, "occurrence_id": doc["occurrence_id"]})


def author_ids(row):
    return {
        " ".join(value.split()).casefold()
        for key in ("owner", "author")
        if isinstance(value := row.get(key), str) and value.strip()
    }


def independent_pass(text, row, entry, native=None):
    """Verify an explicit structured pass or one of the two archived approval formats."""
    n, identifier = source_id(row)
    digest = entry["source"]["sha256"]
    if native is not None:
        core.require(
            re.fullmatch(r"[0-9a-f]{64}", native["review_sha256"]), "Invalid native review digest"
        )
    if text.lstrip().startswith("{"):
        attestation = json.loads(text)
        authors = author_ids(row)
        reviewer = attestation.get("independent_reviewer")
        core.require(
            authors
            and isinstance(reviewer, str)
            and reviewer.strip()
            and " ".join(reviewer.split()).casefold() not in authors,
            "Structured acceptance requires an independent reviewer distinct from its source author",
        )
        core.require(
            attestation["format"] == "edgemech-independent-nonblind-acceptance/v1"
            and attestation["verdict"] == "PASS"
            and source_id(attestation) == (n, identifier)
            and attestation["assessment_sha256"] == digest
            and attestation["role"] == entry["role"]
            and (
                native is None
                or (
                    attestation["readback_sha256"] == native["readback"]["sha256"]
                    and attestation["independent_review_sha256"] == native["review_sha256"]
                )
            ),
            "Independent structured approval does not bind this case",
        )
        return
    ordinal = rf"(?:{n}|{n:,})"
    if native is None:
        filename = re.escape(Path(entry["source"]["path"]).name)
        core.require(
            re.search(rf"\bordinal {ordinal} passes the source and six-axis checks\.", text)
            and re.search(
                rf"^\| Accepted (?:successor|assessment) {filename} \| {digest} \|$",
                text,
                re.MULTILINE,
            ),
            "No case-bound independent M1 pass",
        )
        return
    review = native["review_sha256"]
    accepted = [
        p
        for p in re.split(r"\n\s*\n", text)
        if (
            identifier in p
            or re.search(rf"(?:original|sequential|ordinal|case)\s*{ordinal}(?!\d)", p)
        )
        and digest in p
        and native["readback"]["sha256"] in p
        and re.search(rf"{review} passed the six axes/source/model/readback scope\.", p)
    ]
    core.require(len(accepted) == 1, "No unique case-bound independent M5 pass")


def verify_native(root, entry, row, data):
    native = entry["native"]
    core.require(set(native) == {"readback", "approval", "review_sha256"}, "Missing native proof")
    readback = json.loads(checked_file(root, native["readback"]))
    approval = checked_file(root, native["approval"]).decode()
    core.require(
        row["blind_input"] is False
        and row["canonical_save"] is False
        and all("origin" not in record or record["origin"] == "M5" for record in (row, readback))
        and isinstance(readback.get("owner"), str)
        and " ".join(readback["owner"].split()).casefold() in author_ids(row)
        and source_id(readback) == source_id(row),
        "M5 source/readback identity or role differs",
    )
    digest = entry["source"]["sha256"]
    if isinstance(row["axes"], list):
        axes = initial.native_axes(row, readback)
        initial.zero_credits(readback, "scientific_credit")
        artifacts = [a for a in readback["saved_artifacts"] if a["name"] == "ASSESSMENT.json"]
        core.require(
            artifacts == [{"name": "ASSESSMENT.json", "sha256": digest, "bytes": len(data)}]
            and readback["status"] == "reopened",
            "Wrong native writer receipt",
        )
    else:
        aliases = {"subject": "subject_node", "object": "object_node"}
        axes = core.categories({aliases.get(k, k): v for k, v in row["axes"].items()})
        core.require(
            len(row["axes"]) == len(axes)
            and all(
                item["assessment"].strip() and item["evidence"] for item in row["axes"].values()
            )
            and readback["blind_input"] is False
            and readback["canonical_save"] is False
            and readback["owner"] == row["owner"]
            and readback["artifacts"]["ASSESSMENT.json"] == {"sha256": digest, "bytes": len(data)}
            and all(
                type(readback["credits"][k]) is int and readback["credits"][k] == 0
                for k in ("calibration", "production", "formal_scientific")
            ),
            "Wrong native writer receipt",
        )
    independent_pass(approval, row, entry, native)
    return axes


def source_decision(root, entry, details=None):
    required = {"ordinal", "occurrence_id", "role", "source", "case_pointer", "supersedes_sha256"}
    native = entry["role"] == "M5 independently accepted nonblind"
    if entry["role"] == "M1 independently accepted nonblind":
        required.add("independent_readback")
    if "source_predecessor" in entry:
        required.add("source_predecessor")
    core.require(
        set(entry) == required | ({"native"} if native else set()),
        "Unexpected or missing manifest entry fields",
    )
    data = checked_file(root, entry["source"])
    doc = json.loads(data)
    row = core.at_pointer(doc, entry["case_pointer"])
    core.require(
        "origin" not in doc or doc["origin"] == ("M5" if native else "M1"),
        "Declared source origin contradicts the assessment role",
    )
    if entry["ordinal"] in batch.CASES and entry["supersedes_sha256"] is None:
        core.require(native and entry["native"].get("format") == batch.FORMAT,
                     "Original requires its registered native bundle")
        return batch.verify(root, entry, row, checked_file, details if details is not None else {})
    if entry["ordinal"] in four.BUNDLES and entry["supersedes_sha256"] is None:
        core.require(native and entry["native"].get("format") == four.FORMAT,
                     "Four-case original requires its independent final and caller")
        return four.verify(root, entry, row, checked_file, details if details is not None else {})
    if entry["ordinal"] == s877.ORDINAL and entry["supersedes_sha256"] is None:
        core.require(native and entry["native"].get("format") == s877.FORMAT,
                     "The original S-877 assessment requires its attempt-04 native proof")
        return s877.verify(root, entry, row, checked_file, details if details is not None else {})
    if entry["ordinal"] in pair19.CASES and entry["supersedes_sha256"] is None:
        core.require(
            native and entry["native"].get("format") == pair19.FORMAT,
            "Additional Task19 original requires its scoped native proof",
        )
        return pair19.verify(root, entry, row, checked_file, details if details is not None else {})
    if entry["ordinal"] in task19.BUNDLES and entry["supersedes_sha256"] is None:
        core.require(native and entry["native"].get("format") == task19.FORMAT,
                     "Registered Task19 original requires its scoped native proof")
        return task19.verify(root, entry, row, checked_file, details if details is not None else {})
    core.require(source_id(row) == core.identify(entry), "Manifest and source identity disagree")
    if entry["ordinal"] in task18.BUNDLES and entry["supersedes_sha256"] is None:
        core.require(native and entry["native"].get("format") == task18.FORMAT,
                     "Registered Task18 original requires its scoped native proof")
        return task18.verify(root, entry, row, checked_file, details if details is not None else {})
    if native and entry["native"].get("format") == parallel.FORMAT:
        return parallel.verify(root, entry, row, data, checked_file)
    if native and entry["native"].get("format") == deposit.FORMAT:
        return deposit.verify(root, entry, row, checked_file)
    if native and entry["native"].get("format") in {wave.FORMAT, wave.SCOPED_FORMAT}:
        return wave.verify(root, entry, row, checked_file)
    initial.zero_credits(row, "formal_scientific_credit")
    declared = row.get("supersedes_sha256", row.get("predecessor_sha256"))
    if "source_predecessor" in entry:
        ref = entry["source_predecessor"]
        predecessor = core.at_pointer(json.loads(checked_file(root, ref)), entry["case_pointer"])
        core.require(
            ref["sha256"] == declared
            and source_id(predecessor) == source_id(row)
            and predecessor["row_sha256"] == row["row_sha256"],
            "Wrong source predecessor",
        )
    else:
        core.require(
            declared == entry["supersedes_sha256"],
            "Authored decision does not name the predecessor being revised",
        )
    if entry["supersedes_sha256"] is not None:
        core.require(declared == entry["supersedes_sha256"], "Registered predecessor differs")
    if native:
        axes = verify_native(root, entry, row, data)
    else:
        core.require(
            entry["role"] in {"M1 authored nonblind", "M1 independently accepted nonblind"}
            and row.get("origin") == "M1"
            and row.get("blind_input", False) is False
            and row.get("canonical_save", False) is False
            and row.get("review_mode") == "individual nonblind assessment",
            "Unsupported authoring role or mode",
        )
        axes = core.categories(row["axes"])
        core.require(
            all(
                isinstance(item, dict) and item.get("finding", "").strip()
                for item in row["axes"].values()
            ),
            "M1 axes need authored findings",
        )
        if "independent_readback" in entry:
            independent_pass(checked_file(root, entry["independent_readback"]).decode(), row, entry)
    return row["row_sha256"], axes


def anchor_rows(root):
    prior = json.loads(core.pinned(root / initial.PRIOR, initial.PRIOR_SHA))
    increment = json.loads(core.pinned(root / ANCHOR, ANCHOR_SHA))
    rows = prior["rows"] + increment["rows"]
    core.require(
        len(rows)
        == len({r["ordinal"] for r in rows})
        == len({r["occurrence_id"] for r in rows})
        == 45,
        "Wrong anchor population",
    )
    return {r["ordinal"]: r for r in rows}


def apply_version(ledger, anchored, entry, axes):
    number, identifier = core.identify(entry)
    if number not in ledger and number in anchored:
        ledger[number] = copy.deepcopy(anchored[number])
    previous = ledger.get(number)
    digest = entry["source"]["sha256"]
    if previous:
        core.require(
            previous["occurrence_id"] == identifier
            and entry["supersedes_sha256"] == previous["versions"][-1]["sha256"]
            and all(v["sha256"] != digest for v in previous["versions"]),
            "Existing original requires a distinct decision bound to its current version",
        )
    else:
        core.require(entry["supersedes_sha256"] is None, "Superseded original is absent")
    proof = entry.get("native", {})
    wave_entry = proof.get("format") in {wave.FORMAT, wave.SCOPED_FORMAT}
    literal = wave_entry and not all(v in core.CATEGORIES[k] for k, v in axes.items())
    insert = core.add_version if literal else core.add
    insert(
        ledger,
        entry,
        axes,
        entry["source"]["path"],
        digest,
        entry["case_pointer"] + proof.get("decision_pointer", "/decisions" if literal else "/axes"),
        entry["supersedes_sha256"],
    )
    version = ledger[number]["versions"][-1]
    version["assessment_role"] = entry["role"]
    if proof.get("format") in {wave.SCOPED_FORMAT, deposit.FORMAT}:
        version["independent_disposition"] = proof["independent_disposition"]
    if proof.get("format") == deposit.FORMAT:
        version["authored_relation_basis_pointers"] = [
            "/axes/relation/" + field for field in deposit.RELATION_FIELDS
        ]
    if literal:
        version["category_vocabulary"] = "native_authored_verbatim"
    for name in ("native", "independent_readback", "source_predecessor"):
        if name in entry:
            version[name] = entry[name]


def run(args):
    anchored = anchor_rows(args.root)
    manifests = manifest_chain(args.manifest, args.manifest_sha256, args.previous_sha256)
    ledger, hashes = {}, {}
    new_deposits = set()
    processed = set()
    for ref, entries in manifests:
        for entry in entries:
            if entry["ordinal"] in batch.CASES and entry["supersedes_sha256"] is None:
                predecessor = batch.CASES[entry["ordinal"]].get("required_predecessor", batch.PREDECESSOR)
                core.require(predecessor in processed, "Native batch requires its predecessor")
            if entry["ordinal"] in four.BUNDLES and entry["supersedes_sha256"] is None:
                core.require(four.PREVIOUS in processed, "Four-case append requires #560")
            if entry["ordinal"] == s877.ORDINAL and entry["supersedes_sha256"] is None:
                s877.require_predecessor(processed)
            details = {}
            digest, axes = source_decision(args.root, entry, details)
            n = entry["ordinal"]
            core.require(
                hashes.setdefault(n, digest) == digest, "Case versions bind different rows"
            )
            apply_version(ledger, anchored, entry, axes)
            if details:
                ledger[n]["versions"][-1].update(details)
                new_deposits.add(n)
        processed.add(ref["sha256"])
    audit = core.census(args.root, args.release, ledger, {}, False)
    for row in audit["rows"]:
        core.require(
            row["row_sha256"] == hashes[row["ordinal"]], "Physical and authored row differ"
        )
    combined = anchored | ledger
    authored = {}
    added19 = new_deposits & task19.BUNDLES.keys()
    added_pair = new_deposits & pair19.CASES.keys()
    if added_pair:
        authored = pair19.summarize(args.root, manifests, combined, hashes, added_pair)
    elif added19:
        prior = task19.prior_rows(args.root, manifests, ledger, hashes)
        authored = task18.summarize(args.root, anchored | prior,
                                    combined, added19, prior_count=79, prior_sha=task19.PREVIOUS_SHA,
                                    count_key="new_task19_originals")
    elif new_deposits:
        prior = json.loads(core.pinned(args.root / task18.VERSIONED, task18.VERSIONED_SHA))
        authored = task18.summarize(args.root, anchored | {r["ordinal"]: r for r in prior["rows"]},
                                    combined, new_deposits)
    core.require(
        len(combined) == len({r["occurrence_id"] for r in combined.values()}),
        "One occurrence ID has multiple ordinals",
    )
    history = audit["summary"]["historical_minimum"]
    overlap = sum(r["historical_488_overlap"] for r in combined.values())
    latest = [r["versions"][-1] for r in combined.values()]
    standard = [v for v in latest if v.get("category_vocabulary") != "native_authored_verbatim"]
    verbatim = [v for v in latest if v.get("category_vocabulary") == "native_authored_verbatim"]
    literal_summary = {}
    if verbatim:
        literal_summary = {
            "standardized_category_originals": len(standard),
            "native_verbatim_category_originals": len(verbatim),
            "native_verbatim_categories": {
                axis: Counter(v["categories"][axis] for v in verbatim) for axis in core.CATEGORIES
            },
        }
    return {
        "format": "edgemech-nonblind-append-readback/v1",
        "input_sha256": {
            "frozen_43": initial.PRIOR_SHA,
            "frozen_45": ANCHOR_SHA,
            "manifest_chain": [ref for ref, _ in manifests],
            "original_manifest": core.MANIFEST,
            "edge_member": core.MEMBER_SHA,
            "selected_scope": core.SCOPE,
            "historical_sources": core.HISTORY,
            "frozen_ten_identities": core.FROZEN_SHA,
        },
        "rows": audit["rows"],
        "summary": {
            "anchor_six_axis": len(anchored),
            "distinct_six_axis": len(combined),
            "additional_originals": len(combined) - len(anchored),
            "additional_decisions": sum(len(entries) for _, entries in manifests),
            "historical_minimum": history,
            "historical_overlap": overlap,
            "union_with_historical_minimum": history + len(combined) - overlap,
            "frozen_ten_identity_overlap": sum(
                r["frozen_ten_identity_overlap"] for r in combined.values()
            ),
            "eligible_total": audit["summary"]["eligible_total"],
            "current_categories": {
                axis: Counter(v["categories"][axis] for v in standard) for axis in core.CATEGORIES
            },
            **literal_summary,
            **authored,
            "new_formal_scientific_credit": 0,
            "new_calibration_credit": 0,
            "new_production_credit": 0,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "out", "manifest"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--previous-sha256", required=True)
    args = parser.parse_args()
    result = run(args)
    data = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    core.save_once(args.out, data)
    core.private_readback(args.out, data)
    print(json.dumps({"sha256": core.sha(data), "summary": result["summary"]}, sort_keys=True))


if __name__ == "__main__":
    main()
