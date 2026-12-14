"""Extend the frozen #494 census with two named December 9 nonblind decisions.

Read the original September release, predecessor ledger, and M1/M5 source receipts.
Write a private incremental ledger with disjoint occurrence IDs and cumulative counts.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as baseline

PRIOR = "nonblind-assessment-coverage-20261209/full-final.json"
PRIOR_SHA = "8794f94b714a3b22d17679729cc201436be0cbdfd95d23c930efae77f7e23eb1"
M1 = "wsm2073-shape-field-paper-20261209/verified-wsm2073-v2.json"
M1_SHA = "eb3da4970239b1c2b6b46588d9972feeb608528a28c8ce861e63ec9a394e33e0"
M5 = "food-cell-shape-wave-20261209/native-five/case-6611515/scientific-assessment/"
M5_ASSESSMENT = "3eff1f93aa6d1a8473b4671a3e20a3dccca5a581bdc3e79cebdecec76b74897d"
M5_READBACK = "35f7ef5d14a7e904e7b3ad7c9e007f6bf24741ddfffff36eaea7ec65f929029f"
CHECKPOINT = "ROOT216-M1-491-UPTAKE-AND-6611515-ACCEPTED-342.md"
CHECKPOINT_SHA = "c660d94e447c6f2e99bb9ed22f1b0ba74e336271d9699823467a7e35ba15df50"


def zero_credits(doc, science_key):
    for key in (science_key, "production_credit", "calibration_credit"):
        baseline.require(type(doc[key]) is int and doc[key] == 0, "Unexpected review credit")


def native_axes(assessment, readback):
    """Bind all six native rows to the ordered native readback, preserving endpoint roles."""
    pairs = [[r["axis"], r["category"]] for r in assessment["axes"]]
    baseline.require(
        len(pairs) == len({name for name, _ in pairs}) == 6
        and pairs == readback["parsed_dispositions"]
        and all(r["scope"].strip() and r["evidence"].strip() for r in assessment["axes"]),
        "Incomplete, duplicate or discordant M5 axes",
    )
    aliases = {"subject": "subject_node", "object": "object_node"}
    return baseline.categories({aliases.get(k, k): v for k, v in pairs})


def read_sources(root, canary):
    ledger, row_hashes = {}, {}
    doc = json.loads(baseline.pinned(root / M1, M1_SHA))
    row = doc["bacdive_assessment"]
    zero_credits(doc, "scientific_credit")
    zero_credits(row, "formal_scientific_credit")
    baseline.require(
        row["ordinal"] == 3470816 and row["review_mode"] == "individual nonblind assessment",
        "Wrong M1 decision",
    )
    baseline.add(
        ledger,
        row,
        baseline.at_pointer(doc, "/bacdive_assessment/axes"),
        M1,
        M1_SHA,
        "/bacdive_assessment/axes",
    )
    ledger[row["ordinal"]]["origin"] = "M1"
    row_hashes[row["ordinal"]] = row["row_sha256"]
    if canary:
        return ledger, row_hashes

    data = baseline.pinned(root / M5 / "ASSESSMENT.json", M5_ASSESSMENT)
    native = json.loads(data)
    receipt = json.loads(baseline.pinned(root / M5 / "READBACK.json", M5_READBACK))
    accepted = baseline.pinned(root / M5 / CHECKPOINT, CHECKPOINT_SHA).decode()
    zero_credits(native, "formal_scientific_credit")
    zero_credits(receipt, "scientific_credit")
    baseline.require(
        native["ordinal"] == 6611515
        and baseline.identify(receipt) == baseline.identify(native)
        and native["blind_input"] is False
        and native["canonical_save"] is False
        and receipt["status"] == "reopened"
        and [a for a in receipt["saved_artifacts"] if a["name"] == "ASSESSMENT.json"]
        == [{"name": "ASSESSMENT.json", "sha256": M5_ASSESSMENT, "bytes": len(data)}]
        and all(
            s in accepted
            for s in (
                M5_ASSESSMENT,
                M5_READBACK,
                native["occurrence_id"],
                "PASS at this exposed nonblind artifact/source/model/readback scope",
            )
        ),
        "M5 assessment, native readback or later independent acceptance disagree",
    )
    baseline.add(
        ledger, native, native_axes(native, receipt), M5 + "ASSESSMENT.json", M5_ASSESSMENT, "/axes"
    )
    case = ledger[native["ordinal"]]
    case["origin"] = "M5"
    case["native_readback"] = {"source": M5 + "READBACK.json", "sha256": M5_READBACK}
    case["independent_acceptance"] = {"source": M5 + CHECKPOINT, "sha256": CHECKPOINT_SHA}
    row_hashes[native["ordinal"]] = native["row_sha256"]
    return ledger, row_hashes


def extend(prior, added):
    previous = prior["rows"]
    rows = added["rows"]
    all_rows = previous + rows
    baseline.require(
        len({r["ordinal"] for r in all_rows}) == len(all_rows)
        and len({r["occurrence_id"] for r in all_rows}) == len(all_rows),
        "Duplicate prior or incremental original",
    )
    baseline.require(
        not any(r["historical_488_overlap"] or r["frozen_ten_identity_overlap"] for r in rows),
        "Named addition overlaps historical decisions or the calibration roster",
    )
    historical_overlap = sum(r["historical_488_overlap"] for r in all_rows)
    return {
        "predecessor_six_axis": len(previous),
        "predecessor_union_with_historical": prior["summary"]["union_with_historical_minimum"],
        "added": len(rows),
        "added_by_origin": Counter(r["origin"] for r in rows),
        "distinct_six_axis": len(all_rows),
        "historical_overlap": historical_overlap,
        "frozen_ten_identity_overlap": sum(r["frozen_ten_identity_overlap"] for r in all_rows),
        "union_with_historical_minimum": added["summary"]["historical_minimum"]
        + len(all_rows)
        - historical_overlap,
        "eligible_total": added["summary"]["eligible_total"],
        "current_categories": {
            axis: Counter(r["versions"][-1]["categories"][axis] for r in all_rows)
            for axis in baseline.CATEGORIES
        },
        "new_formal_scientific_credit": 0,
        "new_calibration_credit": 0,
        "new_production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--canary", action="store_true")
    args = parser.parse_args()
    prior = json.loads(baseline.pinned(args.root / PRIOR, PRIOR_SHA))
    ledger, expected_rows = read_sources(args.root, args.canary)
    report = baseline.census(args.root, args.release, ledger, {}, args.canary)
    baseline.require(
        all(row["row_sha256"] == expected_rows[row["ordinal"]] for row in report["rows"]),
        "Assessment row SHA differs from physical release",
    )
    report["summary"] = extend(prior, report)
    report["format"] = "edgemech-named-nonblind-six-axis-increment/v1"
    report["phase"] = "one_original" if args.canary else "two_originals"
    report["input_sha256"]["predecessor"] = PRIOR_SHA
    del report["input_sha256"]["named_inventory"]  # bound transitively by the predecessor
    data = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    baseline.save_once(args.out, data)
    baseline.private_readback(args.out, data)
    print(json.dumps({"sha256": baseline.sha(data), "summary": report["summary"]}, sort_keys=True))


if __name__ == "__main__":
    main()
