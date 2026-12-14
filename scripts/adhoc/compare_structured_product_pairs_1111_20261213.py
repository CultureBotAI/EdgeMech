"""Compare frozen structured citation pairs to the signed 1,111-original field layers.

Inputs: authenticated private citation report, preceding layer tables and cohort.
Output: local pair identities, overlap roles and cohort flags. EdgeMech, 2026-12-13.
"""

import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path

from bacdive_oxygen_citation_paths import FIELD_MAP, PINS, RELEASE, verified_database
from bacdive_product_citation_coverage_20261213 import (
    CATALOGUE,
    CATALOGUE_SHA,
    checked_bytes,
    qualified_catalogue_pairs,
)
from bacdive_product_citation_paths import MANIFEST_SHA, earlier_rows
from kg_microbe_curation.identity import occurrence_id

# The substrate- and organism-independent full citation lookup is reproduced by the
# adjacent product reader. This comparison intentionally binds the dated 1,111 inputs.
REPORT_SHA = "644689dc5df6812a4d56b8c97bcab7a24795637ebdc6e709365db89512f9df55"
OXYGEN = "bacdive-oxygen-combined-field-independent-1102-20261213/oxygen-399.tsv"
PRODUCTS = "bacdive-three-product-citations-20261213/verified-full.json"
PIGMENT = "bacdive-bacteriochlorophyll-a-field-citations-1109-20261213/per-original.tsv"
KETO = "bacdive-two-ketogluconate-production-citations-1110-20261213/coverage.tsv"
LI = "li-166208-five-field-citation-controls-1109-20261213/five-field-crosswalk.tsv"
COHORT = "non-subclass-predicate-coverage-1111-20261213/cohort.sqlite"
DIGESTS = {
    CATALOGUE: CATALOGUE_SHA,
    OXYGEN: "0cfdb256b1d21ba4a608e36498915b463e50100fe484961c10564d7b6f4929e1",
    PRODUCTS: "a1e1769ac84db79bb0b6271bb45b5f02b4c9f9c91b38217110395765dc985299",
    PIGMENT: "9a54af7849b3be09318968179fac3da721c42d66a2cc25a245d0282dac728193",
    KETO: "2658662da97b04f35e7ef26350617428ecf1820f5b1f02f2a6a1a20575486152",
    LI: "0168ea1d5ed41a6d66ac14b5cc5b32cea3b7e786ac540300b9aa6812194d1f2f",
    COHORT: "4158044c62d2f1f069db03f5234dea20cd6998c13d365eb27e21422c5909571e",
}


def pair(row, doi, hash_column="row_sha256"):
    return int(row["ordinal"]), row["occurrence_id"], row[hash_column], doi


def preceding_layers(root):
    def table(name):
        data = checked_bytes(root / name, DIGESTS[name])
        return csv.DictReader(io.StringIO(data.decode()), delimiter="\t")

    layers = defaultdict(set)
    for key in qualified_catalogue_pairs(table(CATALOGUE)):
        layers[key].add("catalogue")
    for line in checked_bytes(root / OXYGEN, DIGESTS[OXYGEN]).decode().splitlines():
        ordinal, digest, doi = line.split("\t")
        ordinal = int(ordinal)
        occurrence = occurrence_id(
            manifest_sha256=MANIFEST_SHA, member=Path(RELEASE).name, member_sha256=PINS[RELEASE],
            row_number=ordinal, row_sha256=digest,
        )
        layers[ordinal, occurrence, digest, doi].add("oxygen")
    for row in json.loads(checked_bytes(root / PRODUCTS, DIGESTS[PRODUCTS]))["rows"]:
        for doi in row["additional_dois"]:
            layers[pair(row, doi)].add("three_products")
    for row in table(PIGMENT):
        if row["field_paper_doi"]:
            layers[pair(row, row["field_paper_doi"], "release_sha256")].add("pigment")
    for row in table(KETO):
        if row["qualified_literal_doi"]:
            layers[pair(row, row["qualified_literal_doi"])].add("ketogluconates")
    li = {pair(row, row["doi"]): row["source_role"] for row in table(LI)}
    return layers, li


def compare(root, report, pilot_ordinal=None):
    rows = json.loads(checked_bytes(report, REPORT_SHA))["rows"]
    if pilot_ordinal is not None:
        rows = [row for row in rows if row["ordinal"] == pilot_ordinal]
        if len(rows) != 1:
            raise ValueError("No unique pilot original")
    layers, li = preceding_layers(root)
    cohorts = defaultdict(set)
    with verified_database(root / COHORT, DIGESTS[COHORT]) as db:
        for cohort, ordinal, occurrence, digest in db.execute("SELECT co,o,occ,h FROM cohort"):
            cohorts[ordinal, occurrence, digest].add(cohort)
    with verified_database(root / FIELD_MAP, PINS[FIELD_MAP]) as db:
        for row in rows:
            if not row["conservative_dois"]:
                continue
            identity = (row["ordinal"], row["occurrence_id"], row["row_sha256"])
            previous = earlier_rows(db, *identity)
            strict = {r["doi"] for r in previous if r["sole_or_all"]}
            if strict != set(row["existing_strict_dois"]):
                raise ValueError("Seven-map comparison differs from the source report")
            for doi in row["conservative_dois"]:
                key = (*identity, doi)
                signed = set(layers.get(key, ()))
                if doi in strict:
                    signed.add("seven")
                members = cohorts.get(identity, ())
                yield (
                    *key, ",".join(sorted(signed)), li.get(key, ""),
                    int(not signed), int(not signed and key not in li),
                    int("combined" in members), int("public_origin" in members),
                    int("registered" in members),
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot-ordinal", type=int)
    args = parser.parse_args()
    rows = list(compare(args.evidence, args.report, args.pilot_ordinal))
    with args.out.open("x", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(("ordinal", "occurrence_id", "row_sha256", "doi", "prior_signed_layers",
                         "prior_li_role", "outside_signed", "outside_signed_and_li",
                         "mixed", "public_m5", "registered_m5"))
        writer.writerows(rows)


if __name__ == "__main__":
    main()
