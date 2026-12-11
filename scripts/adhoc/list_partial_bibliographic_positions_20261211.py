"""List physical originals with partial DOI matches for the citation coverage audit, 2026-12-11.

Read pinned candidate maps, the physical publications roster, the previous per-DOI
report, and the outside-map supplement. Write private release-ordered JSON Lines
containing only physical keys, a DOI and the candidate and DOI-matched positions.
"""

import argparse
import hashlib
import json
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from compare_release_doi_field_candidates_20261211 import (
    classify,
    counts_by_doi,
    lines,
    physical_roster,
    sources,
)
from verify_bacdive_med_completeness_20261210 import checked_file, require

PARTIAL = "matched_some_alternative_positions"
OUTSIDE = "outside_physically_mapped_population"


def project(physical, row):
    """Copy only numeric source coordinates, retaining all alternatives."""
    positions = []
    matches = []
    doi = physical["doi"]
    for candidate in row["candidates"]:
        position = candidate["position"]
        require(
            isinstance(position, list) and position
            and all(v is None or (type(v) is int and v >= 0) for v in position),
            "Expected numeric source coordinates or a null component",
        )
        positions.append(position)
        if doi in candidate["doi"]:
            matches.append(position)
    require(len({tuple(p) for p in positions}) == len(positions), "Repeated source coordinate")
    require(0 < len(matches) < len(positions), "Expected a proper subset of candidate positions")
    return dict(ordinal=row["ordinal"], row_sha256=row["row_sha256"], doi=doi,
                candidate_positions=positions, doi_matched_positions=matches)


def collect(root, roster, pinned_maps, pilot_ordinal=None):
    selected = roster if pilot_ordinal is None else {pilot_ordinal: roster[pilot_ordinal]}
    predicates = {r["predicate"] for r in selected.values()}
    projected, statuses = {}, {}
    for predicate, source in sources(root).items():
        if predicate not in predicates:
            continue
        require(pinned_maps.get(source[0]) == source[1], "Field map differs from frozen comparison")
        for record in lines(root, source):
            for row in record["originals"]:
                n = row["ordinal"]
                if n not in selected:
                    continue
                physical = selected[n]
                require(type(n) is int and n not in statuses
                        and row["row_sha256"] == physical["row_sha256"]
                        and physical["predicate"] == predicate, "Physical identity or source differs")
                status = classify(record, row, physical["doi"])
                statuses[n] = status
                if status == PARTIAL:
                    projected[n] = project(physical, row)
    return projected, statuses


def check_population(roster, projected, statuses, outside_rows, expected):
    """Rebuild the entire frozen status fingerprint and the independent DOI marginals."""
    outside_count = expected["dispositions"][OUTSIDE]
    partial_count = expected["dispositions"][PARTIAL]
    require(type(outside_count) is int and len(outside_rows) == outside_count, "Outside cohort size differs")
    for row in outside_rows:
        n = row["ordinal"]
        require(type(n) is int and n in roster and n not in statuses
                and (row["row_sha256"], row["doi"]) == (roster[n]["row_sha256"], roster[n]["doi"]),
                "Outside cohort overlaps a map or has a different physical identity")
        statuses[n] = OUTSIDE
    for n in roster.keys() - statuses.keys():
        statuses[n] = "mapped_without_compared_field_table"
    fingerprint = hashlib.sha256()
    for n, row in sorted(roster.items()):
        fingerprint.update(encode([n, row["row_sha256"], row["doi"], statuses[n]]))
    require(fingerprint.hexdigest() == expected["row_disposition_sha256"], "Frozen ordinal statuses differ")
    require(encode(counts_by_doi(roster, statuses)) == encode(expected["dispositions_by_released_doi"]),
            "Per-DOI counts differ from frozen comparison")
    require(projected.keys() == {n for n, status in statuses.items() if status == PARTIAL}
            and type(partial_count) is int and len(projected) == partial_count, "Incomplete partial projection")


def run(args):
    report = json.loads(checked_file(args.by_work, args.by_work_sha256))
    roster, _, _ = physical_roster(args.root, report["roster_manifest_sha256"], False)
    pilot, _ = collect(args.root, roster, report["compared_map_pins"], args.pilot_ordinal)
    require(list(pilot) == [args.pilot_ordinal], "Single original is not a partial match")
    first = encode(pilot[args.pilot_ordinal])
    if args.pilot:
        return first
    require(protected(args.verified_pilot) == first, "Saved pilot differs")
    outside = json.loads(checked_file(args.outside, args.outside_sha256))
    projected, statuses = collect(args.root, roster, report["compared_map_pins"])
    check_population(roster, projected, statuses, outside["rows"], report)
    require(min(projected) == args.pilot_ordinal and encode(projected[args.pilot_ordinal]) == first,
            "The first release-ordered partial match differs from its control")
    return b"".join(encode(row) for _, row in sorted(projected.items()))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "by-work", "outside", "out"):
        cli.add_argument("--" + name, required=True, type=Path)
    for name in ("by-work-sha256", "outside-sha256"):
        cli.add_argument("--" + name, required=True)
    cli.add_argument("--pilot-ordinal", required=True, type=int)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    data = run(args)
    publish(args.out, data)
    require(protected(args.out) == data, "Private position list failed readback")


if __name__ == "__main__":
    main()
