"""Measure September review coverage by released primary source, 2026-12-11.

Join the 202 documented authored originals, 488 historical originals and four
reported completions to physical graph rows, census shards and eligibility.
The full report identifies outstanding population by source for M5 selection.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from authored_source_coverage_20261210 import FILES, release_sources
from nonblind_six_axis_coverage_20261209 import (
    HISTORY,
    MANIFEST,
    MEMBER,
    MEMBER_SHA,
    SCOPE,
    historical_pairs,
    physical_rows,
    pinned,
    private_readback,
    require,
)
from reconcile_native_authored_coverage_20261210 import CENSUS, publish

COVERAGE = {
    "authored_201": (
        "authored-task66-68-citations-201-20261210-verified/index-201.json",
        "25f2166edb5e033eb2e6a18ad8117cb2bd2c7fc498864ace207acb6bfe6fb008",
    ),
    "authored_addendum": (
        "prego-mesocarp-census-202-20261211/ADDENDUM.json",
        "d4e2efaf937a7fd948e26bd1b93e9d3b27cbd8c58db57bd95e0ab8d3d3dfe041",
    ),
    "public_four": (
        "task67-four-public-correspondence-20261211/M1-READBACK.json",
        "07d659fe2480eaeae87ae6f6062d06c93b74092cfb28e4a7167cbd89abc874d8",
    ),
}
IDENTITY = ("ordinal", "occurrence_id", "row_sha256")
PILOT = 7526  # Has both authored and historical evidence.


def enrollment(root):
    docs = {name: json.loads(pinned(root / path, sha)) for name, (path, sha) in COVERAGE.items()}
    roster = {}
    for role, records in (
        ("authored", [*docs["authored_201"]["rows"], docs["authored_addendum"]["added_original"]]),
        ("reported_only", docs["public_four"]["rows"]),
    ):
        for record in records:
            n = record["ordinal"]
            require(n not in roster, "Duplicate or overlapping current/public ordinal")
            roster[n] = {key: record[key] for key in IDENTITY}
            roster[n]["role"] = role
    for n, oid in historical_pairs(root).items():
        if n in roster:
            row = roster[n]
            require(
                row["role"] == "authored" and row["occurrence_id"] == oid,
                "Historical identity disagrees with enrollment",
            )
            row["role"] = "authored_and_historical"
        else:
            roster[n] = {"ordinal": n, "occurrence_id": oid, "role": "historical_only"}
    require(
        Counter(row["role"] for row in roster.values())
        == {
            "authored": 201,
            "authored_and_historical": 1,
            "historical_only": 487,
            "reported_only": 4,
        },
        "Coverage cutoffs or overlaps differ",
    )
    return roster


def source_counts(rows, denominators):
    counts = Counter((row["primary_knowledge_source"], row["role"]) for row in rows)
    require(all(source in denominators for source, _ in counts), "Unenrolled source label")
    result = {}
    for source, eligible in sorted(denominators.items()):
        overlap = counts[source, "authored_and_historical"]
        authored = counts[source, "authored"] + overlap
        historical = counts[source, "historical_only"] + overlap
        reported = counts[source, "reported_only"]
        distinct = authored + historical - overlap + reported
        require(0 <= distinct <= eligible, "Population smaller than its enrolled originals")
        result[source] = {
            "eligible": eligible,
            "authored": authored,
            "historical": historical,
            "authored_and_historical": overlap,
            "public_report_only": reported,
            "documented_or_reported": distinct,
            "outside_documented_or_reported": eligible - distinct,
        }
    return result


def measure(root, release, census, all_rows):
    roster = enrollment(root)
    selected = roster if all_rows else {PILOT: roster[PILOT]}
    manifest = json.loads(pinned(release / "manifest.json", MANIFEST))
    member = manifest["members"][MEMBER]
    require(member["sha256"] == MEMBER_SHA, "Unexpected physical edge member")
    digests = physical_rows(release / MEMBER, set(selected), MEMBER_SHA, member["rows"])
    require(digests.keys() == selected.keys(), "Missing physical rows")
    for n, r in selected.items():
        require(r.setdefault("row_sha256", digests[n]) == digests[n], "Physical row digest differs")
    rows, denominators, _ = release_sources(root, census, selected)
    for row in rows:
        require(
            row["historical_overlap"]
            == (row["role"] in {"authored_and_historical", "historical_only"}),
            "Census historical identity differs",
        )
    report = {
        "format": "edgemech-review-coverage-by-released-source/v1",
        "phase": "full" if all_rows else "pilot",
        "rows": rows,
        "inputs": {
            "coverage": COVERAGE,
            "history": HISTORY,
            "denominators": FILES["denominators"],
            "manifest": MANIFEST,
            "member": MEMBER_SHA,
            "census": CENSUS,
            "scope": SCOPE,
        },
        "scientific_assessments_added": 0,
    }
    if all_rows:
        sources = source_counts(rows, denominators)
        report["sources"] = sources
        report["totals"] = {
            k: sum(s[k] for s in sources.values()) for k in next(iter(sources.values()))
        }
        require(report["totals"]["documented_or_reported"] == len(rows), "Incomplete source tally")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "release", "census", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    phases = parser.add_mutually_exclusive_group(required=True)
    phases.add_argument("--pilot", action="store_true")
    phases.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    pilot = measure(args.root, args.release, args.census, False)
    if args.pilot:
        publish(args.out, pilot)
    else:
        private_readback(
            args.verified_pilot, (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode()
        )
        full = measure(args.root, args.release, args.census, True)
        require(
            [row for row in full["rows"] if row["ordinal"] == PILOT] == pilot["rows"],
            "Full run failed to reproduce pilot",
        )
        publish(args.out, full)


if __name__ == "__main__":
    main()
