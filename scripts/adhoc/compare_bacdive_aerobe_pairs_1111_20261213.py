"""Join oxygen phenotype citation candidates to their signed physical field maps.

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

from bacdive_oxygen_citation_paths import (
    AEROBIC_OBJECT,
    AEROTOLERANT_OBJECT,
    ANAEROBIC_OBJECT,
    FACULTATIVE_AEROBIC_OBJECT,
    FIELD_MAP,
    MICROAEROTOLERANT_OBJECT,
    PINS,
    verified_database,
)
from bacdive_product_citation_coverage_20261213 import checked_bytes
from bacdive_product_citation_paths import earlier_rows
from compare_structured_product_pairs_1111_20261213 import COHORT, DIGESTS, pair, preceding_layers

STRUCTURED = "bacdive-all-product-field-citations-1111-20261213/final/pair-overlap.tsv"
STRUCTURED_SHA = "3f9d966cf38d84f759264ee2da9f98d7f9e9a47fd4d35b9b4ad929cc9de8d352"
PREVIOUS_AEROBE = "bacdive-aerobe-reference-coverage-1111-20261213/release/full-overlap/candidate-pairs.tsv"
PREVIOUS_AEROBE_SHA = "1126d8ee18d76fda68cca6f1e7ac3c606756f025e990fb8a3fe051d7fb8b23c1"
COHORT_1112 = "non-subclass-predicate-coverage-1112-20261214/cohort.sqlite"
COHORT_1112_SHA = "f25bd2d22f8ccab55a712bcc6b3c9be7953b5beb95aa43d31c7630cceedb278c"
PREVIOUS_ANAEROBE = "bacdive-anaerobe-citation-coverage-1112-20261214/full-overlap/candidate-pairs.tsv"
PREVIOUS_ANAEROBE_SHA = "c9e5ad0163c1b3eb28542b05773b05a2fdfb4434be166ff701acf8b19c5e263a"
COHORT_1113 = "non-subclass-predicate-coverage-1113-20261214/cohort.sqlite"
COHORT_1113_SHA = "232ac509549c273c5e6bfae8381a1d8900f472e1ef946c19129be001bb5116f8"
FACULTATIVE_PAIRS = "bacdive-facultative-aerobe-citation-coverage-1113-20261214/full-overlap/candidate-pairs.tsv"
FACULTATIVE_PAIRS_SHA = "d9934f9421d444158d8f55c14c04f93918835f1f402200ca9d4a5457b33c5d49"
COHORT_1114 = "non-subclass-predicate-coverage-1114-20261214/cohort.sqlite"
COHORT_1114_SHA = "0405eb6845620492c5e85cdedb33f9a1d3d3f5284445a3b89b4ba0f18b0d4f4e"
SOURCE_PINS = {
    "pilot": ("2c99b9f787724412797c9a770ad4c2c31dbf2093e6a34d0e4c7537b8aabe7e83",
              "f11877b8c8cd706b892c3418c0b8784221be10f4c8926ebe807af02b67edc4d9"),
    "full": ("3774d2c5cae236b7c5e850f4b3968147aeef26f74a09b312f068b9fef83ae2ce",
             "92c750e5b7bf67209adbcadc0d40dba4e39208e58c7a6a741e2378cc93055ca3"),
}
ANAEROBE_PINS = {
    "pilot": ("b3ec178c3f71999c909fc29052956c04a8a427309fb88f468500f1500fbd3a1c",
              "1fdeacd2cbe4d3def590283ad42baddf8424186ab1b1e9980436f0a85c5aa958"),
    "full": ("3f81c77e433f74db54648b900b62814efc96c9711ffb3bebfe0ada335b909beb",
             "b219a7a27c99db826313045dc9b2776f531456cfbe7868ecd64292139b320987"),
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


FACULTATIVE_AEROBE_PINS = {
    "pilot": ("db43a85d8ae5032c746b39e81d76a8d0043b09ee653dff652566f054828e7997",
              "0d977ee791266da203fcfda203b4ca64ef78b4b12794d422adcf577a16262770"),
    "full": ("ef4bcbd35dc489d91ebff36dbc763dbe42c3fb710f386024c8476abeb7c30340",
             "23993591b344868ae54335cbd20ff31b544db3330729df5fc71ce75f66792a6b"),
}


AEROTOLERANT_PINS = {
    "pilot": ("983ece6503677f53224e325c6361fefc03d054f0c1125333549deba93e422c9c",
              "1ddfb82cc5f1b9bafd3dbfb0b708e9871c5014ac6f943996bb59fc7a66c41d83"),
    "full": ("cb6f775dcab955f89a666138863c4df78279001b9d2e0b630ca7db44b93ffcae",
             "1ffe3b2b5e616fef578eb10461d77d60477aa3703cb14edc5628d540ad3947e3"),
}
MICROAEROTOLERANT_PINS = {
    "pilot": ("9fa5a78fe50e398e68dbaa5f8b73057d4b7b45a78aceb7faa0c425d332b4ec2b",
              "48ee5a9f724ec28ddb6f00f532f6020736a5ce8d772ef2259a23af3189927097"),
    "full": ("8fcbc23f41ccc6da21130562b24b33238113454626ce7abac02f857503a4bf3c",
             "9cf3dd01847034d2814f4c4015fba93a66988828b98783b16fb4c22aeeb6eb80"),
}


def add_common_references(layers, raw, name):
    for row in csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"):
        if row["reference_status"] == "same_doi_on_all_references":
            layers[pair(row, row["doi"])].add(name)


def lookup(root, source, classified, mode, endpoint=AEROBIC_OBJECT):
    pins = {AEROBIC_OBJECT: SOURCE_PINS, ANAEROBIC_OBJECT: ANAEROBE_PINS,
            FACULTATIVE_AEROBIC_OBJECT: FACULTATIVE_AEROBE_PINS, AEROTOLERANT_OBJECT: AEROTOLERANT_PINS,
            MICROAEROTOLERANT_OBJECT: MICROAEROTOLERANT_PINS}[endpoint]
    source_sha, classification_sha = pins[mode]
    report = json.loads(checked_bytes(source, source_sha))
    summary = json.loads(checked_bytes(classified, classification_sha))
    if report["endpoint"] != endpoint:
        raise ValueError("Unexpected source phenotype")
    layers, li = preceding_layers(root)
    data = checked_bytes(root / STRUCTURED, STRUCTURED_SHA)
    for row in csv.DictReader(io.StringIO(data.decode()), delimiter="\t"):
        layers[pair(row, row["doi"])].add("all_structured_products")
    cohort, cohort_sha = COHORT, DIGESTS[COHORT]
    if endpoint != AEROBIC_OBJECT:
        add_common_references(layers, checked_bytes(root / PREVIOUS_AEROBE, PREVIOUS_AEROBE_SHA), "aerobe")
        cohort, cohort_sha = COHORT_1112, COHORT_1112_SHA
    if endpoint not in (AEROBIC_OBJECT, ANAEROBIC_OBJECT):
        add_common_references(layers, checked_bytes(root / PREVIOUS_ANAEROBE, PREVIOUS_ANAEROBE_SHA), "anaerobe")
        cohort, cohort_sha = COHORT_1113, COHORT_1113_SHA
    if endpoint in (AEROTOLERANT_OBJECT, MICROAEROTOLERANT_OBJECT):
        add_common_references(layers, checked_bytes(root / FACULTATIVE_PAIRS, FACULTATIVE_PAIRS_SHA),
                              "facultative_aerobe")
        cohort, cohort_sha = COHORT_1114, COHORT_1114_SHA
    cohorts = defaultdict(set)
    with verified_database(root / cohort, cohort_sha) as db:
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
    parser.add_argument("--endpoint", choices=(AEROBIC_OBJECT, ANAEROBIC_OBJECT, FACULTATIVE_AEROBIC_OBJECT,
                                              AEROTOLERANT_OBJECT, MICROAEROTOLERANT_OBJECT),
                        default=AEROBIC_OBJECT)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    rows = list(lookup(args.evidence, args.source, args.classification, args.mode, args.endpoint))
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
