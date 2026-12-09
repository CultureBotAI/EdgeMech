"""2026-12-09, #224. Reconcile immutable sample ledgers and round02 identity-only inputs.

Read the EdgeMech Git objects and three private December receipts. Write a private
JSON receipt containing case identities and counts. Do not inspect assessment prose.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path

SAMPLE = "f841b1dff874e78d1a14075413be6a92c90f1378"
ROUND = "d75359fb80020d6e634932ddd4e6f4d32f387822"
FIRST = "artifacts/edge-sample-review-20261112"
FRESH = "artifacts/edge-recanary-20261113"
PACKETS = "artifacts/edge-calibration-round02-20261116"
CUTOFF = "2026-11-20T05:26:45Z"
GIT_PINS = {
    f"{FIRST}/manifest.jsonl": "1457df4e1528d7749f39bc47b6a00d06571ea215e39934216f4bc75a2dc6c4f4",
    f"{FIRST}/source-adjudications.json": "c2705d3222296618c5eb97cd154e08ce9b6f693f75e3722f97d98b039bde56a7",
    f"{FIRST}/scientific-ledger.jsonl": "eeb17905979a2447fbef23f5f8b2c008fdb8dcc5a2b194b9edcc5671682fcb0f",
    f"{FRESH}/source-adjudications.json": "892481fe6beff8a7ba05c64440f8b7e96939bbfbc539ba08f1261cc3b67023ea",
    f"{FRESH}/scientific-ledger.jsonl": "3e9b5f30f03a7773f003092bbcf7063193f513b487375e3ffc49da59f94d69ac",
    "artifacts/edge-calibration-20261115/cohort.json": "1dc756b0ba628756baf544cacf36f0a1ab2e4c68eed6724ee281205f22d606ee",
}
PRIVATE_PINS = {
    "historical-transforms-full-v3.json": "fca3e85205a765c635f064e5030b5b646532dc8ef3330d121ba29e1a3bfe65b1",
    "historical-source-time-224/full.json": "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9",
    "historical-transform-lineage-224/producer-inventory-v2.json": "6711320be69ae91483ec6a2276f7d81e12840ee4598cfff00ba7adf844f23e63",
}
AXES = {"claim", "literature", "relation", "subject_node", "object_node", "source_fidelity"}


def authority(condition, description):
    if not condition:
        raise ValueError(description)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(data, expected):
    authority(sha(data) == expected, f"SHA-256 mismatch for {expected}")
    return data


def git(*args):
    return subprocess.check_output(["git", *args])


def source(rev, path):
    return checked(git("show", f"{rev}:{path}"), GIT_PINS[path])


def records(data, path):
    if path.endswith(".jsonl"):
        return (json.loads(line) for line in data.splitlines())
    return json.loads(data)


def unique(rows, key):
    found = {}
    for row in rows:
        value = row[key]
        authority(value not in found, f"duplicate {key}")
        found[value] = row
    return found


def submitted_assessment(data, reviewer, case, oid):
    packet = json.loads(data)
    authority(
        (packet["reviewer"], packet["case_id"], packet["occurrence_id"], packet["mode"])
        == (reviewer, case, oid, "round"),
        "packet attribution",
    )
    assessments = unique(packet["assessments"], "axis")
    authority(
        assessments.keys() == AXES
        and all(
            re.fullmatch("[0-9a-f]{64}", a["authored_assessment_sha256"]) and a["category"]
            for a in assessments.values()
        ),
        "authored axes",
    )
    authority(
        type(packet["kg_admissions"]) is int
        and packet["kg_admissions"] == 0
        and packet["canonical_persistence_asserted"] is False,
        "source admissions and persistence",
    )
    return {
        "reviewer": reviewer,
        "sha256": sha(data),
        "authored_axes": len(assessments),
        "completion": packet["completion"],
    }


def transform_comparison(sample_row, crosswalk_row):
    """Use the observed triple multiplicity only within the authenticated transform-only crosswalk."""
    authority(
        (
            sample_row["occurrence_id"],
            sample_row["row_number"],
            sample_row["transform_row_number"],
            sample_row["origin_transform"],
        )
        == (
            crosswalk_row["transform_id"],
            crosswalk_row["global_number"],
            crosswalk_row["transform_number"],
            crosswalk_row["origin"],
        ),
        "transform row coordinates",
    )
    authority(crosswalk_row["classification"] == "transform_lineage_only", "release lineage")
    n = crosswalk_row["same_triple_release_rows"]
    authority(type(n) is int and n >= 0, "invalid triple match count")
    return {
        "same_triple_release_matches": n,
        "same_triple_class": "none" if n == 0 else "one" if n == 1 else "multiple",
        "certified_release_lineage": False,
    }


def run(phase, private_dir):
    committed = git("show", "-s", "--format=%cI", ROUND).decode().strip()
    authority(
        datetime.fromisoformat(committed) < datetime.fromisoformat(CUTOFF.replace("Z", "+00:00")),
        "cutoff",
    )
    transforms, history, producers = [
        json.loads(checked((private_dir / name).read_bytes(), expected))
        for name, expected in PRIVATE_PINS.items()
    ]
    release = history["source_manifest_sha256"]
    authority(transforms["source_manifest_sha256"] == release, "release manifest")
    authority(transforms["raw_member_sha256"] == history["member_sha256"], "edge member")
    authority(history["historical_attestation"]["cutoff"] == CUTOFF, "archive cutoff")
    history_id = unique(history["rows"], "occurrence_id")
    unique(history["rows"], "ordinal")
    eligible = {i for i, r in history_id.items() if r["eligible"] is True}
    transform_by_id = unique(transforms["rows"], "transform_id")
    producer_by_origin = unique(producers["source_snapshots"], "origin_transform")
    manifest_path = f"{FIRST}/manifest.jsonl"
    manifest = unique(records(source(SAMPLE, manifest_path), manifest_path), "occurrence_id")
    ledgers = {}
    for prefix in [FIRST, FRESH]:
        paths = [f"{prefix}/source-adjudications.json", f"{prefix}/scientific-ledger.jsonl"]
        adjudications = [unique(records(source(SAMPLE, p), p), "occurrence_id") for p in paths]
        authority(adjudications[0].keys() == adjudications[1].keys(), "source/science ID mismatch")
        ledgers[prefix] = set(adjudications[0])
    authority(ledgers[FIRST].isdisjoint(ledgers[FRESH]), "cohort overlap")
    assessed = ledgers[FIRST] | ledgers[FRESH]
    authority(
        assessed == transform_by_id.keys() and assessed <= manifest.keys(),
        "prior 100 transform ID agreement",
    )
    remaining = manifest.keys() - assessed
    cohort = json.loads(source(ROUND, "artifacts/edge-calibration-20261115/cohort.json"))["cases"]
    unique(cohort, "case_id")
    unique(cohort, "occurrence_id")
    reviewers = ["reviewer-a", "reviewer-b"]
    paths = git("ls-tree", "-r", "--name-only", ROUND, "--", PACKETS).decode().splitlines()
    files = {
        p
        for p in paths
        if re.fullmatch(PACKETS + r"/reviewer-[ab]-(?:first|fresh)-[0-9]+\.json", p)
    }
    expected = {f"{PACKETS}/{r}-{c['case_id']}.json" for c in cohort for r in reviewers}
    authority(files == expected, "round02 submitted packet roster")
    cases = [next(c for c in cohort if c["case_id"] == "first-01")] if phase == "canary" else cohort
    result = []
    for case in cases:
        key, oid = case["case_id"], case["occurrence_id"]
        m, t = manifest[oid], transform_by_id[oid]
        authority(oid in ledgers[FIRST if key.startswith("first-") else FRESH], "sample membership")
        comparison = transform_comparison(m, t)
        submissions = []
        for reviewer in reviewers:
            data = git("show", f"{ROUND}:{PACKETS}/{reviewer}-{key}.json")
            submissions.append(submitted_assessment(data, reviewer, key, oid))
        result.append(
            {
                "case": key,
                "original_transform_id": oid,
                "submissions": submissions,
                **comparison,
                "producer_snapshot": producer_by_origin[t["origin"]]["identity"],
                "exact_id_overlap_600": oid in history_id,
                "exact_id_overlap_475": oid in eligible,
                "origin": t["origin"],
                "transform_local_row": t["transform_number"],
                "sampling_global_row": t["global_number"],
            }
        )
    return {
        "phase": phase,
        "sample_commit": SAMPLE,
        "round_commit": ROUND,
        "round_committed_at": committed,
        "proposed_cutoff": CUTOFF,
        "sample_source_pins": GIT_PINS,
        "private_pins": PRIVATE_PINS,
        "release_manifest_sha256": release,
        "edge_member_sha256": history["member_sha256"],
        "sample_manifest_ids": len(manifest),
        "distinct_individual_source_and_science_ids": len(assessed),
        "sample_by_ledger": {k: len(v) for k, v in ledgers.items()},
        "manifest_without_individual_ledger": len(remaining),
        "previously_verified_original_ids": len(history_id),
        "previously_verified_eligible_ids": len(eligible),
        "reviewed_packets_replayed": sum(len(r["submissions"]) for r in result),
        "authored_axes_replayed": sum(s["authored_axes"] for r in result for s in r["submissions"]),
        "distinct_round_assessed_transform_ids": len(result),
        "cases": result,
        "same_triple_release_classes": dict(Counter(r["same_triple_class"] for r in result)),
        "producer_snapshot_classes": dict(Counter(r["producer_snapshot"] for r in result)),
        "new_eligible_release_assessments": 0,
        "formal_partition_frozen": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["canary", "full"], required=True)
    parser.add_argument("--private-inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = run(args.phase, args.private_inputs)
    raw = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
    with os.fdopen(
        os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as handle:
        handle.write(raw)
    authority(args.output.read_bytes() == raw, "persisted receipt readback")
    print(sha(raw))
