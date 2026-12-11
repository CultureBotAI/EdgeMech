"""Extend the frozen September BacDive DOI ledger with one verified citation family.

Inputs are a pinned predecessor, family verification and its grouped occurrence lookup.
Write one DOI pilot or a private successor for the entire frozen roster. December 11, 2026.
"""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, packed, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import ROSTER, candidates, lines, read
from verify_bacdive_med_completeness_20261210 import require


def family_sets(root, lookup, verification):
    direct, common, possible = set(), set(), set()
    count = 0
    for group in lines(root, (lookup, verification["lookup_sha256"])):
        for occurrence in group["originals"]:
            one, shared, any_parent = candidates(occurrence)
            direct.update(one)
            common.update(shared)
            possible.update(any_parent)
            count += 1
    require(count == verification["counts"]["originals"], "Family occurrence count differs")
    return {"direct": direct, "common": common, "possible": possible}


def check_new_family(previous, predicate):
    legacy_column = None
    if predicate.startswith("METPO:"):
        legacy_column = "family_" + predicate.removeprefix("METPO:") + "_roles"
    already_applied = predicate in previous.get("family_successor_receipts", {})
    for row in previous["rows"]:
        if legacy_column in row or predicate in row.get("field_family_roles", {}):
            already_applied = True
            break
    require(not already_applied, "Family already applied to this ledger")


def check_deltas(previous_rows, qualified, possible, coverage):
    old_qualified = {r["doi"] for r in previous_rows if r["strongest_field_status"] == "qualified"}
    old_possible = {r["doi"] for r in previous_rows if r["strongest_field_status"] != "unmapped"}
    require(old_qualified <= qualified and old_possible <= possible, "Prior field coverage lost")
    expected = {
        "qualified_added": qualified - old_qualified,
        "possible_added": possible - old_possible,
        "promoted": qualified & (old_possible - old_qualified),
    }
    for name, delta in expected.items():
        require(sorted(delta) == sorted(coverage[name]), f"Predecessor disagrees on {name}")


def apply_family(row, predicate, family):
    doi = row["doi"]
    roles = [role for role, keys in family.items() if doi in keys]
    if not roles:
        return row
    require(row["source_availability"] != "dataset_registration", "Unexpected field link to dataset")
    status = row["field_map_status"]
    if doi in family["direct"] or doi in family["common"]:
        status = "qualified"
    elif status == "unmapped":
        status = "alternative_only"
    return {
        **row,
        "field_family_roles": {**row.get("field_family_roles", {}), predicate: roles},
        "field_map_status": status,
        "strongest_field_status": "qualified" if row["case_direct_ordinals"] else status,
        "partition": "mapped_or_case_linked",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--previous", nargs=2, metavar=("PATH", "SHA256"), required=True)
    parser.add_argument("--verification", nargs=2, metavar=("PATH", "SHA256"), required=True)
    parser.add_argument("--lookup", required=True)
    parser.add_argument("--pilot-doi", required=True)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    previous = json.loads(gzip.decompress(read(args.root, args.previous)))
    verification = json.loads(read(args.root, args.verification))
    predicate = verification["predicate"]
    sources = previous.get("family_successor_receipts", {})
    check_new_family(previous, predicate)
    family = family_sets(args.root, args.lookup, verification)
    by_doi = {row["doi"]: row for row in previous["rows"]}
    roster = gzip.decompress(read(args.root, ROSTER)).decode().splitlines()
    require(len(roster) == len(previous["rows"]) == len(by_doi) == 84671
            and list(by_doi) == roster and family["possible"] <= by_doi.keys(),
            "Different frozen literal DOI roster")
    require(args.pilot_doi in family["possible"], "Select a real family DOI for the pilot")
    inputs = {"previous": args.previous[1], "verification": args.verification[1],
              "lookup": verification["lookup_sha256"], "roster": ROSTER[1]}
    pilot = {"inputs": inputs, "predicate": predicate,
             "before": by_doi[args.pilot_doi],
             "after": apply_family(by_doi[args.pilot_doi], predicate, family)}
    if args.pilot:
        publish(args.out, encode(pilot), allow_identical=True)
        return
    require(protected(args.verified_pilot) == encode(pilot), "Saved DOI pilot differs")
    rows = [apply_family(row, predicate, family) for row in previous["rows"]]
    require(rows[roster.index(args.pilot_doi)] == pilot["after"], "Full result differs from pilot")
    partitions = {}
    typed = Counter()
    mapped_mentions = Counter()
    qualified, possible = set(), set()
    changed = []
    for old, row in zip(previous["rows"], rows, strict=True):
        mentions = row["typed_mentions"]
        typed.update(mentions)
        group = partitions.setdefault(row["partition"], Counter())
        group.update({"keys": 1, "raw_mentions": sum(mentions.values())})
        status = row["strongest_field_status"]
        if status != "unmapped":
            possible.add(row["doi"])
            mapped_mentions.update(mentions)
        if status == "qualified":
            qualified.add(row["doi"])
        if status != old["strongest_field_status"]:
            changed.append({"doi": row["doi"], "before": old["strongest_field_status"], "after": status})
    coverage = verification["coverage"]
    check_deltas(previous["rows"], qualified, possible, coverage)
    raw = coverage["raw_positions"]["combined_possible"]
    require(qualified == set(coverage["union_qualified"]) and possible == set(coverage["union_possible"]),
            "Reconstructed key sets differ from independent family verification")
    require(typed == previous["raw_mention_counts"] and sum(typed.values()) == 231355
            and mapped_mentions == raw["by_role"], "Typed mention totals differ")
    result = {"inputs": inputs, "literal_keys": len(rows), "raw_mention_counts": typed,
              "direct_bindings": previous["direct_bindings"], "source_availability": previous["source_availability"],
              "authored_originals": previous["authored_originals"], "physical_census": previous["physical_census"],
              "family_successor_receipts": {**sources, predicate: args.verification[1]},
              "partition": partitions, "qualified_keys": len(qualified), "possible_keys": len(possible),
              "changed_attribution": changed, "mapped_typed_mentions": mapped_mentions, "pilot": pilot,
              "rows": rows, "new_assessments": 0}
    publish(args.out, packed(encode(result), 6), allow_identical=True)


if __name__ == "__main__":
    main()
