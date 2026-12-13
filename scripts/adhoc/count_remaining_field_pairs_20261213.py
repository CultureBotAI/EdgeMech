"""Count reviewed and remaining BacDive field-cited original/DOI pairs, 2026-12-13.

For the EdgeMech all-edge coverage audit. Read a sealed census, its v13-style
work summary, the cited field maps and their DOI roster. Print JSON after an
independent per-key reconciliation. An optional single DOI runs the same path.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from compare_field_witness_groups_20261213 import census_rows, field_pairs, pinned, require, rows
from match_field_witnesses_to_records_20261213 import sealed_inputs


def summarize(pairs, roster, expected, census):
    require(roster == expected.keys(), "Witness table and DOI roster differ")
    indexed, qualifying = defaultdict(set), defaultdict(set)
    identities = dict(census)
    for ordinal, occurrence, digest, doi, sufficient in pairs:
        require(doi in roster and ordinal > 0 and sufficient in (0, 1), "Invalid field-map row")
        require(ordinal not in indexed[doi], f"Duplicate original/DOI pair: {ordinal}, {doi}")
        require(
            identities.setdefault(ordinal, (occurrence, digest)) == (occurrence, digest),
            f"Conflicting physical original: {ordinal}",
        )
        indexed[doi].add(ordinal)
        if sufficient:
            qualifying[doi].add(ordinal)

    classes = {
        label: dict(doi_keys=0, indexed_pairs=0, qualifying_pairs=0, in_census=0, outside_census=0)
        for label in ("no_field_candidate", "conditional_only", "untouched", "partial", "complete")
    }
    inside, outside = set(), set()
    for doi in roster:
        evidence = qualifying.get(doi, set())
        eligible_count = len(evidence)
        present = evidence.intersection(census)
        mapped = len(indexed.get(doi, ()))
        require(
            (mapped, eligible_count, len(present)) == expected[doi],
            f"Independent counts differ from the per-work report: {doi}",
        )
        if not mapped:
            label = "no_field_candidate"
        elif not evidence:
            label = "conditional_only"
        elif not present:
            label = "untouched"
        elif len(present) == eligible_count:
            label = "complete"
        else:
            label = "partial"
        row = classes[label]
        row["doi_keys"] += 1
        row["indexed_pairs"] += mapped
        row["qualifying_pairs"] += eligible_count
        row["in_census"] += len(present)
        row["outside_census"] += eligible_count - len(present)
        inside.update(present)
        outside.update(evidence.difference(present))
    return dict(
        by_work=classes,
        qualifying_distinct_originals=len(inside) + len(outside),
        qualifying_distinct_in_census=len(inside),
        qualifying_distinct_outside=len(outside),
        totals={key: sum(row[key] for row in classes.values()) for key in classes["complete"]},
    )


def run(args):
    member = sealed_inputs(args.census, args.handoff_sha256)
    inputs = json.loads(member("field/inputs.json").read_text())
    database, supplement, ledger, holdings = (
        pinned(args.root, inputs[k]) for k in ("map", "supplement", "census", "holdings")
    )
    member(str(ledger.resolve().relative_to(args.census.resolve())))
    _, census = census_rows(ledger)
    roster = set()
    for row in rows(holdings):
        doi = row["doi"]
        if args.only_doi is None or args.only_doi == doi:
            require(doi and doi not in roster, f"Repeated or missing roster key: {doi}")
            roster.add(doi)
    require(roster, "No matching DOI in roster")
    expected = {}
    for row in rows(member("field/full/work-witnesses.tsv.gz")):
        doi = row["doi"]
        if row["scope"] == "all_keys" and (args.only_doi is None or doi == args.only_doi):
            require(doi not in expected, f"Duplicate per-work report: {doi}")
            expected[doi] = tuple(
                int(row[k])
                for k in ("indexed_pairs", "sole_or_all_pairs", "already_enrolled_pairs")
            )
    result = summarize(field_pairs(database, supplement, args.only_doi), roster, expected, census)
    return dict(
        census_originals=len(census),
        handoff_sha256=args.handoff_sha256,
        only_doi=args.only_doi,
        **result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--census", type=Path, required=True)
    parser.add_argument("--handoff-sha256", required=True)
    parser.add_argument("--only-doi")
    print(json.dumps(run(parser.parse_args()), indent=2))
