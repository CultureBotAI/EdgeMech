"""Append the native General temperature-class DOI counts to both 1,115 rosters.

Inputs: authenticated 217-column roster and signed per-key cohort increments.
Output: full 257-column TSV or a one-DOI control. EdgeMech, 2026-12-14.
"""

import argparse
import csv
from pathlib import Path

from compare_bacdive_aerobe_pairs_1111_20261213 import GROUPS, staged_output
from compare_temperature_keyword_citations_1115 import COUNTS
from rebase_oxygen_citation_download_1113_20261214 import table

PRIOR = "bacdive-aerotolerance-doi-coverage-1115-20261214"
PREFIX_PINS = {"registered": "ede893ceb51e7e59a8f57f6b89013238cb0b213d397212ef874f2b01f80d27bf",
               "publisher-inclusive": "235f54c460b9f3309ab8eb6d8a07b4019e2dda904461b49e82d79fae848d7d3a"}
DELTA_SHA = "e2eabdd151009876e108d193a4676c8c49b0a64e40f2a123e7fafdc4a4afea55"
PILOT_DOI = "10.1099/ijsem.0.003528"


def new_cells(row, counts):
    values = {}
    for group in GROUPS:
        for name in COUNTS:
            values[f"temperature_{name}_{group}"] = int(counts.get(f"{name}_{group}", 0))
        for family, increment in (("signed_union", "additional_to_signed"),
                                  ("union_with_li_candidates", "additional_to_signed_and_li")):
            values[f"temperature_{family}_{group}"] = (
                int(row[f"microaerotolerant_{family}_{group}"]) + values[f"temperature_{increment}_{group}"])
    return values


def materialize(evidence, delta, roster, dest, pilot):
    increments = {row["doi"]: row for row in table(delta, DELTA_SHA)}
    prior = table(evidence / PRIOR / roster / "by-doi.tsv", PREFIX_PINS[roster])
    extra = [f"temperature_{name}_{group}" for group in GROUPS
             for name in (*COUNTS, "signed_union", "union_with_li_candidates")]
    required = {PILOT_DOI} if pilot else set(increments)
    with staged_output(dest) as staged, staged.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*prior.fieldnames, *extra], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in prior:
            doi = row["doi"]
            if pilot and doi != PILOT_DOI:
                continue
            required.discard(doi)
            writer.writerow({**row, **new_cells(row, increments.get(doi, {}))})
        if required:
            raise ValueError("Source DOI missing from predecessor roster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--delta", type=Path, required=True)
    parser.add_argument("--roster", choices=PREFIX_PINS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    materialize(args.evidence, args.delta, args.roster, args.out, args.pilot)
