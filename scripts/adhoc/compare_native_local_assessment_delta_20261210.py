"""Compare bounded native-host results with the independently held M1 coverage identities.

Inputs are the known M1 cutoff, September physical release/scope and SHA-256-pinned
metadata-only operator receipts. Output records source custody and distinct counts
without extending the M1-held private assessment ledger. December 2026.
"""

import argparse
import json
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from verified_native_table_20261210 import checked_value
from verify_native_local_assessment_delta_20261210 import FORMAT, checked_projection, publish

AUTHORED = ("authored-source-coverage-20261210/full.json",
            "084d9eb552ad4f882ca082b8b05233571b690ee73cf4b5e4f9afd30c2095e8ce")
CUTOFF = ("m5-native-task50-51-roster-20261210/pilot-frozen.json",
          "1f8c92f7e5599755fc4b77533b7eae8f6851cb372acb5e506fe4397c376a38f7")


def held_identities(root):
    complete, sparse = (json.loads(core.pinned(root / filename, digest)) for filename, digest in (AUTHORED, CUTOFF))
    by_n = {}
    for row in complete["rows"] + sparse["rows"]:
        data = (row["occurrence_id"], row["row_sha256"])
        checked_value(by_n.setdefault(row["ordinal"], data), data, "agreed physical M1 occurrence")
    summary = sparse["summary"]
    checked_value(len(by_n), summary["distinct_current_authored"], "complete M1 authored identity set")
    checked_value(len(set(i for i, _ in by_n.values())), len(by_n), "unique M1 identities")
    return by_n, summary


def read_delta(path, digest):
    packet = json.loads(core.pinned(path, digest))
    checked_value(set(packet), {"format", "originals", "accepted_in_this_delta", "cumulative_predecessor_verified",
                                "new_formal_credit", "new_calibration_credit", "new_production_credit"}, "metadata receipt fields")
    checked_value(packet["format"], FORMAT, "host-local receipt version")
    checked_value(packet["cumulative_predecessor_verified"], False, "host-local predecessor scope")
    checked_value(packet["accepted_in_this_delta"], len(packet["originals"]), "number of bounded originals")
    for field in ("new_formal_credit", "new_calibration_credit", "new_production_credit"):
        checked_value(packet[field], 0, field)
    core.require(packet["originals"], "Empty local delta")
    return [checked_projection(r, r["ordinal"]) for r in packet["originals"]]


def compare(root, release, receipts):
    baseline, summary = held_identities(root)
    rows, sources = {}, {}
    for path, digest in receipts:
        for row in read_delta(Path(path), digest):
            n = row["ordinal"]
            core.require(n not in rows, "Repeated original across native receipts")
            rows[n], sources[n] = row, digest
    payload = {n: {"ordinal": n, "occurrence_id": r["occurrence_id"],
                   "versions": [{"categories": r["categories"], "sha256": r["assessment_sha256"]}]} for n, r in rows.items()}
    proof = core.census(root, release, payload, {}, len(rows) == 1)
    seen = {row["ordinal"]: row for row in proof["rows"]}
    before_ids = {i for i, _ in baseline.values()}
    out = []
    for n, r in sorted(rows.items()):
        physical = seen[n]
        checked_value(r["row_sha256"], physical["row_sha256"], "physical September row")
        checked_value(n in baseline, r["occurrence_id"] in before_ids, "M1 original and URN membership")
        if n in baseline:
            checked_value(baseline[n], (r["occurrence_id"], r["row_sha256"]), "same enrolled M1 original")
        out.append({"ordinal": n, "occurrence_id": r["occurrence_id"], "row_sha256": r["row_sha256"],
                    "native_local_receipt_sha256": sources[n], "already_m1_authored": n in baseline,
                    "historical_488_overlap": physical["historical_488_overlap"],
                    "frozen_ten_overlap": physical["frozen_ten_identity_overlap"],
                    "artifact_status": r["artifact_status"], "source_status": r["source_status"], "process_status": r["process_status"]})
    new = [r for r in out if not r["already_m1_authored"]]
    return {"format": "edgemech-cross-host-coverage-comparison/v1", "m1_cutoff_sha256": CUTOFF[1],
            "m1_source_roster_sha256": AUTHORED[1], "m1_versioned": summary["distinct_six_axis"],
            "m1_authored": len(baseline), "distinct_new_native_local_only": len(new),
            "observed_authored_across_hosts": len(baseline) + len(new),
            "observed_authored_or_historical_across_hosts": summary["current_authored_or_historical"]
              + sum(not r["historical_488_overlap"] for r in new),
            "new_formal_credit": 0, "new_calibration_credit": 0, "new_production_credit": 0, "rows": out}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--receipt", nargs=2, metavar=("PATH", "OBSERVED_SHA256"), required=True, action="append")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = compare(args.root, args.release, args.receipt)
    digest = publish(args.release.resolve(strict=True), args.out.absolute(), result)
    print(json.dumps({"new_native_local": result["distinct_new_native_local_only"], "comparison_sha256": digest}))


if __name__ == "__main__":
    main()
