"""Compare the seven descriptive halophily classes to the signed 1,116 physical union.

Inputs are the pinned source report, reference classification, prior physical
export, separate Li candidates and eligibility cohorts. Outputs are local TSV
tables of source roles, per-key additions and both expanded rosters. 2026-12-14.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from bacdive_halophily_citation_paths import TERMS
from bacdive_oxygen_citation_paths import verified_database
from bacdive_product_citation_coverage_20261213 import checked_bytes
from compare_bacdive_aerobe_pairs_1111_20261213 import GROUPS, staged_output
from compare_structured_product_pairs_1111_20261213 import DIGESTS, LI, pair
from rebase_oxygen_citation_download_1113_20261214 import table

SOURCE_PINS = {
    "pilot": ("4034b71a360dd5f4acd992ff796528e6341ea4277ce16175ea52d481c6bd4078",
              "6d2bf17b945ea40d7168c800d51a34217f890620f96b1f195befdfd38effa282"),
    "full": ("c4b96be5ad2eb9bcd5133eb2ad4ba40a0eecd4f98d709650d63b23fd6b1ffc55",
             "3d17e2a998afd121e6c553e78f777283a2fb21a68cc905a1b993cfcec01c730e"),
}
PRIOR = "qualified-citations-by-group-1116-20261214/full/physical-citations.tsv.gz"
PRIOR_SHA = "bcdec686eda8c0d404327396bd5ab0c8e38b37197897664d0071c267a4316cb3"
COHORT = "non-subclass-predicate-coverage-1116-20261214/cohort.sqlite"
COHORT_SHA = "eadc9ef4236ccef6a591cf8103a03632c7964aa4995a8cc0a36d043b5ab08136"
ROSTERS = "bacdive-temperature-class-doi-coverage-1116-20261214"
PREFIX_PINS = {"registered": "901bff2e7df2f108a6b7eaf4330bedfcdfd268e5850628c8a17ca2d43eff7f43",
               "publisher-inclusive": "37619109ba3bb4b993f84f013160b19d75c710df43a6a7a8fd0e32e624b8f9dc"}
PILOT_DOI = "10.1099/ijsem.0.002803"
ROUTES = {"keyword": "keyword_only", "structured": "structured_only", "keyword+structured": "both_routes"}
COUNTS = (*ROUTES.values(), "additional_to_signed", "additional_to_signed_and_li")
FIELDS = ("ordinal", "occurrence_id", "row_sha256", "endpoint", "doi", "route", "reference_status",
          "prior_signed", "prior_li_role", *GROUPS)


@dataclass(frozen=True, kw_only=True)
class Layer:
    name: str
    predecessor_name: str
    source_pins: dict
    cohort: str
    cohort_sha: str
    rosters: str
    prefix_pins: dict
    pilot_doi: str
    additional_prior: tuple[str, str] | None = None


HALOPHILY = Layer(name="halophily", predecessor_name="temperature", source_pins=SOURCE_PINS,
                  cohort=COHORT, cohort_sha=COHORT_SHA, rosters=ROSTERS, prefix_pins=PREFIX_PINS, pilot_doi=PILOT_DOI)


def candidate_rows(evidence, source, classification, pilot, layer=HALOPHILY):
    pins = layer.source_pins["pilot" if pilot else "full"]
    report = json.loads(checked_bytes(source, pins[0]))
    summary = json.loads(checked_bytes(classification, pins[1]))
    if layer == HALOPHILY and report["terms"] != TERMS:
        raise ValueError("Wrong argument or source group")
    native = {r["ordinal"]: r for r in report["rows"]}
    prior = set()
    with gzip.open(io.BytesIO(checked_bytes(evidence / PRIOR, PRIOR_SHA)), "rt", encoding="utf-8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            ordinal = int(row["ordinal"])
            if ordinal in native:
                if any(row[k] != native[ordinal][k] for k in ("occurrence_id", "row_sha256")):
                    raise ValueError("Prior signed ordinal has a different physical identity")
                prior.add(pair(row, row["literal_doi"]))
    if layer.additional_prior:
        name, digest = layer.additional_prior
        for row in table(evidence / name, digest):
            ordinal = int(row["ordinal"])
            if ordinal in native and row["reference_status"] == "same_doi_on_all_references":
                if any(row[k] != native[ordinal][k] for k in ("occurrence_id", "row_sha256")):
                    raise ValueError("Supplemental signed ordinal has a different physical identity")
                prior.add(pair(row, row["doi"]))
    li = {pair(r, r["doi"]): r["source_role"] for r in table(evidence / LI, DIGESTS[LI])}
    members = defaultdict(set)
    with verified_database(evidence / layer.cohort, layer.cohort_sha) as db:
        for co, ordinal, occ, sha in db.execute("SELECT co,o,occ,h FROM cohort"):
            members[ordinal, occ, sha].add(co)
    for raw, result in zip(report["rows"], summary["rows"], strict=True):
        if any(raw[k] != result[k] for k in ("ordinal", "row_sha256", "route", "candidate_dois")):
            raise ValueError("Source/classification disagreement")
        identity = (raw["ordinal"], raw["occurrence_id"], raw["row_sha256"])
        cohorts = members[identity]
        for doi in result["candidate_dois"]:
            key = (*identity, doi)
            yield dict(zip(FIELDS, (*identity, raw["endpoint"], doi, raw["route"], result["status"],
                                    int(key in prior), li.get(key, ""), 1, int("combined" in cohorts),
                                    int("public_origin" in cohorts), int("registered" in cohorts)), strict=True))


def increments(rows):
    totals = defaultdict(Counter)
    seen = set()
    for row in rows:
        if row["reference_status"] != "same_doi_on_all_references":
            continue
        key = pair(row, row["doi"])
        if key in seen:
            raise ValueError("Duplicate qualified physical source and DOI")
        seen.add(key)
        counts = totals[row["doi"]]
        for group in GROUPS:
            if int(row[group]):
                counts[f"{ROUTES[row['route']]}_{group}"] += 1
                if not int(row["prior_signed"]):
                    counts[f"additional_to_signed_{group}"] += 1
                    if not row["prior_li_role"]:
                        counts[f"additional_to_signed_and_li_{group}"] += 1
    return totals


def export(root, dest, role, by_doi, pilot, layer=HALOPHILY):
    names = (*COUNTS, "signed_union", "union_with_li_candidates")
    columns = [f"{layer.name}_{name}_{group}" for group in GROUPS for name in names]
    prior = table(root / layer.rosters / role / "by-doi.tsv", layer.prefix_pins[role])
    required = {layer.pilot_doi} if pilot else set(by_doi)
    with dest.open("x", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, [*prior.fieldnames, *columns], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in prior:
            doi = row["doi"]
            if pilot and doi != layer.pilot_doi:
                continue
            required.discard(doi)
            counts = by_doi.get(doi, {})
            for group in GROUPS:
                for name in COUNTS:
                    row[f"{layer.name}_{name}_{group}"] = counts.get(f"{name}_{group}", 0)
                for old, addition in (("signed_union", "additional_to_signed"),
                                      ("union_with_li_candidates", "additional_to_signed_and_li")):
                    inherited = int(row[f"{layer.predecessor_name}_{old}_{group}"])
                    row[f"{layer.name}_{old}_{group}"] = inherited + counts.get(f"{addition}_{group}", 0)
            writer.writerow(row)
        if required:
            raise ValueError("A source DOI is missing from the prior roster")


def write_comparison(root, source, classification, output, pilot, layer=HALOPHILY):
    rows = list(candidate_rows(root, source, classification, pilot, layer))
    totals = increments(rows)
    with staged_output(output, directory=True) as dest:
        with (dest / "candidate-pairs.tsv").open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        with (dest / "per-doi-delta.tsv").open("x", newline="", encoding="utf-8") as stream:
            cols = [f"{name}_{group}" for group in GROUPS for name in COUNTS]
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["doi", *cols])
            for doi in sorted(totals):
                writer.writerow([doi, *(totals[doi][column] for column in cols)])
        for role in layer.prefix_pins:
            export(root, dest / f"{role}.tsv", role, totals, pilot, layer)


def main(layer, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--classification", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    write_comparison(args.evidence, args.source, args.classification, args.out, args.pilot, layer)


if __name__ == "__main__":
    main(HALOPHILY, __doc__)
