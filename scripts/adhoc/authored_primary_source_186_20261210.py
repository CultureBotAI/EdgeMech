"""Count the #708 authored September occurrences by their released primary source.

Inputs are four pinned coverage inventories, the September census and #335
eligible denominators. Outputs are private row identities and aggregate source
counts for one canary or the 186-original cutoff. December 10, 2026.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from authored_source_coverage_20261210 import FILES, count_sources, release_sources
from nonblind_six_axis_coverage_20261209 import MANIFEST, MEMBER_SHA, SCOPE, pinned, require
from reconcile_native_authored_coverage_20261210 import CENSUS, publish

INPUTS = {
    "earlier": (
        "authored-source-coverage-20261210/full.json",
        "084d9eb552ad4f882ca082b8b05233571b690ee73cf4b5e4f9afd30c2095e8ce",
    ),
    "m1": (
        "m5-native-task50-51-roster-20261210/pilot-frozen.json",
        "1f8c92f7e5599755fc4b77533b7eae8f6851cb372acb5e506fe4397c376a38f7",
    ),
    "native": (
        "native-local-task52-check-20261210/compare-task52-three-706.json",
        "0866717e31c954b95cade1b53c56ff9c3784d3c3204ee67ca9b73715f7bcbcb4",
    ),
    "public": (
        "native-local-unreconciled-finals-20261210/authorship-nineteen-verified-443.json",
        "6150a833a4f8bab66f0f4e5ed202740bebb87eb08a373e4645cb8d050aa146a3",
    ),
}
TIERS = ("verified_six_axis", "earlier_additional_authored", "public_historical_correspondence")


def enrolled(root):
    claims = {
        role: json.loads(pinned(root / path, digest)) for role, (path, digest) in INPUTS.items()
    }
    rows = {}

    def retain(record, tier, *, repeat_allowed=False):
        n = record["ordinal"]
        row = {k: record[k] for k in ("ordinal", "occurrence_id", "row_sha256")}
        row["tier"] = tier
        require(
            n not in rows or (repeat_allowed and rows[n] == row), "Conflicting or repeated original"
        )
        rows[n] = row

    for r in claims["earlier"]["rows"]:
        tier = TIERS[0] if r["tier"] in {"versioned_common", "versioned_verbatim"} else TIERS[1]
        retain(r, tier)
    require(len(rows) == claims["earlier"]["selected_authored"] == 85, "Different #554 baseline")

    for r in claims["m1"]["rows"]:
        require(
            r["versions"] and len(r["versions"][-1]["categories"]) == 6, "Missing six-axis version"
        )
        retain(r, TIERS[0], repeat_allowed=True)
    require(
        len(rows) == claims["m1"]["summary"]["distinct_current_authored"] == 154,
        "Different M1 baseline",
    )
    for r in claims["native"]["rows"]:
        require(
            r["already_m1_authored"] is False and r["artifact_status"] == "PASS",
            "Different native-only case",
        )
        retain(r, TIERS[0])
    require(
        len(rows) == claims["native"]["observed_authored_across_hosts"] == 167,
        "Different native cutoff",
    )
    for r in claims["public"]["rows"]:
        require(
            r["already_observed"] is False and r["artifact_status"] == "PASS",
            "Different public case",
        )
        retain(r, TIERS[2])
    require(
        len(rows)
        == len({r["occurrence_id"] for r in rows.values()})
        == claims["public"]["observed_authored_across_hosts"]
        == 186,
        "Different #708 cutoff",
    )
    require(
        Counter(r["tier"] for r in rows.values()) == dict(zip(TIERS, (155, 12, 19), strict=True)),
        "Different authorship evidence tiers",
    )
    return rows


def measure(root, census, ordinal):
    cohort = enrolled(root)
    require(ordinal is None or ordinal in cohort, "Original outside the #708 cohort")
    selected = cohort if ordinal is None else {ordinal: cohort[ordinal]}
    rows, denominators, previous_historical = release_sources(root, census, selected)
    by_source = count_sources(rows, denominators, TIERS)
    eligible = {s: counts for s, counts in by_source.items() if counts["eligible"] > 0}
    require(
        len(eligible) == 18
        and sum(c["authored_in_selection"] for c in eligible.values()) == len(rows),
        "Eligible source groups do not span the selected originals",
    )
    unrepresented = [s for s in eligible if eligible[s]["authored_in_selection"] == 0]
    return {
        "format": "edgemech-authored-primary-source-186/v1",
        "phase": "full" if ordinal is None else "single",
        "field": "primary_knowledge_source",
        "enrolled": len(cohort),
        "selected": len(rows),
        "eligible": sum(denominators.values()),
        "eligible_source_group_count": len(eligible),
        "unrepresented_source_groups_in_selection": sorted(unrepresented),
        "eligible_in_unrepresented_source_groups": sum(denominators[s] for s in unrepresented),
        "sources": by_source,
        "pre_cutoff_historical_population": previous_historical,
        "selected_with_historical_overlap": sum(r["historical_overlap"] for r in rows),
        "authority": {
            "coverage": INPUTS,
            "eligible_denominators": FILES["denominators"],
            "release": MANIFEST,
            "member": MEMBER_SHA,
            "census": CENSUS,
            "scope": SCOPE,
        },
        "rows": rows,
        "new_scientific_credit": 0,
        "new_calibration_credit": 0,
        "new_production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "census", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--ordinal", type=int, help="Select one original for the single-case check")
    args = parser.parse_args()
    publish(args.out, measure(args.root, args.census, args.ordinal))
