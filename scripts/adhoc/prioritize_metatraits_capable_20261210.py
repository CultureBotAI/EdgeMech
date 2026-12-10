"""Prioritize September MetaTraits capable-of range failures by signed source family.

Read the reviewed EdgeMech #669 aggregate and the KG-Microbe #2181 METPO TSV.
Write a reproducible one-predicate or full aggregate, preserving original multiplicity.
"""

import argparse
import csv
import io
from collections import Counter, defaultdict
from pathlib import Path

from compare_signed_gram_models_20261210 import checked
from count_metatraits_accession_endpoints_20261209 import authenticated_json, require
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

RANGES = "ed32acc8229ecd25c18be0ec81c1ebed1e51152ce242469c947fef9448c04bfb"
PROPERTIES = "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63"
SOURCES = ("infores:metatraits", "infores:gtdb-metatraits")
CHEMICAL = "biolink:ChemicalEntity"
PARENT = "METPO:2000001"
CANARY = "METPO:2000033"
ADDRESSED = {
    "ammonification": 2171,
    "growth": 2173,
    "electron acceptor": 2181,
}
BUCKETS = (
    "chemical_only_fail",
    "chemical_with_other_labels_fail",
    "other_known_fail",
    "unknown",
    "pass",
)


def property_index(data):
    rows = csv.DictReader(io.StringIO(data.decode()), delimiter="\t")
    properties = {row["ID"]: row for row in rows if row["TYPE"] == "owl:ObjectProperty"}
    parent = properties[PARENT]
    require(
        parent["DOMAIN"] == "microbe" and parent["RANGE"] == "chemical entity",
        "Unexpected source parent",
    )
    members = {}
    families = defaultdict(dict)
    for pred, row in properties.items():
        sign = row["assay outcome"]
        if row["parent property"] != parent["label"] or sign not in {"+", "-"}:
            continue
        synonyms = row["synonym property and value TUPLES"].split("|")
        terms = []
        for term in synonyms:
            prefix = "oboInOwl:hasRelatedSynonym '"
            require(
                term.startswith(prefix) and term.endswith("'"), f"Unexpected synonym for {pred}"
            )
            terms.append(term[len(prefix) : -1])
        family = "|".join(terms)
        require(sign not in families[family], f"Ambiguous sign for {family}")
        families[family][sign] = {"id": pred, "label": row["label"]}
        members[pred] = (family, sign)
    return parent, members, families


def outcome(group):
    result = group["range"]
    require(result in {"pass", "fail", "unknown"}, "Unknown range result")
    if result != "fail":
        return result
    cells = group["raw_object_category_cells"]
    require(group["node_resolution"] == "unique" and len(cells) == 1, "Unresolved node marked fail")
    labels = cells[0].split("|")
    if CHEMICAL not in labels:
        return "other_known_fail"
    return "chemical_only_fail" if len(labels) == 1 else "chemical_with_other_labels_fail"


def summarize(counts):
    return {
        **{key: counts[key] for key in BUCKETS},
        "confirmed_fail": sum(counts[key] for key in BUCKETS[:3]),
        "total": sum(counts.values()),
    }


def report(ranges, index, predicate=None):
    parent, members, families = index
    details = []
    totals = defaultdict(Counter)
    per_family = defaultdict(Counter)
    by_sign = defaultdict(Counter)
    outside = Counter()
    for group in ranges["groups"]:
        pred = group["native_predicate"]
        source = group["source"]
        if source not in SOURCES or (predicate is not None and pred != predicate):
            continue
        count = group["count"]
        if pred not in members:
            outside[group["range"]] += count
            continue
        family, sign = members[pred]
        disposition = "addressed_in_producer_pr" if family in ADDRESSED else "remaining"
        bucket = outcome(group)
        totals[disposition][bucket] += count
        per_family[family][bucket] += count
        by_sign[family, sign][bucket] += count
        details.append(
            {
                "family": family,
                "source": source,
                "predicate": pred,
                "sign": sign,
                "raw_object_category_cells": group["raw_object_category_cells"],
                "range": group["range"],
                "classification": bucket,
                "count": count,
            }
        )
    require(bool(details), "Empty selected cohort")
    ranked = sorted(per_family, key=lambda f: (-summarize(per_family[f])["confirmed_fail"], f))
    family_rows = []
    for family in ranked:
        properties = {}
        for sign in ("+", "-"):
            properties[sign] = {
                **families[family][sign],
                **summarize(by_sign[family, sign]),
            }
        family_rows.append(
            {
                "family": family,
                "producer_pr": ADDRESSED.get(family),
                "signed_properties": properties,
                **summarize(per_family[family]),
            }
        )
    return {
        "format": "edgemech-metatraits-capable-priority/v1",
        "input_sha256": {"range_report_669": RANGES, "metpo_properties": PROPERTIES},
        "release_sources": ranges["sources"],
        "relation_range_selector": ranges["selector"],
        "sources": list(SOURCES),
        "selected_predicate": predicate,
        "source_parent": {key: parent[key] for key in ("ID", "label", "DOMAIN", "RANGE")},
        "chemical_families": family_rows,
        "chemical_totals": {
            k: summarize(totals[k]) for k in ("remaining", "addressed_in_producer_pr")
        },
        "outside_signed_chemical_parent": {k: outside[k] for k in ("pass", "fail", "unknown")},
        "source_predicate_category_counts": details,
        "scientific_assessments_added": 0,
        "formal_credits_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ranges", required=True, type=Path)
    parser.add_argument("--properties", required=True, type=Path)
    parser.add_argument(
        "--verified-canary",
        type=Path,
        help="Run the full scope after matching the saved single predicate",
    )
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    ranges = authenticated_json(args.ranges, RANGES)
    index = property_index(checked(args.properties, PROPERTIES))
    data = encoded(report(ranges, index, CANARY))
    if args.verified_canary:
        require(
            args.verified_canary.read_bytes() == data,
            "Canary differs from complete one-predicate replay",
        )
        data = encoded(report(ranges, index))
    save_once(args.out, data)
    require(args.out.read_bytes() == data, "Saved output differs")
    print(digest(data))


if __name__ == "__main__":
    main()
