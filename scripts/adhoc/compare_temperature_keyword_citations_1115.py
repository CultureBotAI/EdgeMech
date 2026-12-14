"""Compare temperature-category numbered DOIs with the 1,115 signed field union.

Inputs: signed private source and classification, prior physical citations,
Li candidates and cohort. Outputs: private physical and per-DOI tables. 2026-12-14.
"""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_oxygen_citation_paths import verified_database
from bacdive_product_citation_coverage_20261213 import checked_bytes
from bacdive_temperature_keyword_citations import TERMS
from compare_bacdive_aerobe_pairs_1111_20261213 import GROUPS, staged_output
from compare_structured_product_pairs_1111_20261213 import DIGESTS, LI, pair

INDEX = "qualified-field-pair-index-1114-20261214/bacdive-qualified-physical-citations.sqlite"
INDEX_SHA = "e2b7bb22f6b497c1785a3f4a65a742841cc7f578a1d345c2396d7b8adc04a7ae"
COHORT = "non-subclass-predicate-coverage-1115-20261214/cohort.sqlite"
COHORT_SHA = "6e158357c70c1f217b631c3153ca58c25164cc860d033bae9adf89fef6efc8fc"
PINS = {"pilot": ("2f36e1cd70b05d69540790bde18d4644cf88979ef7f5bdda94f453ddea0f3473",
                  "6deaa641edb4d5ac093dce54de6ee1d6fe7618668656f5428c6fd0e607c96246"),
        "full": ("3906891d31f794f424369f617f7a86b0ac251ec4d63216b247cf2e55fae72754",
                 "537f24d9a42c0412511e0fd634e07c95834b3fcc61ca4b70079c383bab0f0ce3")}
FIELDS = ("ordinal", "occurrence_id", "row_sha256", "endpoint", "doi", "keyword_shape",
          "reference_status", "prior_source_roles", "prior_li_role", *GROUPS)
COUNTS = (*TERMS.values(), "keyword_array", "keyword_scalar", "additional_to_signed", "additional_to_signed_and_li")


def compare(root, source, classification, mode):
    source_sha, class_sha = PINS[mode]
    report = json.loads(checked_bytes(source, source_sha))
    statuses = json.loads(checked_bytes(classification, class_sha))
    if report["terms"] != TERMS:
        raise ValueError("Unexpected temperature class set")
    li_text = checked_bytes(root / LI, DIGESTS[LI]).decode()
    li = {pair(r, r["doi"]): r["source_role"] for r in csv.DictReader(io.StringIO(li_text), delimiter="\t")}
    membership = defaultdict(set)
    with verified_database(root / COHORT, COHORT_SHA) as db:
        for cohort, ordinal, occurrence, sha in db.execute("SELECT co,o,occ,h FROM cohort"):
            membership[ordinal, occurrence, sha].add(cohort)
    with verified_database(root / INDEX, INDEX_SHA) as db:
        for row, result in zip(report["rows"], statuses["rows"], strict=True):
            if any(row[k] != result[k] for k in ("ordinal", "row_sha256", "route", "candidate_dois")):
                raise ValueError("Numbered source classification disagrees with physical report")
            identity = (row["ordinal"], row["occurrence_id"], row["row_sha256"])
            members = membership[identity]
            positions = row["raw_records"][0]["positions"]
            if not row["candidate_dois"]:
                continue
            shapes = {"keyword_scalar" if p["pointer"].endswith("/keywords") else "keyword_array" for p in positions}
            if len(shapes) != 1:
                raise ValueError("Candidate has no unique native keyword container type")
            known = db.execute("SELECT occurrence_id,row_sha256 FROM originals WHERE ordinal=?",
                               (identity[0],)).fetchone()
            if known is not None and known != identity[1:]:
                raise ValueError("Conflicting physical identity in preceding index")
            for doi in row["candidate_dois"]:
                roles = [r[0] for r in db.execute(
                    "SELECT source_role FROM pairs JOIN originals USING(ordinal) LEFT JOIN sources USING(ordinal,doi) "
                    "WHERE ordinal=? AND occurrence_id=? AND row_sha256=? AND doi=? ORDER BY source_role",
                    (*identity, doi))]
                if None in roles:
                    raise ValueError("A prior signed pair lacks a source role")
                yield dict(zip(FIELDS, (*identity, row["endpoint"], doi, next(iter(shapes)), result["status"],
                    "|".join(roles), li.get((*identity, doi), ""), 1, int("combined" in members),
                    int("public_origin" in members), int("registered" in members)), strict=True))


def increments(rows):
    totals = defaultdict(Counter)
    seen = set()
    for row in rows:
        if row["reference_status"] != "same_doi_on_all_references":
            continue
        key = pair(row, row["doi"])
        if key in seen:
            raise ValueError("Duplicate qualified physical original and DOI")
        seen.add(key)
        counts = totals[row["doi"]]
        for group in GROUPS:
            if int(row[group]):
                counts[group, TERMS[row["endpoint"]]] += 1
                counts[group, row["keyword_shape"]] += 1
                if not row["prior_source_roles"]:
                    counts[group, "additional_to_signed"] += 1
                    if not row["prior_li_role"]:
                        counts[group, "additional_to_signed_and_li"] += 1
    return {doi: {f"{name}_{group}": value[group, name] for group in GROUPS for name in COUNTS}
            for doi, value in sorted(totals.items())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--classification", type=Path, required=True)
    parser.add_argument("--mode", choices=PINS, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    rows = list(compare(args.evidence, args.source, args.classification, args.mode))
    by_doi = increments(rows)
    with staged_output(args.out_dir, directory=True) as dest:
        with (dest / "candidate-pairs.tsv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        with (dest / "per-doi-delta.tsv").open("x", encoding="utf-8", newline="") as stream:
            columns = ["doi", *(f"{name}_{group}" for group in GROUPS for name in COUNTS)]
            writer = csv.DictWriter(stream, columns, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            for doi, values in by_doi.items():
                writer.writerow({"doi": doi, **values})
