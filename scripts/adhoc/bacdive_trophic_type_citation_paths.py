"""Reconstruct numbered citation owners of mapped September BacDive trophic types.

Inputs are the pinned September release, supplier, METPO labels, native records
and numbered references. Output is a private pointer-level table. 2026-12-14.
"""

import argparse
import csv
import io
import json
from pathlib import Path

from bacdive_oxygen_citation_paths import values_at
from bacdive_product_citation_coverage_20261213 import checked_bytes
from bacdive_temperature_keyword_citations import SHEET, SHEET_SHA, audit, tag_positions
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output
from verify_bacdive_citation_sidecars_20261208 import nested_entries

PILOT = 3442702
PILOT_DOI = "10.1099/ijsem.0.001820"


def mapped_terms(data):
    rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
    parents = {row["label"]: row["parent classes (one strongly preferred)"] for row in rows}
    terms = {}
    for row in rows:
        synonym = row["bacdive keyword synonym"]
        if not synonym:
            continue
        parent = parents[row["label"]]
        seen = set()
        while parent and parent != "trophic type":
            if parent in seen:
                raise ValueError(f"Cycle in METPO ancestors: {parent}")
            seen.add(parent)
            parent = parents.get(parent)
        if parent == "trophic type":
            if not synonym.isalpha() or synonym.lower() != synonym or synonym in terms.values():
                raise ValueError("Expected a distinct lower-case BacDive trophic synonym")
            terms[row["ID"]] = synonym
    return terms


def positions(record, index, label):
    # The archived writer compares whole values. A literal containing a vertical
    # bar is not two independent source fields.
    yield from tag_positions(record, index, label)
    for parent, section in nested_entries(record, "Physiology and metabolism", f"/{index}"):
        for owner, item in nested_entries(section, "nutrition type", parent):
            for pointer in values_at(item, "type", owner, label):
                yield "structured", pointer, item.get("@ref", section.get("@ref"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    terms = mapped_terms(checked_bytes(args.kg / SHEET, SHEET_SHA))
    with staged_output(args.out) as staged:
        result = audit(args.kg, args.evidence, args.pilot, terms=terms, positions_for=positions,
                       pilot_ordinal=PILOT, pilot_subject="kgmicrobe.strain:bacdive_133098",
                       pilot_endpoint="METPO:1000636")
        with staged.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
