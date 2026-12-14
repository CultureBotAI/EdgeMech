"""Trace BacDive evidence for EdgeMech occurrence 295096 (KG-Microbe #2172, 2026-12-10).

Inputs are the September-generating raw array and its reviewed DOI catalog. Write a
private JSON report to stdout. Keep assay fields, inferred links and paper identity
distinct from the MetaTraits observation group that generated this occurrence.
"""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    iter_records,
    nested_entries,
    qualified_field,
)

CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
PAPER = "10.1186/s12864-016-3338-2"
SPECIES = "Oenococcus oeni"
COLUMNS = "role, pointer, raw_token, normalized_doi, reference_pointer, reference_id"


def observations(index, record):
    section = "Physiology and metabolism"
    base = f"/{index}/{section}"
    physiology = record.get(section, {})
    for path, row in nested_entries(physiology, "metabolite utilization", base):
        if row.get("metabolite") == "L-rhamnose" or str(row.get("Chebi-ID")) == "62345":
            yield {
                "assay": "metabolite utilization", "activity": row.get("kind of utilization tested"),
                "analyte": row.get("metabolite"), "chebi": row.get("Chebi-ID"),
                **qualified_field(path + "/utilization activity", row.get("utilization activity"), row, index, record),
            }
    for name in physiology:
        if name.startswith("API "):
            for path, row in nested_entries(physiology, name, base):
                if "RHA" in row:
                    yield {"assay": name, "analyte": "RHA",
                           **qualified_field(path + "/RHA", row["RHA"], row, index, record)}


def project(index, record, db):
    number = record["General"]["BacDive-ID"]
    if db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (index,)).fetchone()[0] != number:
        raise ValueError("Raw record identity does not match DOI catalog")
    mentions = [dict(row) for row in db.execute(
        f"SELECT {COLUMNS} FROM doi_occurrences WHERE record_index=? ORDER BY pointer, start_char", (index,)
    )]
    fields = []
    for field in observations(index, record):
        owners = {ref["pointer"] for ref in field["refs"]}
        field["owner_doi_mentions"] = [
            item for item in mentions if item["role"] == "reference_doi" and item["reference_pointer"] in owners
        ]
        fields.append(field)
    return {
        "bacdive_id": number, "record_index": index,
        "strain_designation": record["Name and taxonomic classification"].get("strain designation"),
        "fields": fields, "all_record_doi_mentions": mentions,
    }


def load_catalog(db, catalog):
    snapshot = catalog.read_bytes()
    if hashlib.sha256(snapshot).hexdigest() != CATALOG:
        raise ValueError("Unrecognized DOI catalog")
    db.deserialize(snapshot)
    db.execute("PRAGMA query_only=ON")


def report(raw, catalog, one):
    with closing(sqlite3.connect(":memory:")) as db:
        load_catalog(db, catalog)
        db.row_factory = sqlite3.Row
        records = []
        for index, record in iter_records(raw):
            if record.get("Name and taxonomic classification", {}).get("species") == SPECIES:
                if one is None or record["General"]["BacDive-ID"] == one:
                    records.append(project(index, record, db))
        if not records or (one is not None and len(records) != 1):
            raise ValueError("No unique pilot or empty species selection")
        paper_roles = dict(db.execute(
            "SELECT role, count(*) FROM doi_occurrences WHERE normalized_doi=? GROUP BY role", (PAPER,)
        ))
    return {"ordinal": 295096, "raw_sha256": RAW_SHA, "catalog_sha256": CATALOG, "only_bacdive_id": one,
            "species_field": SPECIES, "records": records, "independent_paper_doi": PAPER,
            "matching_catalog_mentions_by_role_all_species": paper_roles, "scientific_reviews_added": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--only-bacdive-id", type=int)
    args = parser.parse_args()
    print(json.dumps(report(args.raw, args.catalog, args.only_bacdive_id), indent=2, ensure_ascii=False))
