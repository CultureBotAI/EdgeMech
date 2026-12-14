"""Append aggregate native aerotolerance citation roles to the two 1,114 DOI rosters.

Inputs: authenticated 161-column source roster and two physical DOI candidate
tables. Output: one complete or pilot TSV with 56 additional columns. 2026-12-14.
"""

import argparse
import csv
from pathlib import Path

from compare_bacdive_aerobe_pairs_1111_20261213 import COUNTS, GROUPS, increments, staged_output
from compare_structured_product_pairs_1111_20261213 import pair
from rebase_oxygen_citation_download_1113_20261214 import layer_cells, table

PRIOR = "bacdive-facultative-aerobe-coverage-1114-20261214"
PRIOR_SHA = {"registered": "cb8ce591db4556e621f38bc9d7e90453f63b6d3f9f12f48abc78d125b20aa483",
             "publisher-inclusive": "57520581016cbf6bbd0765ab50512677083d1498d55b0fbb204c72abe5a88f0c"}
PAIRS = {"aerotolerant": "2d68b1e767bf1e7c7554a33e4241cdb95437df8c7651a416e45ba6e61df98826",
         "microaerotolerant": "d1c457b8ac0c9018fd5cd769fa22082bae283944cfee6925fdf52f7e744f3cc5"}
PILOT = "10.1099/ijsem.0.002936"


def agreement_counts(rows, seen):
    qualified = []
    for row in rows:
        if row["reference_status"] != "same_doi_on_all_references":
            continue
        key = pair(row, row["doi"])
        if key in seen:
            raise ValueError("Duplicate physical DOI agreement across the selected layers")
        seen.add(key)
        qualified.append({**row, **{group: int(row[group]) for group in GROUPS}})
    return {row[0]: row[1:] for row in increments(qualified)}


def materialize(evidence, pairs_dir, roster, dest, pilot):
    seen = set()
    counts = {layer: agreement_counts(table(pairs_dir / layer / "full-overlap/candidate-pairs.tsv", sha), seen)
              for layer, sha in PAIRS.items()}
    required = {PILOT} if pilot else {doi for layer in counts.values() for doi in layer}
    prior = table(evidence / PRIOR / roster / "by-doi.tsv", PRIOR_SHA[roster])
    extra = [f"{layer}_{name}_{group}" for layer in PAIRS for group in GROUPS
             for name in (*COUNTS, "signed_union", "union_with_li_candidates")]
    zeros = [0] * (len(COUNTS) * len(GROUPS))
    with staged_output(dest) as staged, staged.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*prior.fieldnames, *extra], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in prior:
            doi = row["doi"]
            if pilot and doi != PILOT:
                continue
            required.discard(doi)
            for layer, by_doi in counts.items():
                row.update(layer_cells(row, by_doi.get(doi, zeros), layer))
            writer.writerow(row)
        if required:
            raise ValueError("Missing source DOI in the predecessor roster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--pair-dir", type=Path, required=True)
    parser.add_argument("--roster", choices=PRIOR_SHA, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    materialize(args.evidence, args.pair_dir, args.roster, args.out, args.pilot)
