"""Reconcile selected publication reports against a native PMID-item table, 2026-12-13.

Print the unique positions, their selection sources, and the overlap counts as JSON.
Inputs are the previous selected-publication TSV, additional selected items TSV and
the full position planner TSV. Compare effective DOI assignments at one frozen cutoff.
Registry candidates and source-publication identifiers have separate roles.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

FIELDS = ("pointer", "bacdive_id", "pmid", "role", "effective_doi", "scope", "representative")
ADDITIONS = ("pointer", "bacdive_id", "pmid", "role", "typed_doi", "scope", "representative")
PREVIOUS = (
    "item_pointer",
    "bacdive_id",
    "pmid",
    "native_role",
    "position_table_doi",
    "record_route",
    "representative_ordinal",
)
NATIVE = (
    "pointer",
    "bacdive_id",
    "pmid",
    "source_role",
    "doi",
    "record_route",
    "representative_ordinal",
)


def selected_rows(path, columns, *, pointers=None, native=False):
    positions = {}
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t", strict=True)
        header = reader.fieldnames or []
        required = set(columns) | ({"series"} if native else set())
        if len(set(header)) != len(header) or not required.issubset(header):
            raise ValueError(f"{path}: missing or duplicate column names")
        for row in reader:
            pointer = row[columns[0]]
            if pointers is not None and pointer not in pointers:
                continue
            if native and row["series"] != "pmid_item":
                continue
            if None in row or None in row.values():
                raise ValueError(f"{path}:{reader.line_num}: incorrect number of columns")
            values = tuple(row[col] for col in columns)
            _, record, pmid, role, _, _, _ = values
            if not pointer.startswith("/") or role not in {"bibliography", "reference"}:
                raise ValueError(f"{path}:{reader.line_num}: invalid pointer or PMID-item role")
            if not all(s.isascii() and s.isdecimal() and int(s) > 0 for s in (record, pmid)):
                raise ValueError(f"{path}:{reader.line_num}: invalid record or PMID")
            if pointer in positions:
                raise ValueError(f"{path}:{reader.line_num}: duplicate pointer {pointer}")
            positions[pointer] = values
    return positions


def compare(previous, additions, native, pointer=None):
    selection = {pointer} if pointer is not None else None
    prior = selected_rows(previous, PREVIOUS, pointers=selection)
    new = selected_rows(additions, ADDITIONS, pointers=selection)
    if pointer is not None and pointer not in new:
        raise ValueError(f"requested pilot pointer absent from additions: {pointer}")
    all_pointers = prior.keys() | new.keys()
    authority = selected_rows(native, NATIVE, pointers=all_pointers, native=True)
    positions = []
    for key in sorted(all_pointers):
        if key not in authority:
            raise ValueError(f"missing native PMID-item pointer: {key}")
        for origin, source in (("previous", prior), ("additions", new)):
            if key in source and source[key] != authority[key]:
                differences = [
                    field for field, a, b in zip(FIELDS, source[key], authority[key]) if a != b
                ]
                raise ValueError(f"{origin}: {key}: conflicting {', '.join(differences)}")
        positions.append(dict(zip(FIELDS, authority[key]), previous=key in prior, added=key in new))

    assigned = [row["effective_doi"] for row in positions if row["effective_doi"]]
    return {
        "counts": {
            "positions": len(positions),
            "pmids": len({row["pmid"] for row in positions}),
            "records": len({row["bacdive_id"] for row in positions}),
            "assigned_positions": len(assigned),
            "assigned_works": len(set(assigned)),
            "unassigned_positions": len(positions) - len(assigned),
            "existing_pointers_reused": len(prior.keys() & new.keys()),
            "conflicts": 0,
        },
        "positions": positions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "additions", "native"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--pointer", help="compare just one pointer from the additions")
    args = parser.parse_args()
    try:
        result = compare(args.previous, args.additions, args.native, args.pointer)
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(1, f"{exc}\n")
    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
