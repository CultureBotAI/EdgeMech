"""Append per-DOI oxygen source-role coverage to both signed 1,112 rosters.

Inputs: private predecessor roster, physical cohort snapshots and agreed DOI delta.
Output: complete TSV with its original prefix. EdgeMech, December 2026.
"""

import argparse
import csv
import io
from pathlib import Path

from bacdive_oxygen_citation_paths import (
    AEROBIC_OBJECT,
    ANAEROBIC_OBJECT,
    FACULTATIVE_AEROBIC_OBJECT,
    verified_database,
)
from bacdive_product_citation_coverage_20261213 import checked_bytes
from compare_bacdive_aerobe_pairs_1111_20261213 import COUNTS, GROUPS, staged_output
from compare_structured_product_pairs_1111_20261213 import COHORT, DIGESTS

SUCCESSOR = "non-subclass-predicate-coverage-1112-20261214/cohort.sqlite"
SUCCESSOR_SHA = "f25bd2d22f8ccab55a712bcc6b3c9be7953b5beb95aa43d31c7630cceedb278c"
PREFIX = "bacdive-all-structured-product-doi-coverage-1112-20261214"
PREFIX_PINS = {
    "registered": "6bbce1b528f2087caa4aaed9afc6b6020d94f26c6c3968e2c6c04d23df21f293",
    "publisher-inclusive": "6430bcef980d471062c239211ce268f77ab23f11d087cbbe0e53af0f94776b8c",
}
DELTA_SHA = "d96a5edfff2d7682af130b98679e8249c535dc05fc06d970b6320f089820ba16"
ADDITION = ("combined", 6943881,
            "urn:kg-microbe:occurrence:v1:2107f4fa1cd81eade1a4d9e279fed3244cfeaa5ea8f238acf6002a230da07322",
            "c802d644b0850a2d8cbe4c262bef63a1cfd53f1aa331472855779a1a26298809")
PILOT_DOI = "10.1099/ijsem.0.003528"
ANAEROBE_PILOT_KEY = "10.1099/ijsem.0.004332"
ANAEROBE_DELTA_SHA = "d714925dd93ef32dc0e6866782b745b848c42a2e6324de62c92a7427243f395d"
ANAEROBE_PREFIX = "bacdive-aerobe-doi-coverage-1112-20261214/full"
ANAEROBE_PREFIX_PINS = {
    "registered": "762cb6f2100359a16ebc24e914b244da27236ace13e4eb61d413f26acdbe552f",
    "publisher-inclusive": "a9074575b41fe44cbc7c3329cd1ea77834ed7a454500d6ceab2b1d006d09213b",
}
FACULTATIVE_AEROBE_PREFIX = "bacdive-oxygen-field-doi-coverage-1113-20261214"
FACULTATIVE_AEROBE_PREFIX_PINS = {
    "registered": "6a01fd9bb90c5ccef2ee8eb846fb2ce3b76a65a9a0cbbeb3325035e177faeddf",
    "publisher-inclusive": "2cae6f93216868844fab84d3e8b81c13101a26ac3746b18792b66f8874458925",
}
FACULTATIVE_AEROBE_DELTA_SHA = "7df6d08e7a070b9b74d28700079cf9fdad7c2500dc75b176bbf920180431660d"


def check_cutoff(root):
    def members(path, sha):
        with verified_database(root / path, sha) as db:
            return set(db.execute("SELECT co,o,occ,h FROM cohort"))
    before = members(COHORT, DIGESTS[COHORT])
    after = members(SUCCESSOR, SUCCESSOR_SHA)
    if after != before | {ADDITION} or ADDITION in before:
        raise ValueError("Unexpected physical membership delta")
    with verified_database(root / SUCCESSOR, SUCCESSOR_SHA) as db:
        predicates = set(db.execute("SELECT pred FROM v WHERE co=? AND o=? AND occ=? AND h=?", ADDITION))
    if predicates != {("METPO:2000202",)}:
        raise ValueError("Unexpected predicate at the added physical identity")


def materialize(root, delta, roster, output, pilot, endpoint=AEROBIC_OBJECT):
    anaerobe = endpoint == ANAEROBIC_OBJECT
    delta_sha = ANAEROBE_DELTA_SHA if anaerobe else DELTA_SHA
    prefix, pins = (ANAEROBE_PREFIX, ANAEROBE_PREFIX_PINS) if anaerobe else (PREFIX, PREFIX_PINS)
    if endpoint == FACULTATIVE_AEROBIC_OBJECT:
        prefix, pins = FACULTATIVE_AEROBE_PREFIX, FACULTATIVE_AEROBE_PREFIX_PINS
        delta_sha = FACULTATIVE_AEROBE_DELTA_SHA
    else:
        check_cutoff(root)
    data = checked_bytes(delta, delta_sha).decode()
    by_key = {row["doi"]: row for row in csv.DictReader(io.StringIO(data), delimiter="\t")}
    table = checked_bytes(root / prefix / roster / "by-doi.tsv", pins[roster]).decode()
    reader = csv.DictReader(io.StringIO(table), delimiter="\t")
    with staged_output(output) as staged:
        if endpoint == FACULTATIVE_AEROBIC_OBJECT:
            write_layer(staged, reader, by_key, pilot, "facultative_aerobe", "anaerobe_signed_union",
                        "anaerobe_union_with_li_candidates", "10.1099/ijsem.0.002271")
        else:
            write_table(staged, reader, by_key, pilot, anaerobe)


def write_table(staged, reader, by_key, pilot, anaerobe=False):
    layer = "anaerobe" if anaerobe else "aerobe"
    previous_signed = "aerobe_signed_union" if anaerobe else "signed_union_with_all_structured_products"
    previous_inclusive = "aerobe_union_with_li_candidates" if anaerobe else "union_with_all_structured_products_and_li_candidates"
    pilot_key = ANAEROBE_PILOT_KEY if anaerobe else PILOT_DOI
    write_layer(staged, reader, by_key, pilot, layer, previous_signed, previous_inclusive, pilot_key)


def write_layer(staged, reader, by_key, pilot, layer, previous_signed, previous_inclusive, pilot_key):
    extra = [f"{layer}_{name}_{group}" for group in GROUPS for name in COUNTS + (
        "signed_union", "union_with_li_candidates")]
    seen = set()
    with staged.open("x", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow([*reader.fieldnames, *extra])
        for row in reader:
            key = row["doi"]
            if pilot and key != pilot_key:
                continue
            seen.add(key)
            additions = by_key.get(key, {})
            values = []
            for group in GROUPS:
                counts = [int(additions.get(f"{name}_{group}", 0)) for name in COUNTS]
                signed = int(row[f"{previous_signed}_{group}"])
                inclusive = int(row[f"{previous_inclusive}_{group}"])
                values.extend([*counts, signed + counts[3], inclusive + counts[4]])
            writer.writerow([*row.values(), *values])
    required = {pilot_key} if pilot else set(by_key)
    if not required <= seen:
        raise ValueError("DOI increments without a predecessor key")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--delta", type=Path, required=True)
    parser.add_argument("--roster", choices=PREFIX_PINS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--endpoint", choices=(AEROBIC_OBJECT, ANAEROBIC_OBJECT, FACULTATIVE_AEROBIC_OBJECT),
                        default=AEROBIC_OBJECT)
    args = parser.parse_args()
    materialize(args.evidence, args.delta, args.roster, args.out, args.pilot, args.endpoint)
