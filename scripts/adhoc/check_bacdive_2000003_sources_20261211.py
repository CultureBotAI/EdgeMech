"""Index September METPO:2000003 citation positions and compare them to the Task104 census.

Inputs are the frozen release, producer, native file, reference catalogue, previous
physical/key maps and 728-original census. Write private identifiers and counts only.
December 11, 2026.
"""

import argparse
import csv
import gzip
import json
import os
import tempfile
from collections import Counter
from functools import partial
from pathlib import Path

from bacdive_activity_field_citations_20261211 import PINS, compute
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_fermentation_citation_sources_20261211 import relation_selectors, source_fields
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import candidates
from bacdive_signed_utilization_sources_20261211 import (
    PRIOR,
    PRIOR_FULL,
    RELATION,
    compare_prior,
)
from compare_bacdive_2000002_coverage_20261211 import INPUTS as PREVIOUS_INPUTS
from compare_bacdive_2000002_coverage_20261211 import key, raw_counts
from verify_activity_field_sources_20261211 import verify
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREDICATE = "METPO:2000003"
POPULATION = 105499
PILOT = 5924033
PILOT_ROW = "bd978cc2d2fc3e552b52404af1e25c565219848142445cb8dc0fab44cbab8953"
CENSUS = "task104-field-overlap-728-20261211/"
BASELINE = "bacdive-2000002-source-references-20261211/verified/"
FILES = {
    "prior_union": (BASELINE + "coverage.json", "2a08fb310ab6b7f12deb45cf4c2953852969ce606998c8db316a9eef39859834"),
    "prior_lookup": (BASELINE + "originals.jsonl.gz", "3ec7a902bc2feeec9ffafb57d3c0101d394e6873db40799cf58852565aa41c6b"),
    "census": (CENSUS + "census-728-triples.tsv", "e525e5855ef1bff04f206f06ca6c89d21c437ce2f3e20a0a8932cacbb85b8a71"),
    "primary": (CENSUS + "primary-259.tsv", "b55d353d435c4820b0d0ed7056cc2cdb22ba99aa977b563fde9f776fb226209b"),
    "mapped": (CENSUS + "mapped-206.tsv", "1b26121a4103842ecb3f3caff1fd4d1cde4744385907703641e08e561b60aa39"),
    "previous_controls": (str(PRIOR / "full-fixed.json"), PRIOR_FULL),
    **{name: PREVIOUS_INPUTS[name] for name in ("predicates", "subclass", "environment", "enzymes", "raw")},
}


def read(root, name):
    path, sha = FILES[name]
    return checked_file(root / path, sha)


def triples(root, name, expected):
    rows = [tuple(row) for row in csv.reader(read(root, name).decode().splitlines(), delimiter="\t")]
    require(len(rows) == len(set(rows)) == expected and all(len(row) == 3 for row in rows),
            "Unexpected census triples")
    return set(rows)


def baseline(root, ordinals):
    previous = json.loads(read(root, "prior_union"))
    predicates = list(csv.DictReader(read(root, "predicates").decode().splitlines(), delimiter="\t"))
    family, = (r for r in predicates if r["predicate"] == PREDICATE)
    require(int(family["eligible_primary_bacdive"]) == POPULATION and family["mapped_through_898"] == "0",
            "Historical family population differs")
    earlier = set()
    with gzip.open(root / FILES["prior_lookup"][0], "rt") as stream:
        for line in stream:
            earlier.update(row["ordinal"] for row in json.loads(line)["originals"])
    read(root, "prior_lookup")
    require(len(earlier) == 89290, "Previous family population differs")
    additional = [json.loads(read(root, "subclass"))["rows"],
                  list(csv.DictReader(read(root, "environment").decode().splitlines(), delimiter="\t")),
                  json.loads(read(root, "enzymes"))["rows"]]
    for group in additional:
        ids = {int(row["ordinal"]) for row in group}
        require(len(ids) == len(group) and earlier.isdisjoint(ids), "Previous physical overlap")
        earlier.update(ids)
    require(earlier.isdisjoint(ordinals), "Additional physical map overlap")
    mapped = sum(int(row["mapped_through_898"]) for row in predicates) + len(earlier)
    total = sum(int(row["eligible_primary_bacdive"]) for row in predicates)
    require((mapped, total) == (3740016, 4518786) and previous["physical"]["resulting_total"] == mapped,
            "Previous physical baseline differs")
    return previous, dict(prior=mapped, eligible=total, family=len(ordinals),
                          combined=mapped + len(ordinals), remaining=total - mapped - len(ordinals))


def coverage(root, path, controls):
    census = triples(root, "census", 728)
    primary = triples(root, "primary", 259)
    mapped = triples(root, "mapped", 206)
    require(mapped <= primary <= census, "Census subsets differ")
    census_by_ordinal = {int(row[0]): row for row in census}
    require(len(census_by_ordinal) == len(census), "Duplicate census ordinal")
    ordinals, seen_controls, reviewed = set(), set(), []
    qualified, possible, counts = set(), set(), Counter()
    with gzip.open(path, "rt") as stream:
        for line in stream:
            record = json.loads(line)
            for row in record["originals"]:
                n = row["ordinal"]
                require(n not in ordinals, "Duplicate ordinal")
                ordinals.add(n)
                if n in controls:
                    compare_prior(row, controls[n], record["record_index"])
                    seen_controls.add(n)
                direct, common, any_keys = candidates(row)
                qualified.update(direct | common)
                possible.update(any_keys)
                counts["unique_doi" if direct else "shared_doi" if common else
                       "alternative_only_doi" if any_keys else "no_typed_doi"] += 1
                if n in census_by_ordinal:
                    identity = key(row)
                    require(census_by_ordinal[n] == identity and identity in primary,
                            "Census ordinal with unequal physical identity or origin")
                    reviewed.append(dict(ordinal=n, occurrence_id=identity[1], row_sha256=identity[2],
                                         previously_mapped=identity in mapped))
    require(seen_controls == controls.keys(), "Missing prior original")
    previous, physical = baseline(root, ordinals)
    old_q, old_p = set(previous["union_qualified"]), set(previous["union_possible"])
    require(len(old_q) == 3365 and len(old_p) == 3369 and old_q <= old_p, "Prior DOI union differs")
    new_q, new_p = old_q | qualified, old_p | possible
    groups = dict(previous_qualified=old_q, previous_possible=old_p, family_qualified=qualified,
                  family_possible=possible, combined_qualified=new_q, combined_possible=new_p,
                  newly_qualified=new_q - old_q, newly_possible=new_p - old_p)
    return dict(citation_classes=counts, physical=physical, reviewed=reviewed,
                census_previously_mapped=len(mapped),
                census_resulting_mapped=len(mapped) + sum(not r["previously_mapped"] for r in reviewed),
                promoted=sorted((new_q - old_q) & old_p), qualified_added=sorted(new_q - old_q),
                possible_added=sorted(new_p - old_p), union_qualified=sorted(new_q),
                union_possible=sorted(new_p), raw_positions=raw_counts(root, groups),
                earlier_field_controls=len(seen_controls))


def run(args):
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    controls = {r["ordinal"]: r for r in json.loads(read(args.root, "previous_controls"))["rows"]
                if r["predicate"] == PREDICATE}
    require(len(controls) == 84 and controls[PILOT]["row_sha256"] == PILOT_ROW, "Wrong enrolled controls")
    full = args.verified_pilot is not None
    pilot = args.out / "pilot.jsonl.gz"
    receipt = args.out / "pilot-verification.json"
    if full:
        saved = protected(pilot)
        prior = protected(receipt)
        require(digest(prior) == args.verified_pilot and json.loads(prior)["lookup_sha256"] == digest(saved),
                "Frozen pilot has changed")
        require(coverage(args.root, pilot, {PILOT: controls[PILOT]}) == json.loads(prior)["coverage"],
                "Saved census and key pilot did not reproduce")
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        result, sample, counts = compute(
            args.root, args.kg, Path(tmp), not full,
            selectors=partial(relation_selectors, predicate=PREDICATE, panel_count=0),
            field_reader=source_fields, family=PREDICATE, relation=frozenset({RELATION}),
            pilot=PILOT, pilot_pin=PILOT_ROW, population=POPULATION)
        if full:
            require(encode(sample) == gzip.decompress(saved), "Population lookup differs from saved pilot")
        data = result.read_bytes()
        sha = digest(data)
        verified = verify(result, sha, {}, control_record=json.loads(encode(sample)))
        compared = coverage(args.root, result, controls if full else {PILOT: controls[PILOT]})
        size = POPULATION if full else 1
        require(verified["counts"]["originals"] == counts["originals"] == compared["physical"]["family"] == size,
                "Enrollment or independent verification differs")
        report = dict(predicate=PREDICATE, inputs=dict(PINS, **{v[0]: v[1] for v in FILES.values()}),
                      lookup_sha256=sha, counts=counts, verification=verified, coverage=compared,
                      pilot_verification_sha256=args.verified_pilot, scientific_reviews_added=0)
        target = args.out / "originals.jsonl.gz" if full else pilot
        out = args.out / "verification.json" if full else receipt
        publish(target, data)
        checked_file(target, sha)
        publish(out, encode(report))
        checked_file(out, digest(encode(report)))
        print(size, sha, digest(encode(report)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--verified-pilot")
    os.umask(0o077)
    run(parser.parse_args())
