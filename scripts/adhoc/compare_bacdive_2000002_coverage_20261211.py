"""Join the METPO:2000002 citation index to the dated coverage and mention inventories.

Task103 source accounting, 2026-12-11. Emit a private same-path pilot or full
JSON with physical overlap, literal DOI unions and separate raw mention units.
"""
import argparse
import csv
import gzip
import io
import json
import os
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import candidates
from check_bacdive_2000002_references_20261211 import POPULATION, PREDICATE, RESIDUAL
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

MAP = "field-key-union-898-authored-229-20261211/"
INPUTS = {
    "predicates": ("bacdive-source-residuals-through-898-20261211/RESIDUAL.tsv",
                   "a3621dd5743c2d0cd589c324e339f7668712fb327e06c9e1a363ef52745b16dc"),
    "subclass": ("bacdive-residual-subclass-source-union-514-20261211/verified/physical-514.json",
                 "14ba549056045ffbe71c6632dcf5ee6e2dbabd5d18e034b70d5732964e5c7130"),
    "environment": ("bacdive-environment-quality-citations-20261211/physical-triples.tsv",
                    "ca52b011a35eedf39247eae8b7eef75a268284d5469c181b661e0c9fc9809247"),
    "enzymes": ("bacdive-ec-input-catalogue-20261211/full.json",
                "27f7d19da17c67ac816b230f97465d20680d9e5423dce701393c1651926a464c"),
    "residual": RESIDUAL,
    "census": ("task103-census-236-20261211/handoff/exact-727.tsv",
               "f0417cc74a085f2fd5054f03c808cb6c90a35d2dc89d12a4c6b80a27d240e353"),
    "mapped_keys": (MAP + "mapped-qualified.txt", "531b94bdb0bbea4a9a31e26e2678954ef06909fecbfed7ad302fbb3d235ab1af"),
    "qualified": (MAP + "union-qualified-literals.txt", "92f33d364545747087f54f6958c87311c48ec3d7dc1a0e88d97ff0d03e9a0594"),
    "possible": (MAP + "union-any-literals.txt", "4ce623b9e1edba2c2bed4bc66ae7d430ecede2cbc81283ef801b8cdc46f6ebda"),
    "added": ("task103-citation-attachment-236-20261211/direct-additions.tsv",
              "422fa7dde7488fc75df7cee21aaf4454e72e4f8781b1ce5a113ece2e21c7da3a"),
    "raw": ("all-bacdive-doi-locators/full/mentions.parquet",
            "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa"),
}
LOOKUPS = {False: ("pilot.jsonl.gz", "160b72b9e11ab6454e61e46ab4aec1556129693638b37e4e2e403c8c9a9e7d03"),
           True: ("originals.jsonl.gz", "3ec7a902bc2feeec9ffafb57d3c0101d394e6873db40799cf58852565aa41c6b")}


def key(row):
    return str(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def metadata(root, name):
    path, pin = INPUTS[name]
    return checked_file(root / path, pin)


def lines(root, name):
    return metadata(root, name).decode().splitlines()


def physical_baseline(root, current):
    rows = list(csv.DictReader(lines(root, "predicates"), delimiter="\t"))
    eligible = sum(int(r["eligible_primary_bacdive"]) for r in rows)
    prior = sum(int(r["mapped_through_898"]) for r in rows)
    selected, = (r for r in rows if r["predicate"] == PREDICATE)
    require(len(rows) == 66 and eligible == 4518786 and prior == 3649394 and
            int(selected["eligible_primary_bacdive"]) == POPULATION and selected["mapped_through_898"] == "0",
            "Historical primary/predicate coverage differs")
    extras = {"subclass": json.loads(metadata(root, "subclass"))["rows"],
              "environment": list(csv.DictReader(lines(root, "environment"), delimiter="\t")),
              "enzymes": json.loads(metadata(root, "enzymes"))["rows"]}
    additional = set()
    for name, seq in extras.items():
        ids = {key(r) for r in seq}
        require(len(ids) == len(seq) and not additional.intersection(ids), f"Historical {name} collision")
        additional.update(ids)
    require(len(additional) == 514 + 802 + 16 and
            {v[0] for v in additional}.isdisjoint(v[0] for v in current), "Later baseline overlap")
    baseline = prior + len(additional)
    return dict(eligible_primary=eligible, prior_through_898=prior, prior_extra=len(additional),
                prior_total=baseline, overlap=0, resulting_total=baseline + len(current),
                remaining=eligible - baseline - len(current))


def raw_counts(root, groups):
    table = pq.read_table(pa.BufferReader(metadata(root, "raw")), columns=["normalized_doi", "role"])
    position_counts = Counter(zip(table["normalized_doi"].to_pylist(), table["role"].to_pylist(), strict=True))
    universe = {doi for doi, _ in position_counts}
    require(len(table) == 231355 and len(universe) == 84671 and
            all(keys <= universe for keys in groups.values()), "Raw DOI universe differs")
    result = {}
    for name, keys in {"all_roster": universe, **groups}.items():
        roles = Counter()
        for (doi, role), count in position_counts.items():
            if doi in keys:
                roles[role] += count
        result[name] = dict(distinct_doi_keys=len(keys), total_mentions=sum(roles.values()), by_role=roles)
    return result


def compare(root, folder, full):
    name, pin = LOOKUPS[full]
    census = {tuple(r[:3]): r[3] for r in csv.reader(lines(root, "census"), delimiter="\t")}
    residual = {tuple(r) for r in csv.reader(lines(root, "residual"), delimiter="\t")}
    require(residual <= census.keys(), "Residual physical identity is missing from census")
    present, reviewed, qualified, possible = set(), [], set(), set()
    with gzip.GzipFile(fileobj=io.BytesIO(checked_file(folder / name, pin))) as stream:
        for line in stream:
            record = json.loads(line)
            for row in record["originals"]:
                identity = key(row)
                require(identity not in present, "Duplicate physical occurrence")
                present.add(identity)
                direct, common, any_keys = candidates(row)
                qualified.update(direct | common)
                possible.update(any_keys)
                if identity in census:
                    reviewed.append(dict(ordinal=row["ordinal"], occurrence_id=identity[1], row_sha256=identity[2],
                                         evidence=census[identity], in_residual=identity in residual,
                                         source_class=row["source_class"], candidates=row["candidates"]))
    require(len(present) == (POPULATION if full else 1) and
            len({identity[0] for identity in present}) == len(present), "Incomplete physical index")
    physical = physical_baseline(root, present)
    old_q, old_any = (set(lines(root, k)) for k in ("qualified", "possible"))
    through_898 = set(lines(root, "mapped_keys"))
    added = list(csv.reader(lines(root, "added"), delimiter="\t"))
    require(len(old_q) == 3363 and len(old_any) == 3367 and old_q <= old_any and
            len(through_898) == 3362 and through_898 <= old_q and len(added) == 3 and
            all(tuple(r[:3]) in census and r[7] in through_898 and r[8] in through_898 for r in added),
            "Dated DOI baseline or Task103 additions differ")
    new_q, new_any = old_q | qualified, old_any | possible
    groups = {"prior_qualified": old_q, "prior_possible": old_any, "family_qualified": qualified,
              "family_possible": possible, "combined_qualified": new_q, "combined_possible": new_any,
              "new_possible": new_any - old_any, "promoted": (new_q - old_q) & old_any}
    return dict(inputs={v[0]: v[1] for v in INPUTS.values()} | {name: pin}, physical=physical,
                reviewed=reviewed, additions_in_prior_map=len(added), raw_doi_positions=raw_counts(root, groups),
                qualified_added=sorted(new_q - old_q), possible_added=sorted(new_any - old_any),
                promoted=sorted(groups["promoted"]), union_qualified=sorted(new_q), union_possible=sorted(new_any),
                alternative_only=sorted(new_any - new_q), scientific_reviews_added=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "folder", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    pilot = compare(args.root, args.folder, False)
    result = pilot
    if args.verified_pilot:
        saved = protected(args.verified_pilot)
        require(saved == encode(pilot), "Physical/key pilot did not reproduce")
        result = compare(args.root, args.folder, True)
        result["verified_pilot_sha256"] = digest(saved)
    data = encode(result)
    publish(args.out, data, allow_identical=True)
    print(digest(data))


if __name__ == "__main__":
    os.umask(0o077)
    main()
