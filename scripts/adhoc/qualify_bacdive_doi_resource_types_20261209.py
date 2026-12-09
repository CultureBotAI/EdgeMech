"""Classify the documented StrainInfo dataset family in the frozen #402 and #393 rosters.

EdgeMech #431, 2026-12-09. Reopen the unchanged typed roster, accession report,
SQLite catalogue and one registered DataCite control. Output a private aggregate.
"""

import argparse
import gzip
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from export_typed_bacdive_doi_roster_20261209 import ACCESSIONS, TYPED, line_bytes, require
from lookup_release_bacdive_citations_20261209 import CATALOG, checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

ROSTER_RECEIPT = "ee7b878f127969ff0b9f6d77b22a23b2638e9a6adf1cd34f07c399453bf8bf9f"
DATACITE = "f7d6cfbcb79584e7b4d60d427395281116576892718c02115683662b866f3f68"
CONTROL = "10.60712/si-id49303.1"
SCHEME = re.compile(r"^10\.60712/si-id[0-9]+\.[0-9]+$")
SCHEME_SOURCE = "https://doi.org/10.1093/database/baaf059"


def describe(keys):
    datasets = {key for key in keys if SCHEME.fullmatch(key)}
    other = keys - datasets
    return {
        "typed_reference_or_bibliography_keys": len(keys),
        "straininfo_dataset_keys": len(datasets),
        "resource_type_unclassified_by_this_rule": len(other),
        "all_keys_plain_sha256": digest(line_bytes(keys)),
        "straininfo_dataset_keys_plain_sha256": digest(line_bytes(datasets)),
        "unclassified_keys_plain_sha256": digest(line_bytes(other)),
    }


def verify_control(registration):
    source = registration["data"]["attributes"]
    require(
        source["doi"] == CONTROL
        and source["types"]["resourceTypeGeneral"] == "Dataset"
        and source["titles"][0]["title"] == "StrainInfo SI-ID 49303.1"
        and source["url"] == "https://straininfo.dsmz.de/strain/49303",
        "DataCite control does not describe the expected strain dataset",
    )


def run(args):
    verify_control(json.loads(checked(args.datacite, DATACITE)))
    original = json.loads(checked(args.roster_receipt, ROSTER_RECEIPT))
    require(
        original["phase"] == "full"
        and original["source_roles"] == list(TYPED)
        and original["catalog_sha256"] == CATALOG
        and original["accession_source_sha256"] == ACCESSIONS,
        "Unexpected original roster authorities",
    )
    plain = gzip.decompress(checked(args.roster, original["gzip_sha256"]))
    require(digest(plain) == original["plaintext_sha256"], "Roster plaintext differs")
    keys = set(plain.decode().splitlines())
    require(
        line_bytes(keys) == plain and len(keys) == original["lines"],
        "Invalid roster order or duplicate key",
    )
    subset = json.loads(checked(args.accessions, ACCESSIONS))["result"]
    roles = subset["identifiers_by_role"]
    accession_keys = set(roles[TYPED[0]]) | set(roles[TYPED[1]])
    require(
        accession_keys <= keys
        and len(accession_keys) == subset["distinct_record_bibliographic_dois"],
        "Accession keys or subset relation changed",
    )
    if args.phase == "canary":
        require(CONTROL in accession_keys, "Control missing from the original accession population")
        keys = {CONTROL}
        accession_keys = {CONTROL}
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.catalog, CATALOG))
        db.execute("PRAGMA query_only=ON")
        sql = "SELECT DISTINCT normalized_doi FROM doi_occurrences WHERE role IN (?,?)"
        query_args = TYPED
        if args.phase == "canary":
            sql += " AND normalized_doi=?"
            query_args = (*TYPED, CONTROL)
        from_catalog = {row[0] for row in db.execute(sql, query_args)}
    require(from_catalog == keys, "Independent SQLite projection differs")
    return {
        "phase": args.phase,
        "basis": "DOI storage roles followed by the documented versioned StrainInfo DOI scheme",
        "source_roles": list(TYPED),
        "normalized_key_regex": SCHEME.pattern,
        "scheme_source": SCHEME_SOURCE,
        "datacite_control_doi": CONTROL,
        "datacite_response_sha256": DATACITE,
        "source_catalog_sha256": CATALOG,
        "immutable_roster_receipt_sha256": ROSTER_RECEIPT,
        "immutable_roster_gzip_sha256": original["gzip_sha256"],
        "accession_source_sha256": ACCESSIONS,
        "global": describe(keys),
        "accession": describe(accession_keys),
        "outside_accession": describe(keys - accession_keys),
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "roster-receipt", "accessions", "datacite", "catalog", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    result = encoded(run(args))
    save_once(args.out, result)
    require(
        not args.out.is_symlink()
        and args.out.stat().st_mode & 0o077 == 0
        and args.out.read_bytes() == result,
        "Persisted private summary differs",
    )
    print(digest(result), args.phase)
