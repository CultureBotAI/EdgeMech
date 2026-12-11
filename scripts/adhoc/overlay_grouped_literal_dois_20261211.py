"""Replay the 16 grouped DOI additions on the dated 84,671-key September ledger.

Inputs are the private #944 row ledger, grouped family index/lookups, DOI roster
and #881/#882/#898 residual metadata. Save a one-key control first, then its
compact keyed successor. December 11, 2026.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import ROSTER, candidates, lines, read
from extend_literal_doi_field_family_20261211 import apply_family, check_deltas
from verify_bacdive_med_completeness_20261210 import digest, require

PREVIOUS = (
    "bacdive-literal-field-2000003-20261211/reviewed/full.json.gz",
    "27771c5385d7e282272984538419a6b0f4db9e1eca96e873911bd214f9297d44",
)
GROUP = "bacdive-grouped-reference-routes-20261211/verified/"
GROUPED = (GROUP + "full.json", "05819e6d792a3ad1c71f62a45f3b3751e63b50d4041828aa56307318692a423c")
ADMIN = (
    "residual-doi-administrative-fields-20261211/verified/residual-full.json",
    "9686a9b77b5c36a83c8681d40371050a3f291fd8dfefe99117442fd6ce112317",
)
ROLES = (
    "bacdive-residual-63-field-roles-20261211/full.json",
    "bd9cd788ec9700e0537a831880599e96ef6ddfa898f072a31eedafd1c2ce9eb3",
)
ADDENDUM = (
    "bacdive-residual-63-field-roles-20261211/addendum-898/full-63.jsonl",
    "78a8eacc19b31be3c2cdade5e60fa7bf18340188ecd8b4ae0669d8a4fe7d02ce",
)
PILOT = "10.1038/nbt1354"
PILOT_SHA256 = "b9090799cc6b84513e658eb30ae45d3977e66579aa9d2fead337f119585608b6"


def family_additions(root, grouped, original_rows, keys):
    """Recover per-predicate source roles for these keys and one qualifying witness per key."""
    after = {key: original_rows[key] for key in keys}
    proofs = {}
    for predicate, family in grouped["families"].items():
        wanted = keys.intersection(family["possible"])
        if not wanted:
            continue
        roles = {name: set() for name in ("direct", "common", "possible")}
        source = (GROUP + predicate.split(":")[1] + ".jsonl.gz", family["lookup_sha256"])
        for group in lines(root, source):
            for row in group["originals"]:
                direct, common, possible = candidates(row)
                for role, membership in zip(roles, (direct, common, possible), strict=True):
                    roles[role].update(wanted & membership)
                for key in wanted.intersection(direct | common) - proofs.keys():
                    parents = []
                    for candidate in row["candidates"]:
                        items = sorted(
                            {
                                p
                                for binding in candidate["reference_bindings"]
                                for p in binding["candidate_items"]
                                if group["citation_items"][p]["role"] == "reference_doi"
                                and any(d[2] == key for d in group["citation_items"][p]["dois"])
                            }
                        )
                        require(
                            items, "Qualified source position lacks a numbered reference witness"
                        )
                        parents.append(
                            {"position": candidate["position"], "reference_items": items}
                        )
                    proofs[key] = {
                        **{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256")},
                        "predicate": predicate,
                        "lookup": source,
                        "positions": parents,
                    }
        require(
            roles["possible"] == wanted
            and roles["direct"] | roles["common"] == wanted.intersection(family["qualified"]),
            "Per-key family roles disagree",
        )
        for key in wanted:
            after[key] = apply_family(after[key], predicate, roles)
    require(
        set(proofs) == keys
        and all(
            original_rows[k]["partition"] == "remaining_unique_field_link"
            and after[k]["strongest_field_status"] == "qualified"
            for k in keys
        ),
        "Expected genuine newly qualified raw-field keys",
    )
    return after, proofs


def residual_records(root, rows):
    admin_rows = json.loads(read(root, ADMIN))["rows"]
    administrative = {r["literal_key"]: r for r in admin_rows}
    older = json.loads(read(root, ROLES))["rows"]
    cohort = [json.loads(line) for line in read(root, ADDENDUM).splitlines()]
    later = {r["literal_doi"]: r for r in cohort}
    require(
        len(admin_rows) == len(cohort) == len(administrative) == 63
        and administrative.keys() == older.keys() == later.keys(),
        "Dated reference cohort differs",
    )
    records = {}
    for r in rows:
        if r["partition"] != "remaining_unique_field_link":
            continue
        key = r["doi"]
        if key not in administrative:
            records[key] = {
                "administrative_source": "unknown",
                "released_field_association": "unmapped_in_dated_union",
            }
            continue
        admin, historical, dated = administrative[key], older[key], later[key]
        require(
            admin["owner_link_counts"] == historical["owner_link_counts"]
            and admin["raw_mentions"] == historical["historical_raw_mentions"] == r["raw_mentions"]
            and dated["previous_status"] == historical["status"],
            "Historical raw key roles differ",
        )
        records[key] = {
            "owner_link_counts": admin["owner_link_counts"],
            "administrative_source": sorted(
                k for k in admin["owner_link_counts"] if k != "other_source"
            ),
            "raw_mentions": r["raw_mentions"],
            "typed_mentions": r["typed_mentions"],
            "dated_898_status": dated["current_status"],
            "released_field_association": "unmapped_in_dated_union",
        }
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    saved_pilot = None
    if args.verified_pilot:
        saved_pilot = protected(args.verified_pilot)
        require(digest(saved_pilot) == PILOT_SHA256, "Unrecognized saved control before full scan")
    old = json.loads(gzip.decompress(read(args.root, PREVIOUS)))
    grouped = json.loads(read(args.root, GROUPED))
    roster = gzip.decompress(read(args.root, ROSTER)).decode().splitlines()
    by_key = {r["doi"]: r for r in old["rows"]}
    keys = set(grouped["qualified_added"])
    require(
        len(roster) == len(by_key) == len(old["rows"]) == 84671
        and list(by_key) == roster
        and keys == set(grouped["possible_added"])
        and PILOT in keys
        and len(keys) == 16,
        "Different DOI ledger or delta",
    )
    replacements, proofs = family_additions(
        args.root, grouped, by_key, {PILOT} if args.pilot else keys
    )
    inputs = dict([PREVIOUS, GROUPED, ROSTER])
    pilot = {
        "inputs": inputs,
        "before": by_key[PILOT],
        "after": replacements[PILOT],
        "witness": proofs[PILOT],
    }
    if args.pilot:
        publish(args.out, encode(pilot), allow_identical=True)
        return
    require(saved_pilot == encode(pilot), "One-key control failed full replay")
    # Apply exactly one complete replacement by literal key, preserving prior physical row order.
    rows = [replacements.get(key, by_key[key]) for key in roster]
    qualified = {r["doi"] for r in rows if r["strongest_field_status"] == "qualified"}
    possible = {r["doi"] for r in rows if r["strongest_field_status"] != "unmapped"}
    check_deltas(old["rows"], qualified, possible, {**grouped, "promoted": []})
    require(
        qualified == set(grouped["union_qualified"]) and possible == set(grouped["union_possible"]),
        "Global literal unions differ",
    )
    partition, typed, mapped, new_mentions = {}, Counter(), Counter(), Counter()
    fingerprint = hashlib.sha256()
    for r in rows:
        mentions = r["typed_mentions"]
        typed.update(mentions)
        partition.setdefault(r["partition"], Counter()).update(
            keys=1, raw_mentions=sum(mentions.values())
        )
        if r["doi"] in possible:
            mapped.update(mentions)
        if r["doi"] in replacements:
            new_mentions.update(mentions)
        fingerprint.update(encode(r))
    raw = grouped["raw_positions"]
    require(
        typed == old["raw_mention_counts"] == raw["all_roster"]["by_role"]
        and mapped == raw["combined_qualified"]["by_role"] == raw["combined_possible"]["by_role"]
        and new_mentions == raw["newly_qualified"]["by_role"] == raw["newly_possible"]["by_role"],
        "Replayed typed mentions differ",
    )
    result = {
        "format": "complete-keyed-row-replacements/v1",
        "inputs": {**inputs, **dict([ADMIN, ROLES, ADDENDUM])},
        "verified_pilot_sha256": digest(encode(pilot)),
        "replacement_rows": replacements,
        "qualifying_witnesses": proofs,
        "replayed_canonical_jsonl_sha256": fingerprint.hexdigest(),
        "literal_keys": len(rows),
        "unchanged_rows": len(rows) - len(replacements),
        "qualified_keys": len(qualified),
        "possible_keys": len(possible),
        "partition": partition,
        "typed_mentions": typed,
        "mapped_typed_mentions": mapped,
        "newly_mapped_typed_mentions": new_mentions,
        "remaining_unique_field_links": residual_records(args.root, rows),
        "inherited_direct_scope": {
            k: old[k] for k in ("physical_census", "authored_originals", "direct_bindings")
        },
        "scientific_assessments_added": 0,
    }
    publish(args.out, encode(result), allow_identical=True)


if __name__ == "__main__":
    main()
