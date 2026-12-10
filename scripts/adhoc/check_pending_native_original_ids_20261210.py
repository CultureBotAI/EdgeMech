"""Check pending native ordinals against M1 release and census before counting them.

Inputs are literal September ordinals and an already verified cross-host comparison.
The output contains finite identity and membership metadata only, #649, 2026-12-10.
"""

import argparse
import json
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from compare_native_local_assessment_delta_20261210 import CUTOFF, held_identities
from kg_microbe_curation.identity import occurrence_id
from verified_native_table_20261210 import checked_value
from verify_native_local_assessment_delta_20261210 import publish


def identities(root, release, comparison, comparison_sha, originals):
    core.require(originals and all(type(n) is int and n > 0 for n in originals)
                 and len(set(originals)) == len(originals), "Originals must be distinct positive ordinals")
    previous = json.loads(core.pinned(comparison, comparison_sha))
    checked_value(previous["format"], "edgemech-cross-host-coverage-comparison/v1", "previous comparison")
    checked_value(previous["m1_cutoff_sha256"], CUTOFF[1], "M1 cutoff")
    prior, _ = held_identities(root)
    for r in previous["rows"]:
        identifier = r["occurrence_id"], r["row_sha256"]
        checked_value(prior.setdefault(r["ordinal"], identifier), identifier, "both retained original identities")
    checked_value(len(prior), previous["observed_authored_across_hosts"], "distinct prior identities")
    hist = core.historical_pairs(root)
    frozen = set(core.pinned(root / core.FROZEN, core.FROZEN_SHA).decode().splitlines())
    checked_value(len(frozen), 10, "frozen set")
    scope_root = root / "selected-review-scope-v1"
    scope = json.loads(core.pinned(scope_root / "selected-scope-manifest.json", core.SCOPE))
    release_info = json.loads(core.pinned(release / "manifest.json", core.MANIFEST))["members"][core.MEMBER]
    checked_value((scope["release_manifest_sha256"], scope["edge_member_sha256"], scope["occurrences"]),
                  (core.MANIFEST, core.MEMBER_SHA, release_info["rows"]), "scope")
    checked_value(release_info["sha256"], core.MEMBER_SHA, "physical source")
    selected = core.physical_rows(release / core.MEMBER, set(originals), core.MEMBER_SHA, release_info["rows"])
    rows = []
    for n, digest in sorted(selected.items()):
        oid = occurrence_id(manifest_sha256=core.MANIFEST, member=core.MEMBER, member_sha256=core.MEMBER_SHA,
                            row_number=n, row_sha256=digest)
        if n in prior:
            checked_value(prior[n], (oid, digest), "prior identity")
        if n in hist:
            checked_value(hist[n], oid, "historical identity")
        rows.append({"ordinal": n, "occurrence_id": oid, "row_sha256": digest,
                     "eligible": core.eligible(scope_root, scope, n), "already_observed": n in prior,
                     "historical_overlap": n in hist, "frozen_overlap": oid in frozen})
    return {"comparison_sha256": comparison_sha, "verified_originals_before": len(prior),
            "additional_assessments_verified": 0, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "comparison", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--comparison-sha256", required=True)
    parser.add_argument("--ordinal", action="append", required=True, type=int)
    args = parser.parse_args()
    result = identities(args.root, args.release, args.comparison, args.comparison_sha256, args.ordinal)
    print(publish(args.release.resolve(strict=True), args.out.absolute(), result))


if __name__ == "__main__":
    main()
