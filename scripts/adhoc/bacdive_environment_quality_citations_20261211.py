"""Resolve citations for September environmental category relations in BacDive (#321, 2026-12-11).

Inputs are local frozen release/source files, eligibility bitmaps, and citation inventories.
Outputs contain physical identifiers and reference roles. Environmental descriptors are omitted.
"""

import argparse
import collections
import csv
import io
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_location_field_citations_20261211 import (
    CategoryFamily,
    count_related_identifiers,
    encoded,
    run,
)
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PREDICATE = "METPO:2000068"
PILOT = 3071896
ROW_SHA = "bfddaaab6bf31c0b20d10f990d0ce8fa8c06f69930bc9a3fc39c66da56ca27c5"
FAMILY = CategoryFamily(PREDICATE, "subject", "object", 802, ((PILOT, ROW_SHA),), PREDICATE)
RESIDUAL = ("bacdive-source-residuals-through-898-20261211/RESIDUAL.tsv",
            "a3621dd5743c2d0cd589c324e339f7668712fb327e06c9e1a363ef52745b16dc")


def checked_report(root, kg, ordinal):
    residual = checked_file(root / RESIDUAL[0], RESIDUAL[1])
    counts = [r for r in csv.DictReader(io.StringIO(residual.decode()), delimiter="\t") if r["predicate"] == PREDICATE]
    require(len(counts) == 1 and int(counts[0]["eligible_primary_bacdive"]) == FAMILY.population
            and int(counts[0]["unmapped_through_898"]) == FAMILY.population, "Wrong predicate denominator")
    report = run(root, kg, ordinal, FAMILY)
    report["inputs"]["residual_table"] = RESIDUAL[1]
    report["predicate"] = PREDICATE
    rows = report["rows"]
    for field in ("ordinal", "occurrence_id", "row_sha256"):
        require(len({row[field] for row in rows}) == len(rows), "Nonunique physical identity")
    return report


def identifier_summary(report):
    summary = dict(report["counts"])
    rows, records = report["rows"], report["records"]
    summary["distinct_source_records"] = len(records)
    summary["distinct_category_cells"] = len({field["field_pointer"] for row in rows for field in row["matching_raw_cells"]})
    summary["distinct_category_parents"] = len({field["parent_pointer"] for row in rows for field in row["matching_raw_cells"]})
    summary["unresolved_immediate_reference_originals"] = sum(row["has_unresolved_reference"] for row in rows)
    summary["qualified_field_doi_keys"] = sorted({key for row in rows for key in row["qualified_field_dois"]})
    summary["qualified_field_pmids"] = sorted({key for row in rows for key in row["qualified_field_pmids"]})
    summary["related_identifier_counts"] = count_related_identifiers(rows, records)
    distinct = collections.defaultdict(set)
    for context in records.values():
        sibling = {b["candidate_items"][0] for p in context["sibling_isolation_references"]
                   for b in p["reference_bindings"] if len(b["candidate_items"]) == 1}
        for ptr, item in context["citation_items"].items():
            for kind in ("dois", "pmids"):
                values = {v["normalized"] for v in item[kind]}
                if values:
                    distinct[item["role"] + "/" + kind].update(values)
                    if ptr in sibling:
                        distinct["resolved_descriptive_sibling/" + kind].update(values)
    summary["distinct_related_identifier_counts"] = {k: len(v) for k, v in sorted(distinct.items())}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    phases = parser.add_mutually_exclusive_group(required=True)
    phases.add_argument("--pilot", action="store_true")
    phases.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    saved = protected(args.verified_pilot) if args.verified_pilot else None
    control = checked_report(args.root, args.kg, PILOT)
    if args.pilot:
        publish(args.out / "pilot.json.gz", encoded(control), allow_identical=True)
        return
    require(saved == encoded(control), "Saved pilot does not reproduce")
    full = checked_report(args.root, args.kg, None)
    require([r for r in full["rows"] if r["ordinal"] == PILOT] == control["rows"]
            and all(full["records"][k] == v for k, v in control["records"].items()), "Pilot changed in full")
    content = encoded(full)
    summary = identifier_summary(full)
    triples = "ordinal\toccurrence_id\trow_sha256\n" + "".join(
        f"{r['ordinal']}\t{r['occurrence_id']}\t{r['row_sha256']}\n" for r in full["rows"])
    summary.update(predicate=PREDICATE, inputs=full["inputs"], pilot_sha256=digest(saved),
                   full_sha256=digest(content), triples_sha256=digest(triples.encode()), scientific_reviews_added=0)
    publish(args.out / "full.json.gz", content, allow_identical=True)
    publish(args.out / "physical-triples.tsv", triples.encode(), allow_identical=True)
    publish(args.out / "summary.json", encode(summary), allow_identical=True)


if __name__ == "__main__":
    main()
