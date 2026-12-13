"""Check diagnostic taxon routes for September GTDB–MetaTraits degradation rows.

Inputs: frozen graph, producer nodes, diagnostics, raw summaries and the two
full position tables from PR 1710. Outputs: private candidate and ordinal tables
plus aggregate counts. EdgeMech source-review continuation, 2026-12-13.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from check_gtdb_degradation_sources import (
    SOURCE,
    endpoint_names,
    group_rows,
    signing,
    substrate_spellings,
)

PINS = {
    "release": (
        "data/merged/20260929/merged-kg_edges.tsv",
        "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a",
    ),
    "nodes": (
        "data/transformed/metatraits_gtdb/nodes.tsv",
        "e276a8f7422334cf341f29475ea15e9dbdf94c6689cda86cf727bd029d8393f9",
    ),
    "diagnostics": (
        "data/transformed/metatraits_gtdb/indeterminate_traits.jsonl",
        "50f6c9afb955a0a35cfd731663e5b35b314ebf966bc989ea740a10d095b5cc48",
    ),
    "native": (
        "data/raw/gtdb_species_summary.jsonl.gz",
        "cb2fa59208200105a9473b792c94a45ae41abc24583a37eeaec4c5e4c3d84a63",
    ),
}
VIEWS = {
    "full-positions.tsv": "9d962839ffcfd31c3fd5c4f16fa173c21147a7e80973595011346ca00a483842",
    "supplier-nodes/full-positions.tsv": "5ba07889ffb2707b73b29c1dd768d1d37ff995eb23dafcc69487da222d968d24",
}


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prior_coordinates(prior_dir):
    combined = defaultdict(set)
    for name, expected_hash in VIEWS.items():
        content = (prior_dir / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected_hash:
            raise ValueError(f"Wrong complete prior table: {name}")
        for row in csv.DictReader(io.StringIO(content.decode()), delimiter="\t"):
            if row["comparison"] == "corroborated":
                combined[int(row["ordinal"])].add(
                    (int(row["native_line"]), int(row["native_summary_index"]))
                )
    return combined


def observed_routes(path):
    witnesses = defaultdict(dict)
    with path.open("rb") as source:
        for line, raw in enumerate(source, 1):
            diagnostic = json.loads(raw)
            if diagnostic["primary_knowledge_source"] != SOURCE:
                raise ValueError(f"Unexpected source in diagnostic line {line}")
            name, subject = diagnostic["tax_name"], diagnostic["resolved_taxon"]
            if not isinstance(name, str) or not name or not isinstance(subject, str) or not subject:
                raise ValueError(f"Missing diagnostic mapping at {line}")
            witnesses[name].setdefault(subject, line)
    return witnesses


def scan_native(path, routes, labels, targets, writer):
    counts = Counter()
    ambiguous = Counter()
    compatible = defaultdict(set)
    selected_subjects = {subject for subject, _ in targets}
    with gzip.open(path, "rb") as source:
        for line, raw in enumerate(source, 1):
            species = json.loads(raw, parse_float=Decimal)
            routes_for_name = routes.get(species["tax_name"], {})
            observed = selected_subjects.intersection(routes_for_name)
            if not observed:
                continue
            for i, item in enumerate(species["summaries"]):
                if not item["name"].startswith("degradation: "):
                    continue
                objects = labels.get(item["name"].removeprefix("degradation: "), set())
                for subject in sorted(observed):
                    for obj in sorted(objects):
                        for ordinal, pct in targets.get((subject, obj), ()):
                            if len(objects) != 1 or len(routes_for_name) != 1:
                                result = "ambiguous_route"
                                ambiguous[ordinal] += 1
                            else:
                                counts[ordinal] += 1
                                result = signing(item, pct)
                                if result == "corroborated":
                                    compatible[ordinal].add((line, i))
                            writer.writerow((ordinal, line, i, routes_for_name[subject], result))
    return counts, ambiguous, compatible


def run(kg_root, prior_dir, out, pilot):
    paths = {}
    for role, (name, expected) in PINS.items():
        path = kg_root / name
        if file_digest(path) != expected:
            raise ValueError(f"Frozen input differs: {role}")
        paths[role] = path
    prior = prior_coordinates(prior_dir)
    _, release = group_rows(
        paths["release"], 57204, "049e99339842ea369bd65cc2c15b3565c7b5e8c84640c57e381b8614cc98e4f5"
    )
    labels = defaultdict(set)
    for obj, names in endpoint_names(paths["nodes"], {row[1] for row in release}).items():
        for name in substrate_spellings(*names):
            labels[name].add(obj)
    targets = defaultdict(list)
    for row, ordinals in release.items():
        for ordinal in ordinals:
            if not pilot or ordinal == 57203:
                targets[row[:2]].append((ordinal, Decimal(row[2])))
    routes = observed_routes(paths["diagnostics"])
    observed_ids = {subject for ids in routes.values() for subject in ids}
    # The completion summary is written last. A fresh directory is required for each run.
    out.mkdir()
    candidate_path = out / "candidates.tsv"
    with candidate_path.open("x") as table:
        writer = csv.writer(table, delimiter="\t", lineterminator="\n")
        writer.writerow(
            ("ordinal", "native_line", "summary_index", "diagnostic_name_to_id_line", "comparison")
        )
        counts, ambiguous, compatible = scan_native(
            paths["native"], routes, labels, targets, writer
        )
    coords = compatible.get(57203, set())
    with candidate_path.open() as stream:
        controls = [
            (row["native_line"], row["summary_index"], row["comparison"])
            for row in csv.DictReader(stream, delimiter="\t")
            if row["ordinal"] == "57203"
        ]
    if controls != [
        ("14418", "67", "negative_majority_not_established"),
        ("14422", "105", "corroborated"),
        ("14438", "14", "corroborated"),
    ] or coords != {(14422, 105), (14438, 14)}:
        raise ValueError("The source and two alternative control routes failed")
    totals = Counter()
    transitions = defaultdict(Counter)
    position_path = out / "positions.tsv"
    with position_path.open("x") as table:
        writer = csv.writer(table, delimiter="\t", lineterminator="\n")
        writer.writerow(
            (
                "ordinal",
                "has_observed_taxon",
                "candidate_items",
                "ambiguous_items",
                "compatible_items",
                "prior_agreeing_items",
                "prior_agreeing_items_reproduced",
            )
        )
        rows = sorted(
            (ordinal, sub) for (sub, _), entries in targets.items() for ordinal, _ in entries
        )
        for ordinal, sub in rows:
            before = prior.get(ordinal, set())
            after = compatible.get(ordinal, set())
            writer.writerow(
                (
                    ordinal,
                    int(sub in observed_ids),
                    counts[ordinal],
                    ambiguous[ordinal],
                    len(after),
                    len(before),
                    len(before & after),
                )
            )
            category = ("zero", "one", "multiple")[min(len(after), 2)]
            totals[category] += 1
            transitions[str(len(before))][category] += 1
    result = {
        "mode": "pilot" if pilot else "full",
        "physical_originals": len(rows),
        "native_names_with_diagnostic_routes": len(routes),
        "native_names_with_multiple_diagnostic_taxa": sum(len(ids) > 1 for ids in routes.values()),
        "compatible_native_item_counts": totals,
        "by_number_of_distinct_previously_agreeing_items": transitions,
        "control_compatible_coordinates": sorted(coords),
        "positions_sha256": file_digest(position_path),
        "candidates_sha256": file_digest(candidate_path),
    }
    (out / "summary.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg-root", type=Path, required=True)
    parser.add_argument("--prior-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    run(args.kg_root, args.prior_dir, args.out, args.pilot)
