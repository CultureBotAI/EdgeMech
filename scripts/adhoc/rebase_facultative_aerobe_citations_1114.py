"""Reconstruct the 161-column 1,114 census export, 2026-12-14.

Inputs: authenticated 1,113 field agreements/exports, physical census snapshots
and updated 133-column prefix. Output: one pilot or complete successor TSV.
"""

import argparse
import csv
from pathlib import Path

from compare_bacdive_aerobe_pairs_1111_20261213 import (
    COHORT_1113,
    COHORT_1113_SHA,
    COUNTS,
    GROUPS,
    staged_output,
)
from rebase_oxygen_citation_download_1113_20261214 import layer_cells, members, score, table

CASE = (3442694, "urn:kg-microbe:occurrence:v1:bcf40fc7bb01be7fefd9756765164f6ea570caeb5eea971aa6c0de2589162f1e",
        "7a784c9352dbcc2db34dc58313c90726b2b2abbb8605af842be5185bb63e7026")
PILOT = "10.1099/ijsem.0.001820"
PRIOR = "bacdive-facultative-aerobe-citation-coverage-1113-20261214"
PAIRS_SHA = "d9934f9421d444158d8f55c14c04f93918835f1f402200ca9d4a5457b33c5d49"
PRIOR_SHA = {"registered": "6f82dabea05e48b6e63f77b9645da8c56949e43aae89f2c60666c3bdfa5a6c98",
             "publisher-inclusive": "6087df68c95b073fc80a67079d5f6a686136e6e36dbfe3d5405650dcc5d64f48"}
CURRENT = "non-subclass-predicate-coverage-1114-20261214/cohort.sqlite"
CURRENT_SHA = "0405eb6845620492c5e85cdedb33f9a1d3d3f5284445a3b89b4ba0f18b0d4f4e"
PREFIX_SHA = {"registered": "f7f0c034b43913f624a41b6377bffc9bc28ca2d92f79635dc351a1b5ebf1cee1",
              "publisher-inclusive": "6148ba1a2f4173db47690a6284fef5455bcae9b1a9950b6904277fb3deef71fe"}


def materialize(root, roster, prefix, destination, pilot):
    previous = members(root, COHORT_1113, COHORT_1113_SHA)
    current = members(root, CURRENT, CURRENT_SHA)
    if current - previous != {("combined", *CASE)} or previous - current:
        raise ValueError("Unexpected physical membership change")
    pairs = table(root / PRIOR / "full-overlap/candidate-pairs.tsv", PAIRS_SHA)
    before, after = score(pairs, previous, current, [], CASE)
    old = table(root / PRIOR / "downloads" / roster / "by-doi.tsv", PRIOR_SHA[roster])
    new = table(prefix, PREFIX_SHA[roster])
    if len(old.fieldnames) != 161 or new.fieldnames != old.fieldnames[:133]:
        raise ValueError("Unexpected predecessor schema")
    missing = {PILOT} if pilot else set(after) | {PILOT}
    zeros = [0] * (len(COUNTS) * len(GROUPS))
    with staged_output(destination) as staged, staged.open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=old.fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for prior, updated in zip(old, new, strict=True):
            key = updated["doi"]
            if prior["doi"] != key:
                raise ValueError("Different DOI keys or order")
            if pilot and key != PILOT:
                continue
            missing.discard(key)
            expected = layer_cells(prior, before.get(key, zeros), "facultative_aerobe")
            if any(prior[name] != value for name, value in expected.items()):
                raise ValueError("Previous physical role projection differs")
            values = layer_cells(updated, after.get(key, zeros), "facultative_aerobe")
            writer.writerow({**updated, **values})
        if missing:
            raise ValueError("Missing selected DOI keys")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--roster", choices=PRIOR_SHA, required=True)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    materialize(args.evidence, args.roster, args.prefix, args.out, args.pilot)
