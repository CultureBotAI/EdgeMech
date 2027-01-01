"""Reconcile native and compiler article reach for the EdgeMech coverage audit, 2026-12-14.

Inputs are the pinned 1137 native/compiled baseline, 1144 increment, and full
1188 Figshare worksheet. The optional strain panels use type-alias and actinobacterial
evidence at cutoff 1188 and shared Maribacter deposits at cutoff 1189.
The 1191 option also includes the paired type-publication evidence.
The Antarctic option adds a separately checked type series to the frozen 1191
comparison. The status column retains the historical worksheet cutoff.
Write per-work totals, source pairs or the integrated worksheet as TSV.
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
from verify_compiled_accession_worksheet_20261214 import expected_row

BASELINE = "compiler-and-native-original-work-reach-1137-20261214/full/per-work-reach.tsv.gz"
SHEET = "figshare-four-strain-citation-worksheet-1188-20261214/originals.tsv.gz"
TYPE_ALIASES = "figshare-attested-type-aliases-1188-20261214/full/originals.tsv"
TYPE_ALIAS_SHA = "bb27332280d55dbe98abe8ecac84aa7fa4ed99c5b0245033fc51bba473c97ca3"
ALL_STRAIN_PANELS = {
    TYPE_ALIASES: TYPE_ALIAS_SHA,
    "figshare-actinobacterial-type-citations-1188-20261214/full/originals.tsv": "b33c394f272e2ba55e52bf40503b745f08264994499ebdb4b744bab873b2a413",
    "maribacter-5604-shared-deposit-identifiers-1189-20261214/originals.tsv": "8c111d8873b31a41ce8ab357361b83802daa2ab6f464906ce14103d110219bcc",
}
PAIRED_TYPE_STUDIES = {
    "figshare-agromyces-source-citations-1191-20261214/full/originals.tsv": "a69a9ced36b73623b3e498da7d3412dec9506b148e88d78b73babd1f0f1a6a12",
}
ANTARCTIC_TYPE_SERIES = {
    "figshare-antarctic-type-citation-series-1191-20261214/adjudicated-full/originals.tsv": "0ed4a855b92d1d6d0e8a2b206f9d6590b41b28f4018ddd3e14853ddf2129be3a",
}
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


def type_series_article(row, evidence):
    """Keep an article identified from a corrected citation separate from its printed cell."""
    identified = row["independently_identified_article_work"]
    printed = row["deposited_article_cell"].strip().casefold()
    roster_match = evidence["printed_doi_roster_work"]
    interpretation = evidence["citation_interpretation"]
    if not printed or not identified or identified != row["dataset_citation_work"]:
        raise ValueError("Expected one identified type article and its deposited citation")
    if interpretation == "printed_doi_and_type_article_corroborated":
        if printed != identified or roster_match != identified:
            raise ValueError("The printed type article and its roster match disagree")
    elif interpretation == "reconstructed_spelling":
        if printed == identified or roster_match:
            raise ValueError(
                "A reconstructed type article requires a distinct, unmatched printed cell"
            )
    else:
        raise ValueError(f"Unrecognized article interpretation: {interpretation}")
    return {**row, "interpretation": interpretation, "whole_cell_roster_work": roster_match}


def integrated_sheet(root, source_files):
    additions = {}
    for name in source_files:
        for entry in rows(root / name):
            key = identity(entry)
            if key in additions:
                raise ValueError(f"Repeated strain evidence for {key}")
            additions[key] = entry
    for row in rows(root / SHEET):
        entry = additions.pop(identity(row), None)
        if entry is not None:
            same_fields = (
                "family",
                "field_pointers",
                "compiler_work",
                "compiler_qualified",
                "compiler_conditional",
            )
            if row["bacdive_ids"] != entry["bacdive_id"] or any(
                row[field] != entry[field] for field in same_fields
            ):
                raise ValueError(f"Different source or phenotype field for {row['ordinal']}")
            row = expected_row(row, entry)
            if "citation_interpretation" in entry:
                row = type_series_article(row, entry)
        yield row
    if additions:
        raise ValueError(f"Strain evidence outside the original worksheet: {list(additions)}")


def audited_pairs(worksheet, previous, increment, ordinal):
    for row in worksheet:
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
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument(
        "--include-type-aliases",
        action="store_true",
        help="include additional strain identities supported by deposited and primary evidence",
    )
    sources.add_argument(
        "--all-strain-panels",
        action="store_true",
        help="include the type-alias, actinobacterial and Maribacter source comparisons",
    )
    sources.add_argument(
        "--strain-panels-through-1191",
        action="store_true",
        help="include the earlier strain panels and the paired type-publication comparisons at 1191",
    )
    sources.add_argument(
        "--include-antarctic-type-series",
        action="store_true",
        help="extend the 1191 strain panels with the Antarctic type series using historical status",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--worksheet", action="store_true", help="write the full per-original worksheet"
    )
    mode.add_argument(
        "--pairs", action="store_true", help="write row-level Figshare source evidence"
    )
    args = parser.parse_args()
    if args.ordinal is not None and not args.pairs:
        parser.error("--ordinal requires --pairs")
    panels = {}
    if args.include_antarctic_type_series:
        panels = {**ALL_STRAIN_PANELS, **PAIRED_TYPE_STUDIES, **ANTARCTIC_TYPE_SERIES}
    elif args.strain_panels_through_1191:
        panels = {**ALL_STRAIN_PANELS, **PAIRED_TYPE_STUDIES}
    elif args.all_strain_panels:
        panels = ALL_STRAIN_PANELS
    elif args.include_type_aliases:
        panels = {TYPE_ALIASES: TYPE_ALIAS_SHA}
    with verified_sources(args.evidence, {**INPUTS, **panels}) as root:
        worksheet = list(integrated_sheet(root, panels))
        if args.worksheet:
            output = csv.DictWriter(
                sys.stdout, fieldnames=list(worksheet[0]), delimiter="\t", lineterminator="\n"
            )
            output.writeheader()
            output.writerows(worksheet)
            return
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
        pairs = audited_pairs(worksheet, previous, confirmed, args.ordinal)
        writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
        if args.pairs:
            writer.writerow(PAIR_HEADER)
            writer.writerows(pairs)
        else:
            writer.writerows(work_rows(root, pairs, added))


if __name__ == "__main__":
    main()
