"""Check the Cibrario D-xylose panel for September original 295121, EdgeMech, 2026-12-10.

Inputs: pinned PDF, #685 accession crosswalk, verified MetaTraits source tables.
Output: experimental and predicted growth for accession-matched panel rows.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

from crosswalk_oeni_growth_panel_20261210 import (
    LACTOSE,
    PAPER,
    paper_accessions,
    pinned_bytes,
    read_table,
)

CROSSWALK = "0fefab92ccf4a05147b9a03bd4e4ae97f9549a738c5ac1f67534879479a836bf"
XYLOSE = "44992a20cb8de3947c072c1beac559dba41d01d80ec9f0d72c5bba163c1cd7f9"


def measured_rows(pdf):
    accessions = paper_accessions(pdf)
    data = pinned_bytes(pdf, PAPER)
    pages = (
        subprocess.run(
            ["pdftotext", "-layout", "-f", "3", "-l", "4", "-", "-"],
            input=data,
            capture_output=True,
            check=True,
        )
        .stdout.decode()
        .split("\f")
    )
    names = [line.split()[1] for line in pages[0].splitlines() if re.match(r"^[ABC]\s", line)]
    rows = [line for line in pages[1].splitlines() if re.match(r"^[ABC]\s", line)]
    if len(names) != len(rows) or len(rows) != len(accessions):
        raise ValueError("Strain, chromosome and measurement columns differ in length")
    (header,) = [line for line in pages[1].splitlines() if line.startswith("Branch(1)")]
    start, end = header.index("Xylose"), header.index("Raffinose")
    result = {}
    for name, row, accession in zip(names, rows, accessions):
        cell = row[start:end].strip()
        if cell not in {"1", ""}:
            raise ValueError(f"Unexpected xylose cell for {accession}")
        result[accession] = {"printed_strain_label": name, "growth_positive": cell == "1"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("paper", "crosswalk", "lactose", "xylose"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--only-panel-accession", help="Verify one of the accession-matched paper rows")
    args = parser.parse_args()
    table = measured_rows(args.paper)
    linked = json.loads(pinned_bytes(args.crosswalk, CROSSWALK))["matches"]
    if args.only_panel_accession is not None:
        linked = [row for row in linked if row["paper_accession"] == args.only_panel_accession]
        if len(linked) != 1:
            raise ValueError("The selected accession does not have exactly one verified panel match")
    predicted = read_table(args.xylose, XYLOSE, "growth: D-xylose")
    if predicted.keys() != read_table(args.lactose, LACTOSE, "growth: lactose").keys():
        raise ValueError("Current D-xylose and authenticated crosswalk source records differ")
    by_accession = {
        key[1]: sign for key, sign in predicted.items() if key[0] == "Traitar:proGenomes3"
    }
    matched = [
        {
            **table[row["paper_accession"]],
            "paper_accession": row["paper_accession"],
            "assembly": row["assembly"],
            "predicted_positive": by_accession[row["assembly"]],
        }
        for row in linked
    ]
    print(
        json.dumps(
            {
                "ordinal": 295121,
                "paper_sha256": PAPER,
                "xylose_sha256": XYLOSE,
                "crosswalk_sha256": CROSSWALK,
                "selected_panel_accession": args.only_panel_accession,
                "paper_members": len(table),
                "paper_positive": sum(row["growth_positive"] for row in table.values()),
                "predicted_records": len(predicted),
                "predicted_positive": sum(predicted.values()),
                "matched": matched,
                "scientific_reviews_added": 0,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
