"""Recheck both oxygen field-source layers on the 1,112 to 1,113 census change.

Inputs: frozen physical source pairs, both census snapshots, prior 133-column
and updated 105-column DOI tables. Output: verified 133-column TSV, 2026-12-14.
"""

import argparse
import csv
import io
from pathlib import Path

from bacdive_oxygen_citation_paths import verified_database
from bacdive_product_citation_coverage_20261213 import checked_bytes
from compare_bacdive_aerobe_pairs_1111_20261213 import (
    COHORT_1112,
    COHORT_1112_SHA,
    COUNTS,
    GROUPS,
    PREVIOUS_AEROBE,
    PREVIOUS_AEROBE_SHA,
    increments,
    staged_output,
)

CASE = (5826707, "urn:kg-microbe:occurrence:v1:7fd58b52bb87a76dac1bdd7752b5fdd20007bd287e2211a6a410b6608aa089e8",
        "e1eed9e8dee847dea74f56caa2bbe9abf3bbff35b0e472fcc32349fe6d7d6d33")
PILOT_DOI = "10.1099/ijsem.0.002947"
COHORT = "non-subclass-predicate-coverage-1113-20261214/cohort.sqlite"
COHORT_SHA = "232ac509549c273c5e6bfae8381a1d8900f472e1ef946c19129be001bb5116f8"
PRIOR = "bacdive-anaerobe-citation-coverage-1112-20261214"
ANAEROBE = f"{PRIOR}/full-overlap/candidate-pairs.tsv"
ANAEROBE_SHA = "c9e5ad0163c1b3eb28542b05773b05a2fdfb4434be166ff701acf8b19c5e263a"
PRIOR_PINS = {"registered": "f40a41205833117e0f4459a243d05bc2f2a7fc14806916442adf544e78902cde",
              "publisher-inclusive": "afc4468e0a1bed5eb058965120f71b3014cb1f8713411de859e313809e858188"}
LABELS = ("combined", "public_origin", "registered")


def table(path, sha):
    return csv.DictReader(io.StringIO(checked_bytes(path, sha).decode()), delimiter="\t")


def members(root, name, sha):
    with verified_database(root / name, sha) as db:
        return set(db.execute("SELECT co,o,occ,h FROM cohort"))


def score(pairs, previous, current, expected_case, case=CASE):
    """Recompute physical cohort flags and retain the new original's exact role."""
    before, after, matched = [], [], []
    for row in pairs:
        identity = int(row["ordinal"]), row["occurrence_id"], row["row_sha256"]
        updated = {**row, "eligible": 1}
        original = {**updated}
        for group, label in zip(GROUPS[1:], LABELS, strict=True):
            original[group] = int((label, *identity) in previous)
            updated[group] = int((label, *identity) in current)
            if original[group] != int(row[group]):
                raise ValueError("Prior physical source membership differs")
        if identity == case:
            matched.append((row["doi"], row["route"], row["reference_status"],
                            row["prior_signed_layers"], row["prior_li_role"]))
        before.append(original)
        after.append(updated)
    if matched != expected_case:
        raise ValueError("Added original has unexpected source ownership")
    return ({row[0]: row[1:] for row in increments(before)}, {row[0]: row[1:] for row in increments(after)})


def layer_cells(row, counts, layer):
    names, values = [], []
    for i, group in enumerate(GROUPS):
        roles = counts[i * len(COUNTS):(i + 1) * len(COUNTS)]
        if layer == "aerobe":
            signed = row[f"signed_union_with_all_structured_products_{group}"]
            broader = row[f"union_with_all_structured_products_and_li_candidates_{group}"]
        elif layer == "anaerobe":
            signed = row[f"aerobe_signed_union_{group}"]
            broader = row[f"aerobe_union_with_li_candidates_{group}"]
        elif layer in ("facultative_aerobe", "aerotolerant", "microaerotolerant"):
            previous = {"facultative_aerobe": "anaerobe", "aerotolerant": "facultative_aerobe",
                        "microaerotolerant": "aerotolerant"}[layer]
            signed = row[f"{previous}_signed_union_{group}"]
            broader = row[f"{previous}_union_with_li_candidates_{group}"]
        else:
            raise ValueError(f"Unknown oxygen citation layer: {layer}")
        names.extend(f"{layer}_{name}_{group}" for name in (*COUNTS, "signed_union", "union_with_li_candidates"))
        values.extend([*roles, int(signed) + roles[3], int(broader) + roles[4]])
    return dict(zip(names, map(str, values), strict=True))


def materialize(root, roster, prefix, prefix_sha, dest, pilot):
    previous = members(root, COHORT_1112, COHORT_1112_SHA)
    current = members(root, COHORT, COHORT_SHA)
    if current - previous != {("combined", *CASE)} or previous - current:
        raise ValueError("Unexpected physical cohort change")
    aerobes = score(table(root / PREVIOUS_AEROBE, PREVIOUS_AEROBE_SHA), previous, current,
                    [(PILOT_DOI, "keyword+structured", "same_doi_on_all_references", "", "")])
    anaerobes = score(table(root / ANAEROBE, ANAEROBE_SHA), previous, current, [])
    old_table = table(root / PRIOR / "downloads" / roster / "by-doi.tsv", PRIOR_PINS[roster])
    new_table = table(prefix, prefix_sha)
    if new_table.fieldnames != old_table.fieldnames[:105]:
        raise ValueError("Unexpected predecessor schema")
    missing = set(aerobes[1]) | set(anaerobes[1])
    zero = [0] * (len(GROUPS) * len(COUNTS))
    with staged_output(dest) as staged, staged.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=old_table.fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for old, new in zip(old_table, new_table, strict=True):
            key = new["doi"]
            if key != old["doi"]:
                raise ValueError("DOI keys or order differ")
            if pilot and key != PILOT_DOI:
                continue
            missing.discard(key)
            if any(old[c] != new[c] for c in new_table.fieldnames[:77]):
                raise ValueError("Unexpected change to a field layer preceding the two oxygen endpoints")
            for row, scores in ((old, aerobes[0]), (new, aerobes[1])):
                expected = layer_cells(row, scores.get(key, zero), "aerobe")
                if any(row[c] != value for c, value in expected.items()):
                    raise ValueError("Aerobic projection differs from exact physical membership")
            old_values = layer_cells(old, anaerobes[0].get(key, zero), "anaerobe")
            if any(old[c] != value for c, value in old_values.items()):
                raise ValueError("Anaerobic predecessor differs from exact physical membership")
            writer.writerow({**new, **layer_cells(new, anaerobes[1].get(key, zero), "anaerobe")})
        if (pilot and PILOT_DOI in missing) or (not pilot and missing):
            raise ValueError("Source DOI missing from the roster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--roster", choices=PRIOR_PINS, required=True)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--prefix-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    materialize(args.evidence, args.roster, args.prefix, args.prefix_sha256, args.out, args.pilot)
