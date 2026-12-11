"""Recheck the dated 724 original identities and source denominators for Task102 (2026-12-11).

Inputs are the frozen September census, selected scope, pinned 721 predecessor,
724 TSV and the three-case public owner return. Outputs contain source metadata only.
"""

import argparse
import json
from pathlib import Path

from authored_source_coverage_20261210 import FILES, release_sources
from nonblind_six_axis_coverage_20261209 import MEMBER_SHA, SCOPE, pinned, private_readback, require
from reconcile_native_authored_coverage_20261210 import CENSUS, publish
from review_coverage_by_source_20261211 import source_counts

OLD = ("task101-census-230-20261211/full-230.json",
       "5ea4da4de4ca01845dcf12d6059d710ca34ab30f41d368b8a8a4fe1c8ad45fc6")
NEW = ("task102-census-233-20261211/handoff/exact-724.tsv",
       "af434612d17724cd409bcaa54861661f964c3280d3aac0cc1aa49aa35e5a7294")
OWNER = ("task102-census-233-20261211/handoff/PUBLIC-TASK102-RETURN.json",
         "b76fc0d4ed620c15d94fd38a12b4d1fd716ed87f1237cfa8ffbec458a80da8f7")
PILOT = 17609993


def run(root, census, full):
    roster = {}
    for line in pinned(root / NEW[0], NEW[1]).decode().splitlines():
        ordinal, occurrence_id, row_sha256, role = line.split("\t")
        n = int(ordinal)
        roster[n] = {"ordinal": n, "occurrence_id": occurrence_id, "row_sha256": row_sha256, "role": role}
    require(len(roster) == 724, "Different exact census")
    selected = roster if full else {PILOT: roster[PILOT]}
    rows, denominators, historical = release_sources(root, census, selected)
    previous = json.loads(pinned(root / OLD[0], OLD[1]))
    require(denominators == {s: d["eligible"] for s, d in previous["sources"].items()}
            and len(denominators) == 31, "Different source denominators")
    owner = json.loads(pinned(root / OWNER[0], OWNER[1]))
    cases = {r["ordinal"]: r for r in owner["cases"]}
    require(set(cases) == {PILOT, 14333718, 17207052}, "Unexpected Task102 case scope")
    old_rows = {row["ordinal"]: row for row in previous["rows"]}
    require(len(old_rows) == 721 and set(old_rows) == set(roster) - set(cases), "Different predecessor")
    for row in rows:
        n = row["ordinal"]
        require(row["historical_overlap"] == (row["role"] in {"historical_only", "authored_and_historical"}),
                "Historical membership disagrees with exact list")
        if n in old_rows:
            require(all(value == old_rows[n][key] for key, value in row.items()),
                    "Historical source or identity changed")
        else:
            public = cases[n]["identity"]
            require(row["role"] == "authored" and str(n) == public["row_number"]
                    and row["occurrence_id"] == public["occurrence_id"]
                    and row["row_sha256"] == public["row_sha256"] == public["physical_sha"],
                    "Public original differs from physical row")
    observed = [{**row, "access": cases[row["ordinal"]]["actual_assessor_reading_depth"]}
                for row in rows if row["ordinal"] in cases]
    result = {"inputs": {"previous": OLD[1], "exact": NEW[1], "public_owner": OWNER[1],
                         "denominators": FILES["denominators"][1], "census": CENSUS,
                         "edge_member": MEMBER_SHA, "selected_scope": SCOPE},
              "task102_rows": observed, "physical_rechecks": len(rows),
              "partitions_reopened": len({r["census_partition_sha256"] for r in rows})}
    if full:
        sources = source_counts(rows, denominators)
        totals = {k: sum(values[k] for values in sources.values()) for k in next(iter(sources.values()))}
        require(totals["authored"] == 233 and totals["historical"] == historical == 488
                and totals["authored_and_historical"] == 1 and totals["public_report_only"] == 4
                and totals["documented_or_reported"] == 724 and totals["eligible"] == 16044752,
                "Different dated source totals")
        result.update(sources=sources, totals=totals)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "census", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    pilot = run(args.root, args.census, False)
    if args.pilot:
        publish(args.out, pilot)
        return
    private_readback(args.verified_pilot, (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode())
    full = run(args.root, args.census, True)
    require([r for r in full["task102_rows"] if r["ordinal"] == PILOT] == pilot["task102_rows"],
            "Full join differs from saved pilot")
    publish(args.out, full)


if __name__ == "__main__":
    main()
