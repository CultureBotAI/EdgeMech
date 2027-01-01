"""Tabulate exact DOI holdings across a BacDive citation roster, 2026-12-13.

Inputs are a gzipped work TSV, a stock shared-literature catalogue snapshot
and its authenticated object-audit JSON. Output is a TSV on stdout. This
supports the EdgeMech BacDive citation coverage audit without fetching papers.
"""

import argparse
import csv
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path

PUBLICATIONS = {"abstract", "fulltext", "pdf", "supplement"}
AUDIT_STATES = {
    "verified_local_bytes",
    "catalog_only",
    "object_integrity_failure",
    "pdf_header_missing",
}
HEADER = (
    "doi",
    "publication_catalog_records",
    "verified_publication_records",
    "verified_abstract_records",
    "verified_body_records",
    "checked_without_verified_payload",
    "unchecked_publication_records",
    "other_catalog_records",
)


def doi_keys(record):
    return {
        name[4:].casefold() for name in record["identifiers"] if name.casefold().startswith("doi:")
    }


def checked_matches(catalog, audit):
    checked = {}
    seen_records = set()
    for row in audit["objects"]:
        pin = row["record_sha256"]
        if pin in seen_records:
            raise ValueError(f"Repeated object verification for {pin}")
        seen_records.add(pin)
        record = catalog[pin]
        if record["kind"] not in PUBLICATIONS or any(
            record[key] != row[key] for key in ("kind", "size_bytes", "object_sha256")
        ):
            raise ValueError(f"Audit disagrees with catalogue record {pin}")
        keys = row["matching_dois"]
        if not keys or not set(keys) <= doi_keys(record):
            raise ValueError(f"Audit DOI differs from catalogue record {pin}")
        if row["state"] not in AUDIT_STATES:
            raise ValueError(f"Unknown object verification state for {pin}")
        for key in keys:
            pair = (key, pin)
            if pair in checked:
                raise ValueError(f"Repeated audit pair {pair}")
            checked[pair] = row["state"]
    return checked


def holdings(work_keys, catalog, audit):
    checked = checked_matches(catalog, audit)
    matches = defaultdict(list)
    for pin, record in catalog.items():
        for key in doi_keys(record):
            matches[key].append((pin, record["kind"]))

    for key in work_keys:
        records = matches.get(key, ())
        publications = [(pin, kind) for pin, kind in records if kind in PUBLICATIONS]
        measured = [
            (checked[key, pin], kind) for pin, kind in publications if (key, pin) in checked
        ]
        verified = [kind for state, kind in measured if state == "verified_local_bytes"]
        yield (
            key,
            len(publications),
            len(verified),
            verified.count("abstract"),
            sum(kind in {"pdf", "fulltext"} for kind in verified),
            len(measured) - len(verified),
            len(publications) - len(measured),
            len(records) - len(publications),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--works", required=True, type=Path)
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--only-doi")
    args = parser.parse_args()
    with gzip.open(args.works, "rt", encoding="utf-8", newline="") as stream:
        keys = [row["doi"] for row in csv.DictReader(stream, delimiter="\t")]
    if (
        not keys
        or len(set(keys)) != len(keys)
        or any(not k or k != k.strip().casefold() for k in keys)
    ):
        raise ValueError("Expected distinct normalized DOI keys in input order")
    if args.only_doi is not None:
        if args.only_doi not in keys:
            parser.error("Requested DOI is outside the roster")
        keys = [args.only_doi]
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(
        holdings(keys, json.loads(args.catalog.read_bytes()), json.loads(args.audit.read_bytes()))
    )


if __name__ == "__main__":
    main()
