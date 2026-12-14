"""Reconcile native and compiler article reach for the EdgeMech coverage audit, 2026-12-14.

Inputs are the pinned 1137 native/compiled baseline, 1144 increment, and the full
1188 Figshare worksheet. Write either the per-work totals or the source pairs as TSV.
An optional ordinal selects a single original in the source-pair output.
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from compiled_article_citations_20261214 import (
    ADDITIONAL,
    PINS,
    PRIOR,
    identity,
    rows,
    verified_sources,
)

BASELINE = "compiler-and-native-original-work-reach-1137-20261214/full/per-work-reach.tsv.gz"
SHEET = "figshare-four-strain-citation-worksheet-1188-20261214/originals.tsv.gz"
INPUTS = {
    BASELINE: "484f26a71da23a59be06121c9b6c6bc662bafdd82a0c572bfe49d8d097521a4b",
    PRIOR: PINS[PRIOR],
    ADDITIONAL: PINS[ADDITIONAL],
    SHEET: "02891ef30f52aaaae66999b19cd400db75565ec4fb8611d51fe04385b1583b57",
}
PAIR_HEADER = (
    "ordinal",
    "occurrence_id",
    "row_sha256",
    "work",
    "dataset_row",
    "interpretation",
    "dataset_citation",
    "independently_identified",
    "candidate_only",
    "native_lines",
    "prior_compiler_1137",
    "confirmed_citation_1144",
    "qualified_source_field",
)


def audited_pairs(root, previous, increment, ordinal):
    for row in rows(root / SHEET):
        original = identity(row)
        if ordinal is not None and original[0] != ordinal:
            continue
        cited = row["dataset_citation_work"]
        identified = row["independently_identified_article_work"]
        candidate = row["candidate_only"]
        for work in sorted({cited, identified, candidate} - {""}):
            key = (*original, work)
            is_candidate = work == candidate
            native_lines, qualified = "", ""
            for role, value in (("citation", cited), ("identified", identified)):
                if work != value:
                    continue
                lines = row[f"{role}_native_lines"]
                field = row[f"{role}_field_qualified"]
                if qualified and (lines, field) != (native_lines, qualified):
                    raise ValueError(f"Conflicting evidence for shared roles: {key}")
                prior = bool(row[f"{role}_prior_compiler_routes"])
                if prior != (key in previous):
                    raise ValueError(f"Prior compiler routes disagree: {key}")
                if prior and bool(lines) != previous[key]:
                    raise ValueError(f"Prior native overlap disagrees: {key}")
                native_lines, qualified = lines, field
            yield (
                *original,
                work,
                row["dataset_row"],
                row["interpretation"],
                int(work == cited),
                int(work == identified),
                int(is_candidate),
                native_lines,
                int(key in previous),
                int(key in increment),
                qualified,
            )


def work_rows(root, pairs, increment):
    counts = defaultdict(Counter)
    for key, native in increment.items():
        work = key[-1]
        counts[work]["increment"] += 1
        counts[work]["increment_non_native"] += int(not native)
    for pair in pairs:
        row = dict(zip(PAIR_HEADER, pair, strict=True))
        count = counts[row["work"]]
        if row["candidate_only"]:
            count["candidates"] += 1
            continue
        count["cited"] += row["dataset_citation"]
        count["identified"] += row["independently_identified"]
        count["both"] += int(bool(row["dataset_citation"] and row["independently_identified"]))
        if row["prior_compiler_1137"] or row["confirmed_citation_1144"]:
            continue
        count["extra"] += 1
        count["extra_non_native"] += int(not row["native_lines"])
    yield (
        "work",
        "native_originals",
        "compiler_1137",
        "compiler_1144",
        "native_or_compiler_1144",
        "figshare_cited",
        "figshare_identified",
        "figshare_both_roles",
        "figshare_candidate_only",
        "additional_source_pairs_since_1144",
        "additional_union_pairs_since_1144",
        "all_source_pairs_1188",
        "native_or_source_pairs_1188",
    )
    for old in rows(root / BASELINE):
        work = old["publication_work"]
        count = counts.pop(work, Counter())
        compiler = int(old["compiler_originals"])
        at_1144 = compiler + count["increment"]
        union = int(old["union_originals"]) + count["increment_non_native"]
        yield (
            work,
            old["native_context_originals"],
            compiler,
            at_1144,
            union,
            count["cited"],
            count["identified"],
            count["both"],
            count["candidates"],
            count["extra"],
            count["extra_non_native"],
            at_1144 + count["extra"],
            union + count["extra_non_native"],
        )
    if counts:
        raise ValueError(f"Works missing from the pinned baseline: {sorted(counts)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--ordinal", type=int)
    parser.add_argument(
        "--pairs", action="store_true", help="write row-level Figshare source evidence"
    )
    args = parser.parse_args()
    if args.ordinal is not None and not args.pairs:
        parser.error("--ordinal requires --pairs")
    with verified_sources(args.evidence, INPUTS) as root:
        previous = {
            (*identity(r), r["publication_work"]): r["native_context_same_original"] == "1"
            for r in rows(root / PRIOR)
        }
        confirmed = {
            (*identity(r), r["cited_work"]): int(r["cited_native_positions"]) > 0
            for r in rows(root / ADDITIONAL)
            if r["cited_work"]
        }
        added = {key: native for key, native in confirmed.items() if key not in previous}
        pairs = audited_pairs(root, previous, confirmed, args.ordinal)
        writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
        if args.pairs:
            writer.writerow(PAIR_HEADER)
            writer.writerows(pairs)
        else:
            writer.writerows(work_rows(root, pairs, added))


if __name__ == "__main__":
    main()
