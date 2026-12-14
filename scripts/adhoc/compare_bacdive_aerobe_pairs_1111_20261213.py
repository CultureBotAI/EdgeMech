"""Join aerobic phenotype citation candidates to the signed 1,111 physical field map.

Inputs: the oxygen reader, its numbered-reference classification, existing field
tables and cohort. Outputs: local literal pair evidence and per-key increments.
EdgeMech, December 2026.
"""

import argparse
import csv
import ctypes
import io
import json
import os
import sys
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from bacdive_oxygen_citation_paths import FIELD_MAP, PINS, verified_database
from bacdive_product_citation_coverage_20261213 import checked_bytes
from bacdive_product_citation_paths import earlier_rows
from compare_structured_product_pairs_1111_20261213 import COHORT, DIGESTS, pair, preceding_layers

STRUCTURED = "bacdive-all-product-field-citations-1111-20261213/final/pair-overlap.tsv"
STRUCTURED_SHA = "3f9d966cf38d84f759264ee2da9f98d7f9e9a47fd4d35b9b4ad929cc9de8d352"
SOURCE_PINS = {
    "pilot": ("2c99b9f787724412797c9a770ad4c2c31dbf2093e6a34d0e4c7537b8aabe7e83",
              "f11877b8c8cd706b892c3418c0b8784221be10f4c8926ebe807af02b67edc4d9"),
    "full": ("3774d2c5cae236b7c5e850f4b3968147aeef26f74a09b312f068b9fef83ae2ce",
             "92c750e5b7bf67209adbcadc0d40dba4e39208e58c7a6a741e2378cc93055ca3"),
}
GROUPS = ("eligible", "mixed", "public_m5", "registered_m5")
COUNTS = ("keyword_only", "structured_only", "keyword_and_structured",
          "additional_to_signed", "additional_to_signed_and_li")
ROLES = {"keyword": "keyword_only", "structured": "structured_only",
         "keyword+structured": "keyword_and_structured"}
FIELDS = ("ordinal", "occurrence_id", "row_sha256", "doi", "route", "reference_status",
          "prior_signed_layers", "prior_li_role", *GROUPS)


def publish_directory(source, destination):
    """Atomically rename a directory without replacing even an empty destination."""
    libc = ctypes.CDLL(None, use_errno=True)
    source_name, destination_name = os.fsencode(source), os.fsencode(destination)
    if sys.platform == "darwin":
        result = libc.renamex_np(source_name, destination_name, 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux"):
        # AT_FDCWD, RENAME_NOREPLACE from renameat2(2).
        result = libc.renameat2(-100, source_name, -100, destination_name, 1)
    else:
        raise OSError("Exclusive directory publication requires macOS or Linux")
    if result:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), destination)


@contextmanager
def staged_output(destination, *, directory=False):
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    with TemporaryDirectory(dir=destination.parent, prefix=f".{destination.name}.") as temp:
        staged = Path(temp) / "payload"
        if directory:
            staged.mkdir()
        yield staged
        if directory:
            publish_directory(staged, destination)
        else:
            os.link(staged, destination)


def lookup(root, source, classified, mode):
    source_sha, classification_sha = SOURCE_PINS[mode]
    report = json.loads(checked_bytes(source, source_sha))
    summary = json.loads(checked_bytes(classified, classification_sha))
    layers, li = preceding_layers(root)
    data = checked_bytes(root / STRUCTURED, STRUCTURED_SHA)
    for row in csv.DictReader(io.StringIO(data.decode()), delimiter="\t"):
        layers[pair(row, row["doi"])].add("all_structured_products")
    cohorts = defaultdict(set)
    with verified_database(root / COHORT, DIGESTS[COHORT]) as db:
        for label, ordinal, occurrence, digest in db.execute("SELECT co,o,occ,h FROM cohort"):
            cohorts[ordinal, occurrence, digest].add(label)
    with verified_database(root / FIELD_MAP, PINS[FIELD_MAP]) as db:
        for physical, assessment in zip(report["rows"], summary["rows"], strict=True):
            if any(physical[k] != assessment[k] for k in ("ordinal", "row_sha256", "route", "candidate_dois")):
                raise ValueError("Classification disagrees with its source row")
            identity = (physical["ordinal"], physical["occurrence_id"], physical["row_sha256"])
            prior = earlier_rows(db, *identity)
            strict = {r["doi"] for r in prior if r["sole_or_all"]}
            if strict != set(physical["existing_strict_dois"]):
                raise ValueError("Seven-map classification disagrees with source row")
            members = cohorts[identity]
            for doi in physical["candidate_dois"]:
                key = (*identity, doi)
                matched = set(layers.get(key, ()))
                if doi in strict:
                    matched.add("seven")
                yield dict(zip(FIELDS, (*key, physical["route"], assessment["status"],
                    ",".join(sorted(matched)), li.get(key, ""), 1, int("combined" in members),
                    int("public_origin" in members), int("registered" in members)), strict=True))


def increments(rows):
    totals = defaultdict(Counter)
    for row in rows:
        if row["reference_status"] != "same_doi_on_all_references":
            continue
        counts = totals[row["doi"]]
        for group in GROUPS:
            if row[group]:
                counts[group, ROLES[row["route"]]] += 1
                if not row["prior_signed_layers"]:
                    counts[group, "additional_to_signed"] += 1
                    if not row["prior_li_role"]:
                        counts[group, "additional_to_signed_and_li"] += 1
    for doi, counts in sorted(totals.items()):
        yield [doi, *(counts[group, name] for group in GROUPS for name in COUNTS)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--classification", type=Path, required=True)
    parser.add_argument("--mode", choices=SOURCE_PINS, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    rows = list(lookup(args.evidence, args.source, args.classification, args.mode))
    with staged_output(args.out_dir, directory=True) as destination:
        with (destination / "candidate-pairs.tsv").open("x", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        with (destination / "per-doi-delta.tsv").open("x", newline="", encoding="utf-8") as out:
            writer = csv.writer(out, delimiter="\t", lineterminator="\n")
            writer.writerow(["doi", *(f"{name}_{group}" for group in GROUPS for name in COUNTS)])
            writer.writerows(increments(rows))


if __name__ == "__main__":
    main()
