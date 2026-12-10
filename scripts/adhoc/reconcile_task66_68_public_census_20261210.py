"""Join two public M5 cohorts to the September release and the 191-original census.

December 10, 2026. Inputs are the frozen evidence root, release and four returned
public documents. Output is a private, additive identity ledger. Paths mentioned
inside M5's documents are historical metadata and are never opened.
"""

import argparse
import json
import os
import stat
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from check_pending_native_original_ids_20261210 import identities
from compare_public_census_projection_20261210 import PREDECESSOR
from verify_native_local_assessment_delta_20261210 import publish

PRIOR = ("native-local-unreconciled-finals-20261210/authorship-task65-five-446.json",
         "6bd35c5464533a9476bb0da8bc68a1d3c597133c962096c5b153b7b88a3988d7")
INDEX = ("authored-task65-citations-191-20261210/final-724/index-191.json",
         "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de")
PILOTS = (295154, 5924051)
SHAPES = (5924139, 5924298, 5924353, 5924416, 5924494, 5924563, 5924638, 5956852)
COHORTS = (
    ("CENSUS-TASK66-AND-TASK67-PILOT", PILOTS,
     "68bb0568d0fb227ce73edb524dfbb4f989e5ebbf18929303b9849ce115dd6524",
     "ecddbfdce4e080f754d7de4994a04a8d6b61d51c3b8774741c6b2667cfabd1f9"),
    ("CENSUS-TASK68-EIGHT", SHAPES,
     "10e068826150de7b7e8a2538a131cb2d92ff87548ec48ad52240a589b14518f0",
     "31576e3d54ebbcc05a047cb8384ad90b961e75802f16b95aec0ff46138fb18b4"),
)


def public_rows(source_dir, full):
    rows = {}
    cohorts = COHORTS if full else COHORTS[:1]
    for name, expected, projection_sha, receipt_sha in cohorts:
        path = source_dir / f"{name}-PUBLIC-PROJECTION-01.json"
        raw = core.pinned(path, projection_sha)
        projection = json.loads(raw)
        receipt = json.loads(core.pinned(source_dir / f"{name}-PUBLIC-READBACK-01.json", receipt_sha))
        cases = projection["cases"] if full else projection["cases"][:1]
        selected = expected if full else expected[:1]
        core.require(tuple(row["release_ordinal"] for row in cases) == selected, "Wrong cohort")
        if expected == PILOTS:
            binding = receipt["checked_records"]["public_projection"]
            core.require(receipt["status"] == "PASS_PUBLIC_METADATA_CORRESPONDENCE_ONLY"
                         and binding["measured_bytes"] == len(raw), "Pilot readback differs")
            witnesses = receipt["rows"] if full else receipt["rows"][:1]
            for row, witness in zip(cases, witnesses, strict=True):
                for key, field in (("release_ordinal", "release_ordinal"),
                                   ("assessment_sha256", "historical_assessment_pin"),
                                   ("native_final_sha256", "historical_native_final_pin"),
                                   ("independent_report_sha256", "historical_independent_report_pin"),
                                   ("native_completion_utc", "native_completion_utc_as_publicly_recorded"),
                                   ("outer_status", "outer_status_as_attributed_to_root")):
                    core.require(row[key] == witness[field], f"Pilot {key} differs")
        else:
            binding = receipt["projection"]
            core.require(receipt["disposition"] == "PASS_WITH_EXPLICIT_PUBLIC_METADATA_LIMITS"
                         and binding["bytes"] == len(raw)
                         and tuple(receipt["exact_release_ordinals"]) == expected
                         and receipt["checks"]["sixteen_historical_assessment_native_final_hash_tokens_match_public_source"] is True
                         and receipt["source"]["sha256"] == projection["source_index"]["sha256"],
                         "Shape readback differs")
            observed = receipt["native_terminal_tokens_from_public_source"]
            core.require(observed == {str(r["release_ordinal"]): r["native_completion_utc"]
                                      for r in cases}, "Shape terminal times differ")
        core.require(binding["sha256"] == projection_sha and Path(binding["path"]).name == path.name,
                     "Independent receipt binds a different projection")
        for row in cases:
            rows[row["release_ordinal"]] = {**row, "projection_sha256": projection_sha,
                                            "public_readback_sha256": receipt_sha}
    return rows


def join(physical, metadata, baseline):
    earlier_ids = {row["occurrence_id"] for row in baseline}
    earlier_ordinals = {row["ordinal"] for row in baseline}
    merged = []
    for row in physical:
        n = row["ordinal"]
        core.require(row["eligible"] and not row["already_observed"] and not row["historical_overlap"]
                     and not row["frozen_overlap"] and n not in earlier_ordinals
                     and row["occurrence_id"] not in earlier_ids, "Ineligible or overlapping original")
        case = metadata[n]
        core.require(case["release_ordinal"] == n and case["outer_status"] == "EXIT_0",
                     "Different original or outer disposition")
        merged.append({**row, **case})
    return merged


def reconcile(root, release, source_dir, full):
    prior = json.loads(core.pinned(root / PRIOR[0], PRIOR[1]))
    index = json.loads(core.pinned(root / INDEX[0], INDEX[1]))
    previous = prior["observed_authored_across_hosts"]
    core.require(index["census_sha256"] == PRIOR[1] and index["total"] == previous
                 and len(index["rows"]) == previous
                 and len({r["ordinal"] for r in index["rows"]}) == previous
                 and len({r["occurrence_id"] for r in index["rows"]}) == previous, "Wrong census index")
    metadata = public_rows(source_dir, full)
    selected = sorted(metadata)
    physical = identities(root, release, root / PREDECESSOR[0], PREDECESSOR[1], selected)
    core.require([row["ordinal"] for row in physical["rows"]] == selected, "Incomplete release join")
    added = join(physical["rows"], metadata, index["rows"])
    return {
        "format": "edgemech-public-authored-census-delta/v1", "previous_census_sha256": PRIOR[1],
        "previous_complete_index_sha256": INDEX[1], "release_manifest_sha256": core.MANIFEST,
        "release_edge_member_sha256": core.MEMBER_SHA, "scope_sha256": core.SCOPE,
        "new_publicly_attested_originals": len(added), "added_rows": added,
        "observed_authored_across_hosts": previous + len(added),
        "observed_authored_or_historical_across_hosts": prior["observed_authored_or_historical_across_hosts"] + len(added),
        "verified_six_axis": prior["verified_six_axis"], "new_versioned_six_axis": 0,
        "private_assessor_files_reopened": 0, "new_formal_credit": 0,
        "new_calibration_credit": 0, "new_production_credit": 0,
    }


def read_pilot(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        core.require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
                     and info.st_uid == os.getuid(), "Expected a private regular pilot")
        data = stream.read()
        core.require(core.sha(data) == "b61c6b51d262e0d8c3c7e2c137204e7d8855bf62891414d8c52ecc21f0413697",
                     "Saved pilot differs")
        final = path.lstat()
        core.require(os.path.samestat(info, final) and final.st_mode == info.st_mode
                     and final.st_uid == info.st_uid, "Pilot identity or access changed during readback")
    return json.loads(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "release", "source-dir", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    if args.verified_pilot:
        pilot = read_pilot(args.verified_pilot)
        result = reconcile(args.root, args.release, args.source_dir, full=True)
        core.require(result["added_rows"][0] == pilot["added_rows"][0], "Pilot row changed")
    else:
        result = reconcile(args.root, args.release, args.source_dir, full=False)
    print(publish(args.release.resolve(strict=True), args.out.absolute(), result))
