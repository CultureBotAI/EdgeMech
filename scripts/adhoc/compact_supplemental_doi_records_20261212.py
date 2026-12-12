"""Cover the remaining native DOI keys with BacDive records, EdgeMech #321, 2026-12-12.

Inputs are a sealed candidate CSV and the previous per-key planning CSV (both gzip).
Output is a reproducible JSON record selection, its per-key witnesses and bounds.
The units are source records, irrespective of who has read or reviewed an article.
"""

import argparse
import csv
import gzip
import io
from collections import defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once

ROUTE_COLUMNS = (
    "scope", "doi", "bacdive_id", "route", "record_witness_ordinal",
    "record_witness_occurrence_id", "record_witness_row_sha256",
)
SCOPES = ("all_literal", "excluding_straininfo")


def csv_rows(path, pin, columns):
    raw = path.read_bytes()
    if digest(raw) != pin:
        raise ValueError(f"Input checksum mismatch for {path}")
    reader = csv.reader(io.StringIO(gzip.decompress(raw).decode("utf-8"), newline=""))
    if tuple(next(reader, ())) != columns:
        raise ValueError(f"Unexpected CSV columns in {path}")
    for row in reader:
        if len(row) != len(columns):
            raise ValueError(f"Wrong number of fields in {path} on CSV line {reader.line_num}")
        yield row


def load_memberships(candidates, candidate_pin, routes, route_pin):
    selected = {scope: {} for scope in SCOPES}
    already_used = {scope: set() for scope in SCOPES}
    seen = set()
    for scope, doi, raw_record, route, *_ in csv_rows(routes, route_pin, ROUTE_COLUMNS):
        record = int(raw_record)
        if scope not in selected or not doi or record < 1 or (scope, doi) in seen:
            raise ValueError("Invalid or repeated DOI in prior routes")
        seen.add((scope, doi))
        if route == "supplemental_record":
            selected[scope][doi] = record
        elif route in {"required_record", "in_census"}:
            already_used[scope].add(record)
        else:
            raise ValueError(f"Unknown route: {route}")

    memberships = {scope: defaultdict(set) for scope in SCOPES}
    for scope, doi, raw_record in csv_rows(candidates, candidate_pin, ("scope", "doi", "bacdive_id")):
        record = int(raw_record)
        if scope not in memberships or doi not in selected[scope] or record < 1:
            raise ValueError("Candidate outside the residual DOI set")
        if record in already_used[scope] or record in memberships[scope][doi]:
            raise ValueError("Already reached or duplicate candidate")
        memberships[scope][doi].add(record)
    if {scope for scope, _ in seen} != set(SCOPES):
        raise ValueError("Prior route table must include both named scopes")
    for scope, prior in selected.items():
        for doi, record in prior.items():
            if record not in memberships[scope].get(doi, ()):
                raise ValueError("Prior witness missing from candidates")
    return memberships, selected


def by_record(members):
    result = defaultdict(set)
    for doi, records in members.items():
        for record in records:
            result[record].add(doi)
    return result


def reduce_members(members):
    """Replace subset records with a superset, then take genuinely forced witnesses."""
    rounds = []
    forced = set()
    while members:
        keys_by_record = by_record(members)
        removed = {}
        for record, keys in keys_by_record.items():
            rare = min(keys, key=lambda doi: (len(members[doi]), doi))
            possible = (r for r in members[rare] if keys <= keys_by_record[r])
            keep = min(possible, key=lambda r: (-len(keys_by_record[r]), r))
            if record != keep:
                removed[record] = keep
        reduced = {doi: records.difference(removed) for doi, records in members.items()}
        singleton = {doi: next(iter(rs)) for doi, rs in reduced.items() if len(rs) == 1}
        if not removed and not singleton:
            break
        chosen = set(singleton.values())
        forced.update(chosen)
        rounds.append({"replacement": removed, "single_choice": singleton})
        members = {doi: rs for doi, rs in reduced.items() if chosen.isdisjoint(rs)}
    return forced, members, rounds


def components(members):
    keys_by_record = by_record(members)
    unseen = set(members)
    while unseen:
        frontier = {min(unseen)}
        keys = set()
        records = set()
        while frontier:
            keys.update(frontier)
            new_records = set().union(*(members[k] for k in frontier)) - records
            records.update(new_records)
            frontier = set().union(*(keys_by_record[r] for r in new_records)) - keys
        unseen -= keys
        yield {k: members[k] for k in keys}


def pack_keys(members):
    """Distinct keys in the returned list require pairwise disjoint record sets."""
    keys_by_record = by_record(members)
    conflicts = {k: set().union(*(keys_by_record[r] for r in rs)) for k, rs in members.items()}
    uncovered = set(members)
    packed = []
    while uncovered:
        key = min(uncovered, key=lambda k: (len(conflicts[k] & uncovered), k))
        packed.append(key)
        uncovered -= conflicts[key]
    return packed


def solve_component(members, state_limit):
    frozen = by_record(members)
    keys = set(members)
    best = set()
    while keys:
        r = min(frozen, key=lambda r: (-len(frozen[r] & keys), r))
        best.add(r)
        keys -= frozen[r]
    packed = pack_keys(members)
    lower = len(packed)
    visited = 0
    exhausted = True
    # Branch on every candidate for one uncovered key. More than 60 residual
    # keys may have substantial search trees; the feasible cover still applies.
    if len(best) > lower and len(members) <= 60:
        stack = [(set(members), frozenset())]
        while stack and len(best) > lower:
            if visited >= state_limit:
                exhausted = False
                break
            uncovered, used = stack.pop()
            visited += 1
            if not uncovered:
                if len(used) < len(best):
                    best = set(used)
                continue
            if len(used) + max(1, len(uncovered.intersection(packed))) >= len(best):
                continue
            k = min(uncovered, key=lambda k: (len(members[k]), k))
            choices = sorted(members[k], key=lambda r: (-len(frozen[r] & uncovered), r))
            stack.extend((uncovered - frozen[r], used | {r}) for r in reversed(choices))
    else:
        exhausted = len(best) == lower
    exact = exhausted or len(best) == lower
    return best, {
        "keys": sorted(members), "disjoint_keys": packed, "records": sorted(best),
        "lower_bound": len(best) if exact else lower, "exact": exact, "visited": visited,
    }


def make_plan(members, prior, state_limit):
    chosen, remaining, rounds = reduce_members(members)
    lower = len(chosen)
    parts = []
    for block in components(remaining):
        selected, evidence = solve_component(block, state_limit)
        lower += evidence["lower_bound"]
        chosen.update(selected)
        parts.append(evidence)
    previous = set(prior.values())
    if len(previous) < len(chosen):
        chosen = previous
    assignments = {doi: min(chosen & rs) for doi, rs in sorted(members.items())}
    used = set(assignments.values())
    if lower > len(used):
        raise ValueError("Lower bound exceeds the constructive witness count")
    return {
        "keys": len(members), "prior_records": len(previous), "records": sorted(used),
        "record_for_key": assignments, "lower_bound": lower, "upper_bound": len(used),
        "optimal": lower == len(used), "reductions": rounds, "components": parts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("candidates", type=Path)
    parser.add_argument("candidate_sha256")
    parser.add_argument("routes", type=Path)
    parser.add_argument("route_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot-key", required=True)
    parser.add_argument("--max-states", type=int, default=100_000)
    args = parser.parse_args()
    if args.max_states < 0:
        parser.error("--max-states must be nonnegative")
    members, previous = load_memberships(
        args.candidates, args.candidate_sha256, args.routes, args.route_sha256,
    )
    k = args.pilot_key
    inputs = {"candidates": args.candidate_sha256, "routes": args.route_sha256}
    if k not in previous["all_literal"]:
        parser.error("pilot key must have a supplemental record in the all-literal scope")
    control = make_plan(
        {k: members["all_literal"][k]}, {k: previous["all_literal"][k]}, args.max_states,
    )
    pilot = encoded({"inputs": inputs, "scope": "all_literal", "pilot": control})
    if args.phase == "pilot":
        save_once(args.output / "pilot.json", pilot)
        return
    if (args.output / "pilot.json").read_bytes() != pilot:
        raise ValueError("Persisted one-key witness differs")
    result = {scope: make_plan(members[scope], previous[scope], args.max_states) for scope in SCOPES}
    save_once(args.output / "plan.json", encoded({
        "inputs": inputs, "pilot_sha256": digest(pilot), "max_states_per_component": args.max_states,
        "scopes": result,
    }))


if __name__ == "__main__":
    main()
