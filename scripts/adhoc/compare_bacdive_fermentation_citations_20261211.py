"""Compare September citation roles and physical enrollment with preceding signed source maps.

Consumes only frozen local lookup files. Emits a private reference-key and coverage
readback for one control, then the measured population. December 11, 2026.
"""
import argparse
import gzip
import io
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import bacdive_eleven_family_source_union_20261211 as eleven
import bacdive_seven_family_key_union_20261211 as seven
import ijson
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_fermentation_citation_sources_20261211 import (
    ADDITIONAL,
    ENTRY_RELATION,
    FAMILIES,
    PANEL_RELATION,
    PREDICATE,
    PREVIOUS,
)
from bacdive_private_report_20261210 import publish
from compare_signed_utilization_coverage_20261211 import ALL, ELEVEN, LOOKUP, key_increments
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

SIGNED = ("bacdive-signed-utilization-field-sources-20261211/key-union.json",
          "65d047a7803975df56ae6756748823057e05e998db8c26ad8e8b60f20d27ac59")
VARIABLE = ("bacdive-variable-gram-field-references-20261211/verified-889/full.json.gz",
            "74a54662c8ed9cae4a30ff6d81652e5703d4d96ad512f06413ee3b7d29e84643")
PREVIOUS_KEYS = ("bacdive-fermentation-citation-sources-20261211/verified/key-union.json",
                 "ac5b799eb8168927f22f9082df255e569941d09978d7afa0118013645f65d7d7")
PREVIOUS_ORIGINALS = ("bacdive-fermentation-citation-sources-20261211/verified/originals.jsonl.gz",
                      "6d317fcc218dc0ff63fb6f122b60322d54a460a0eaedadc51bb5aa31356ecdb9")
ADDITIONAL_KEYS = ("bacdive-2000027-source-references-20261211/verified/key-union.json",
                   "b2f336c9cf0cc86904e44ff28ccc090067164c5ccb18798139f4147a84bde80c")
ADDITIONAL_ORIGINALS = ("bacdive-2000027-source-references-20261211/verified/originals.jsonl.gz",
                        "9b357e85250cecf66bd0e0fd1063e2bd32be4b540249b71b550e26f27aca01cb")

# Each earlier signed lookup is checked in the order it entered the cumulative inventory.
HISTORY = (
    (PREVIOUS, PREVIOUS_KEYS, PREVIOUS_ORIGINALS, 3340, 3347),
    (ADDITIONAL, ADDITIONAL_KEYS, ADDITIONAL_ORIGINALS, 3347, 3353),
)


def predecessors(family):
    for earlier in HISTORY:
        if earlier[0] == family:
            break
        yield earlier


def previous_groups(root, family=PREVIOUS):
    doc = json.loads(seven.read(root, ELEVEN))
    prior = eleven.role_sets(doc["keys"])
    signed = json.loads(seven.read(root, SIGNED))
    require(signed["input_sha256"][VARIABLE[0]] == VARIABLE[1], "Previous variable-field input differs")
    change = signed["key_comparison"]["eleven_and_variable"]
    accepted = prior[seven.DIRECT] | prior[seven.COMMON] | set(change["qualified_added"])
    possible = prior[seven.ANY] | set(change["any_added"])
    require(len(accepted) == change["qualified_union"] == 3339 and len(possible) == change["any_union"] == 3346,
            "Previous key unions differ")
    for _, keys, originals, qualified_total, possible_total in predecessors(family):
        previous = json.loads(seven.read(root, keys))
        require(previous["inputs"]["originals.jsonl.gz"] == originals[1], "Earlier source lookup differs")
        earlier = previous["key_incidence"]
        accepted.update(k for k, roles in earlier.items() if roles.get(seven.DIRECT) or roles.get(seven.COMMON))
        possible.update(k for k, roles in earlier.items() if roles.get(seven.ANY))
        require(len(accepted) == previous["change"]["qualified_union"] == qualified_total
                and len(possible) == previous["change"]["any_union"] == possible_total, "Cumulative key unions differ")
    return accepted, possible


def collision_check(root, current, family=PREVIOUS):
    ten, nine = eleven.ten, eleven.nine
    populations = [
        (seven.FOUR, "ordinal", 197608), (seven.LOCATION_FULL, "rows.item.ordinal", 222880),
        (seven.ACTIVITY, "originals.item.ordinal", 841227), (seven.OBSERVATION, "originals.item.ordinal", 706765),
        (nine.LPSN, "originals.item.ordinal", 62096), (nine.TAXID, "originals.item.ordinal", 99381),
        (ten.COLLECTION, "originals.item.ordinal", 151558), (eleven.POSITIVE, "originals.item.ordinal", 438289),
        (VARIABLE, "rows.item.ordinal", 119), ((str(LOOKUP / "originals.jsonl.gz"), ALL), "originals.item.ordinal", 323282),
    ]
    for earlier, _, originals, _, _ in predecessors(family):
        populations.append((originals, "originals.item.ordinal", earlier.size))
    output = {}
    for source, path, expected in populations:
        with gzip.GzipFile(fileobj=io.BytesIO(seven.read(root, source))) as stream:
            seen = set(ijson.items(stream, path, multiple_values=True))
        require(len(seen) == expected and seen.isdisjoint(current), "Historical ordinal overlap or incomplete input")
        output[str(source[0])] = dict(sha256=source[1], distinct_ordinals=expected, overlap=0)
    return output


def alternatives(row):
    """Keep unresolved local references and differently sourced positions distinguishable."""
    candidates = row["candidates"]
    if not candidates:
        return "no_position"
    if len(candidates) == 1:
        return "single_position"
    owners = []
    for c in candidates:
        refs = c["reference_bindings"]
        if not refs or any(len(r["candidate_items"]) != 1 for r in refs):
            return "multiple_positions_incomplete_ownership"
        owners.append(frozenset(r["candidate_items"][0] for r in refs))
    return "multiple_positions_same_owners" if len(set(owners)) == 1 else "multiple_positions_different_owners"


def measure(root, folder, summary_pin, full, family=PREVIOUS):
    accepted, possible = previous_groups(root, family)
    roster = set(gzip.decompress(seven.read(root, seven.ROSTER)).decode().splitlines())
    require(len(roster) == 84671, "Frozen typed roster differs")
    stem = "verification.json" if full else "pilot-verification.json"
    summary = json.loads(checked_file(folder / stem, summary_pin))
    require(summary["predicate"] == family.predicate, "Wrong source family")
    name = "originals.jsonl.gz" if full else "pilot.jsonl.gz"
    current = set()
    counts = defaultdict(Counter)
    per_relation = defaultdict(Counter)
    for record in seven.lines(folder, (name, summary["lookup_sha256"])):
        for row in record["originals"]:
            ordinal = row["ordinal"]
            require(ordinal not in current, "Repeated current original")
            current.add(ordinal)
            roles = seven.candidates(row)
            group = per_relation[row["producer_relation"]]
            group["eligible"] += 1
            group[alternatives(row)] += 1
            for role, keys in zip((seven.DIRECT, seven.COMMON, seven.ANY), roles, strict=True):
                group[role] += bool(keys)
                for key in keys:
                    counts[key][role] += 1
    own_q = {k for k, c in counts.items() if c[seven.DIRECT] or c[seven.COMMON]}
    own_any = set(counts)
    require(own_q <= own_any <= roster and len(current) == (family.size if full else 1), "Typed key or enrollment differs")
    require(per_relation.keys() <= {PANEL_RELATION, ENTRY_RELATION}, "Unexpected producer relation")
    result = dict(inputs=dict([SIGNED, ELEVEN, VARIABLE, seven.ROSTER, (name, summary["lookup_sha256"]), (stem, summary_pin)]),
                  key_incidence=counts, eligible=len(current), by_relation=per_relation,
                  unique_qualified=len(own_q), unique_possible=len(own_any),
                  change=key_increments(own_q, own_any, accepted, possible), scientific_reviews_added=0)
    result["inputs"].update(keys for _, keys, _, _, _ in predecessors(family))
    if full:
        result["physical_disjointness"] = collision_check(root, current, family)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "folder", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot-summary", required=True)
    parser.add_argument("--predicate", choices=FAMILIES, default=PREDICATE)
    parser.add_argument("--full-summary")
    parser.add_argument("--verified-control", type=Path)
    args = parser.parse_args()
    if bool(args.full_summary) != bool(args.verified_control):
        parser.error("Supply both --verified-control and --full-summary for population comparison")
    family = FAMILIES[args.predicate]
    result = measure(args.root, args.folder, args.pilot_summary, False, family)
    if args.full_summary:
        control = encode(result)
        require(protected(args.verified_control) == control, "Earlier key control differs")
        result = measure(args.root, args.folder, args.full_summary, True, family)
        require(protected(args.verified_control) == control, "Earlier key control changed")
        result["comparison_pilot_sha256"] = digest(control)
    data = encode(result)
    publish(args.out, data, allow_identical=True)
    require(protected(args.out) == data, "Private readback differs")


if __name__ == "__main__":
    os.umask(0o077)
    main()
