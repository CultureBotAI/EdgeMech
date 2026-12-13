"""Compare native BacDive DOI/PMID citations with a saved library catalogue.

Inputs are the frozen same-item DOI archive (#522) and a pinned catalogue.
Output is a TSV of identifier matches; it records catalogue presence only.
EdgeMech DOI coverage, 2026-12-13.
"""

import argparse
import csv
import gzip
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from tabulate_bacdive_doi_holdings import PUBLICATIONS, doi_keys

NATIVE_SHA = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"
HEADER = (
    "doi",
    "numbered_mentions",
    "bibliography_mentions",
    "mentions_with_same_item_pmid",
    "same_item_pmids",
    "doi_publication_records",
    "pmid_publications_with_matching_doi",
    "pmid_publications_without_doi",
    "pmid_publications_with_other_doi",
    "pmid_nonpublication_records",
)


def catalogue_rows(works, catalog):
    """Keep each citation's actual PMID with each matching catalogue record."""
    doi_publications = defaultdict(set)
    by_pmid = defaultdict(set)
    for pin, record in catalog.items():
        if record["kind"] in PUBLICATIONS:
            for doi in doi_keys(record):
                doi_publications[doi].add(pin)
        for name in record["identifiers"]:
            scheme, _, pmid = name.partition(":")
            if scheme.casefold() == "pmid" and pmid.isascii() and pmid.isdecimal():
                by_pmid[pmid].add(pin)

    for doi, item in works.items():
        pmids = sorted(item["same_item_pmids"])
        matches = {"matching": [], "absent": [], "other": [], "nonpublication": []}
        for pmid in pmids:
            for pin in sorted(by_pmid.get(pmid, ())):
                row = catalog[pin]
                keys = doi_keys(row)
                if row["kind"] not in PUBLICATIONS:
                    group = "nonpublication"
                elif doi in keys:
                    group = "matching"
                elif keys:
                    group = "other"
                else:
                    group = "absent"
                matches[group].append(f"{pmid}={pin}")
        counts = item["mentions"]
        yield (
            doi,
            counts.get("reference_doi", 0),
            counts.get("bibliography_doi", 0),
            counts.get("with_same_item_pmid", 0),
            "|".join(pmids),
            "|".join(sorted(doi_publications.get(doi, ()))),
            *("|".join(matches[k]) for k in ("matching", "absent", "other", "nonpublication")),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--same-item", required=True, type=Path)
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--catalog-sha256", required=True)
    parser.add_argument("--only-doi", help="Limit the output to one control")
    args = parser.parse_args()
    archive = args.same_item.read_bytes()
    snapshot = args.catalog.read_bytes()
    if hashlib.sha256(archive).hexdigest() != NATIVE_SHA:
        parser.error("Expected the complete September same-item v3 archive")
    if hashlib.sha256(snapshot).hexdigest() != args.catalog_sha256:
        parser.error("Catalogue digest mismatch")
    works = json.loads(gzip.decompress(archive))["doi_keys"]
    if args.only_doi is not None:
        if args.only_doi not in works:
            parser.error("Requested DOI is outside the same-item archive")
        works = {args.only_doi: works[args.only_doi]}
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(catalogue_rows(works, json.loads(snapshot)))


if __name__ == "__main__":
    main()
