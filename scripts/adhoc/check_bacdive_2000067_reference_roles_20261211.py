"""Measure September METPO:2000067 citation roles for Task104 without exporting record-level data.

Read the pinned release, historical mapping, producer, native references and
dated residual. Write only aggregate counts and the nominated pilot identity
with its source-position digest. 2026-12-11.
"""

import argparse
import csv
import json
import os
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_environment_quality_citations_20261211 import identifier_summary
from bacdive_location_field_citations_20261211 import CategoryFamily, run
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREDICATE = "METPO:2000067"
PILOT = 3073276
ROW = "d1e330f30e373ff47609685684fc5b1235f54661c21125edbc164e465f745556"
FAMILY = CategoryFamily(PREDICATE, "subject", "object", 5056, ((PILOT, ROW),), PREDICATE)
BASE = "bacdive-grouped-reference-routes-20261211/"
INPUTS = {
    "residual": (BASE + "residual/remaining-census.tsv", "699b8a8a5980e4e491650fffd320cfb56023469bf448fb68fb1c014e0c105b1f"),
    "counts": (BASE + "residual/residual-by-predicate.tsv", "52fbecf27ecf1b0d7c79646ad1d986d075bf43338edd2d34727cc78ca4f27ad3"),
    "prior": (BASE + "verified/full.json", "05819e6d792a3ad1c71f62a45f3b3751e63b50d4041828aa56307318692a423c"),
    "census": ("task104-field-overlap-728-20261211/census-728-triples.tsv", "e525e5855ef1bff04f206f06ca6c89d21c437ce2f3e20a0a8932cacbb85b8a71"),
}


def read(root, name):
    path, sha = INPUTS[name]
    return checked_file(root / path, sha)


def identity(row):
    return str(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def measured(root, kg, full):
    residual = list(csv.DictReader(read(root, "residual").decode().splitlines(), delimiter="\t"))
    pilot, = [r for r in residual if r["predicate"] == PREDICATE]
    remaining = {identity(r) for r in residual}
    require(int(pilot["ordinal"]) == PILOT and pilot["row_sha256"] == ROW, "Different residual pilot")
    populations = dict(csv.reader(read(root, "counts").decode().splitlines()[1:], delimiter="\t"))
    require(int(populations[PREDICATE]) == FAMILY.population, "Different residual population")
    census = {tuple(r) for r in csv.reader(read(root, "census").decode().splitlines(), delimiter="\t")}
    previous = json.loads(read(root, "prior"))
    require(len(census) == 728 and identity(pilot) in census, "Different historical census")
    raw = run(root, kg, None if full else PILOT, FAMILY)
    controls = [r for r in raw["rows"] if r["ordinal"] == PILOT]
    control, = controls
    require(identity(control) == identity(pilot) and len(control["producer_ordinals_and_sha256"]) == 1
            and len(control["record_indices"]) == 1 and control["matching_raw_cells"],
            "Nominated physical row lacks a unique producer, native record or matched category position")
    positions = dict(fields=control["matching_raw_cells"], producer=control["producer_ordinals_and_sha256"],
                     siblings=raw["records"][control["record_indices"][0]]["sibling_isolation_references"])
    witness = dict(ordinal=PILOT, occurrence_id=control["occurrence_id"], row_sha256=ROW,
                   category_positions=len(positions["fields"]), source_position_sha256=digest(encode(positions)))
    summary = identifier_summary(raw)
    # Keep the in-memory record/position dictionary private, including the individual source identifiers.
    qualified = set(summary.pop("qualified_field_doi_keys"))
    summary["distinct_qualified_field_dois"] = len(qualified)
    summary["distinct_qualified_field_pmids"] = len(set(summary.pop("qualified_field_pmids")))
    possible, resolved, hits, new_hits, immediate_absent = set(), 0, 0, 0, 0
    seen = set()
    for row in raw["rows"]:
        n = row["ordinal"]
        require(n not in seen, "Duplicate physical original")
        seen.add(n)
        fields = row["matching_raw_cells"]
        bindings = [binding for field in fields for binding in field["reference_bindings"]]
        immediate_absent += bool(fields) and not bindings
        traced = len(row["producer_ordinals_and_sha256"]) == len(row["record_indices"]) == 1 and bool(fields)
        resolved += bool(traced)
        hits += bool(traced and identity(row) in census)
        new_hits += bool(traced and identity(row) in remaining)
        for idx in row["record_indices"]:
            catalogue = raw["records"][idx]["citation_items"]
            for binding in bindings:
                for ptr in binding["candidate_items"]:
                    possible.update(x["normalized"] for x in catalogue.get(ptr, {}).get("dois", ()))
    require(qualified <= possible and len(seen) == (FAMILY.population if full else 1), "Incomplete measurement")
    return dict(predicate=PREDICATE, inputs=dict(raw["inputs"], **{v[0]: v[1] for v in INPUTS.values()}),
                source_roles=summary, pilot=witness, mapped=resolved, no_verified_position=len(seen)-resolved,
                matched_position_without_immediate_reference=immediate_absent, census_matches=hits,
                qualified_field_doi_count=len(qualified), possible_field_doi_count=len(possible),
                combined_qualified_doi_count=len(set(previous["union_qualified"]) | qualified),
                combined_possible_doi_count=len(set(previous["union_possible"]) | possible),
                combined_physical=previous["combined_physical"] + resolved,
                physical_remaining=previous["physical_remaining"] - resolved,
                new_census_matches=new_hits, combined_census_mapped=previous["combined_census_mapped"] + new_hits,
                scientific_assessments_added=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-pilot")
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    pilot_file = args.out / "pilot.json"
    if args.verified_pilot:
        saved = protected(pilot_file)
        require(digest(saved) == args.verified_pilot, "Wrong saved pilot")
    result = measured(args.root, args.kg, bool(args.verified_pilot))
    if args.verified_pilot:
        require(result["pilot"] == json.loads(saved)["pilot"], "Full lookup did not reproduce source-position pilot")
        result["pilot_sha256"] = args.verified_pilot
    product = encode(result)
    target = args.out / "full.json" if args.verified_pilot else pilot_file
    publish(target, product, allow_identical=True)
    checked_file(target, digest(product))
    print(result["mapped"], digest(product))
