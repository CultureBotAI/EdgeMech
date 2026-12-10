"""Read the Table 1 sucrose column and compare accession labels to #693 (2026-12-10).

Inputs: frozen article PDF and independently checked accession/label comparison.
Output: private experimental signs only, with separate complete and matched counts.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from check_oeni_xylose_panel_20261210 import annotated_names
from crosswalk_oeni_growth_panel_20261210 import PAPER, paper_accessions, pinned_bytes
from prepare_bacdive_citation_20261208 import save_once

ALIGNMENT = "86052ec50dcdd08eccd2238de68fb94a32f682c56d31bfba0c2c6841cbb7751b"
PILOT = "810f396548068dd71135476d44f8951e51955b9b3c2e7ed36cc673627f0d4d57"


def read_cell(line, start):
    cell = line[start:].strip()
    if cell not in {"", "1"}:
        raise ValueError("Unexpected symbol or another column after sucrose")
    return cell == "1"


def run(args):
    previous = json.loads(pinned_bytes(args.alignment, ALIGNMENT))
    if args.pilot:
        pilot = json.loads(pinned_bytes(args.pilot, PILOT))
    stored = {r["paper_accession"]: r for r in previous["matched"]}
    if (
        len(stored) != len(previous["matched"])
        or len(stored) != 37
        or previous["paper_sha256"] != PAPER
    ):
        raise ValueError("Unexpected accession-matched source population")
    pdf = pinned_bytes(args.pdf, PAPER)
    accessions = paper_accessions(args.pdf)

    def page(option):
        return subprocess.run(
            ["pdftotext", "-f", "3", "-l", "3", option, "-", "-"],
            input=pdf,
            capture_output=True,
            check=True,
        ).stdout

    lines = page("-layout").decode().splitlines()
    annotations = annotated_names(page("-bbox-layout"))
    (header,) = [line for line in lines if line.startswith("Branch(1)")]
    if header.split()[-2:] != ["Fructose", "Sucrose"]:
        raise ValueError("Unexpected Table 1 terminal column")
    start = header.index("Sucrose")
    (numerator,) = [line[start:].strip() for line in lines if line.lstrip().startswith("total/41 ")]
    (percent,) = [line[start:].strip() for line in lines if line.lstrip().startswith("Total (%)")]
    if (numerator, percent) != ("9", "22%"):
        raise ValueError("Unexpected printed sucrose totals")
    physical = [line for line in lines if re.match(r"^[ABC]\s", line)]
    if len(physical) != len(accessions) or not stored.keys() <= set(accessions):
        raise ValueError("Table 1 row identity changed")
    rows = []
    for accession, line in zip(accessions, physical, strict=True):
        if args.accession and accession != args.accession:
            continue
        label_raw = line.split()[1]
        label, footnote = annotations.get(label_raw, (label_raw, None))
        entry = {
            "paper_accession": accession,
            "printed_strain_label": label,
            "strain_footnote": footnote,
            "sucrose_positive": read_cell(line, start),
        }
        match = stored.get(accession)
        if match:
            if label != match["printed_strain_label"] or footnote != match["strain_footnote"]:
                raise ValueError("Strain label disagrees with checked accession alignment")
            entry["assembly"] = match["assembly"]
        rows.append(entry)
    report = {
        "pdf_sha256": PAPER,
        "alignment_sha256": ALIGNMENT,
        "table_page": 3,
        "printed_positive": 9,
        "printed_denominator": 41,
        "printed_percent": 22,
        "rows": rows,
    }
    if args.accession:
        if len(rows) != 1 or "assembly" not in rows[0]:
            raise ValueError("Canary must identify exactly one accession-matched row")
    else:
        if any(r not in rows for r in pilot["rows"]):
            raise ValueError("Full panel disagrees with the checked pilot")
        matched = [r for r in rows if "assembly" in r]
        if len(rows) != 41 or sum(r["sucrose_positive"] for r in rows) != 9 or len(matched) != 37:
            raise ValueError("The table does not reproduce the printed and source totals")
        report["matched_positive"] = sum(r["sucrose_positive"] for r in matched)
        report["matched_negative"] = len(matched) - report["matched_positive"]
    data = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Persisted table readback changed")
    print(hashlib.sha256(data).hexdigest(), len(rows))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("pdf", "alignment", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--accession")
    mode.add_argument("--pilot", type=Path)
    run(cli.parse_args())
