"""Compare released publication DOIs with same-occurrence field citations, 2026-12-11.

For the release concordance audit. Read a pinned physical roster and existing field
lookup maps. Return aggregate bibliographic counts and one bibliographic control.
Run --pilot, reopen its private output, then pass it to --verified-pilot.
Use --by-doi in both phases to include per-work counts of physical originals.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import candidates, lines
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ROSTER = "released-doi-occurrence-roster-20261211"
PILOT = "2d07422fb7be76f003fc6a13fd783ed5c7b467122bb93487b9b4017f6a04fedc"
CONTROL = 3063521
GROUPED = "bacdive-grouped-reference-routes-20261211/verified"
GROUP_SUMMARY = "05819e6d792a3ad1c71f62a45f3b3751e63b50d4041828aa56307318692a423c"
RESIDUAL = ("bacdive-residual-record-role-depth-20261211/physical-record-roles.tsv.gz",
            "327e17158bf80fd9bcff4678abee506b819717b2d641019af4827f1b672988c7")
OTHER = {
    "METPO:2000002": ("bacdive-2000002-source-references", "3ec7a902bc2feeec9ffafb57d3c0101d394e6873db40799cf58852565aa41c6b"),
    "METPO:2000003": ("bacdive-2000003-source-references", "0a68397295ff032b3123ce6ce46226e02a94c901a5d454d0fbf149571b906028"),
    "METPO:2000027": ("bacdive-2000027-source-references", "9b357e85250cecf66bd0e0fd1063e2bd32be4b540249b71b550e26f27aca01cb"),
    "METPO:2000028": ("bacdive-signed-utilization-field-sources", "0be5b41f9a7595577db6a34a6258c97ead23066e0e2d743766fb098d170ae879"),
    "METPO:2000037": ("bacdive-fermentation-citation-sources", "6d317fcc218dc0ff63fb6f122b60322d54a460a0eaedadc51bb5aa31356ecdb9"),
    "METPO:2000038": ("bacdive-2000038-source-references", "626072e7db9228a0c8851e5af416045276dc71042025ffc1f057f04331527605"),
}


def sources(root):
    groups = json.loads(checked_file(root / GROUPED / "full.json", GROUP_SUMMARY))["families"]
    result = {pred: (f"{GROUPED}/{pred.split(':')[1]}.jsonl.gz", info["lookup_sha256"])
              for pred, info in groups.items()}
    result.update({pred: (f"{name}-20261211/verified/originals.jsonl.gz", pin)
                   for pred, (name, pin) in OTHER.items()})
    return result


def physical_roster(root, pin, pilot):
    phase = "pilot" if pilot else "full"
    folder = root / ROSTER / phase
    manifest = json.loads(checked_file(folder / "manifest.json", pin))
    packed = checked_file(folder / "originals.tsv.gz", manifest["roster_sha256"])
    raw = gzip.decompress(packed)
    require(manifest["phase"] == phase and digest(raw) == manifest["uncompressed_sha256"]
            and manifest["scope_sha256"] == "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
            and manifest["census_sha256"] == "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
            and len(packed) == manifest["compressed_bytes"], "Roster scope or bytes differ")
    reader = csv.DictReader(io.StringIO(raw.decode()), delimiter="\t")
    require(reader.fieldnames == ["ordinal", "row_sha256", "predicate", "doi"], "Unexpected roster schema")
    rows = {}
    counts = Counter()
    keys = set()
    for row in reader:
        ordinal = int(row["ordinal"])
        require(ordinal not in rows, "Repeated release ordinal")
        rows[ordinal] = row
        counts[row["predicate"]] += 1
        keys.add(row["doi"])
    require(len(rows) == manifest["rows"] == (1 if pilot else 198494)
            and counts == manifest["by_predicate"] and len(keys) == manifest["distinct_dois"] == (1 if pilot else 3304)
            and "\t".join(rows[CONTROL][k] for k in reader.fieldnames) == manifest["control_tsv"],
            "Release roster disagrees with its manifest")
    return rows, counts, keys


def classify(record, row, doi):
    """Recover each position's DOI set from its individually resolved local reference items."""
    unresolved_reference = False
    items = record["citation_items"]
    for candidate in row["candidates"]:
        linked = set()
        for binding in candidate["reference_bindings"]:
            paths = binding["candidate_items"]
            if len(paths) == 1:
                linked.update(v[2] for v in items.get(paths[0], {}).get("dois", []))
            else:
                unresolved_reference = True
        require(linked == set(candidate["doi"]), "Candidate DOI set differs from its resolved items")
    direct, common, possible = candidates(row)
    if row["source_class"].startswith("unresolved") or not row["candidates"]:
        return "unresolved_source_position"
    if doi in direct:
        return "matched_unique_position"
    if doi in common:
        return "matched_all_alternative_positions"
    if doi in possible:
        return "matched_some_alternative_positions"
    if unresolved_reference:
        return "no_verified_match_unresolved_numbered_reference"
    return "different_field_doi_only" if possible else "no_field_doi"


def counts_by_doi(rows, statuses):
    """Count each classified physical ordinal once for its own released DOI."""
    require(rows.keys() == statuses.keys(), "Classified ordinals differ from the released roster")
    counts = defaultdict(Counter)
    for ordinal, row in rows.items():
        counts[row["doi"]][statuses[ordinal]] += 1
    return dict(counts)


def compare(root, roster_pin, pilot, *, by_doi=False):
    rows, counts, keys = physical_roster(root, roster_pin, pilot)
    statuses = {}
    map_pins = {}
    control = None
    for pred, source in sources(root).items():
        if not counts[pred]:
            continue
        map_pins[source[0]] = source[1]
        for record in lines(root, source):
            for row in record["originals"]:
                n = row["ordinal"]
                if n not in rows:
                    continue
                physical = rows[n]
                require(n not in statuses and row["row_sha256"] == physical["row_sha256"]
                        and pred == physical["predicate"], "Partial, repeated or cross-predicate identity")
                statuses[n] = classify(record, row, physical["doi"])
                if n == CONTROL:
                    control = dict(ordinal=n, row_sha256=row["row_sha256"], occurrence_id=row["occurrence_id"],
                                   released_doi=physical["doi"], position_count=len(row["candidates"]),
                                   result=statuses[n], source_sha256=source[1])
    require(control is not None and control["result"] == "matched_unique_position", "Physical control differs")
    for row in csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(
            checked_file(root / RESIDUAL[0], RESIDUAL[1]))), encoding="utf-8"), delimiter="\t"):
        n = int(row["row_number"])
        if n in rows:
            require(n not in statuses and row["row_sha256"] == rows[n]["row_sha256"],
                    "Residual identity or field coverage differs")
            statuses[n] = "outside_physically_mapped_population"
    unmatched_maps = set(rows) - statuses.keys()
    for n in unmatched_maps:
        statuses[n] = "mapped_without_compared_field_table"
    roster_hash = hashlib.sha256()
    work_sets = defaultdict(set)
    for n, row in sorted(rows.items()):
        roster_hash.update(encode([n, row["row_sha256"], row["doi"], statuses[n]]))
        work_sets[statuses[n]].add(row["doi"])
    result = dict(control=control, dispositions=Counter(statuses.values()), roster_manifest_sha256=roster_pin,
                row_disposition_sha256=roster_hash.hexdigest(), release_originals=len(rows),
                distinct_released_dois=len(keys), compared_map_pins=map_pins,
                distinct_dois_within_disposition={status: len(values) for status, values in work_sets.items()},
                distinct_dois_matching_unique_or_all=len(work_sets.get("matched_unique_position", set())
                                                         | work_sets.get("matched_all_alternative_positions", set())),
                field_map_index_sha256=GROUP_SUMMARY, unmapped_selection_sha256=RESIDUAL[1],
                scientific_assessments_added=0)
    if by_doi:
        result["dispositions_by_released_doi"] = counts_by_doi(rows, statuses)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "out"):
        cli.add_argument("--" + name, required=True, type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    cli.add_argument("--full-manifest-sha256")
    cli.add_argument("--by-doi", action="store_true", help="Include occurrence counts for each released DOI")
    args = cli.parse_args()
    pilot = compare(args.root, PILOT, True, by_doi=args.by_doi)
    result = pilot
    if args.verified_pilot:
        require(protected(args.verified_pilot) == encode(pilot), "Saved single-original control differs")
        require(args.full_manifest_sha256, "Full input manifest pin required")
        result = compare(args.root, args.full_manifest_sha256, False, by_doi=args.by_doi)
        require(result["control"] == pilot["control"], "Population failed to reproduce the pilot")
    publish(args.out, encode(result))
    require(protected(args.out) == encode(result), "Saved result differs")
    print(digest(encode(result)))


if __name__ == "__main__":
    main()
