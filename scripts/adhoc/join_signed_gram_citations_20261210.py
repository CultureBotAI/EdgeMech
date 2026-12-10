"""Trace signed Gram occurrences to raw BacDive fields and DOI items, 2026-12-10.

Inputs: the private #616 release roster, raw BacDive JSON and verified DOI catalogue.
Output: a compressed private canary or cohort. Paper inspection and review are separate.
"""

import argparse
import gzip
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from count_bacdive_gram_oppositions_20261210 import private_read
from count_metatraits_accession_endpoints_20261209 import require
from join_opposed_gram_references_20261210 import CATALOG_SHA, bind_pair, load_catalog, record_dois
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

COHORT = "abe5889f836c554a3912c523179acae2bc4333f15e0df5bac0aa088ce2d52eb1"
SIGNS = {"METPO:1000698": "positive", "METPO:1000699": "negative"}
TYPED_ROLES = {"record_doi", "reference_doi", "bibliography_doi"}
INPUTS = {"signed_roster": COHORT, "raw_bacdive": RAW_SHA, "doi_catalogue": CATALOG_SHA}


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def release_rows(path):
    compressed = private_read(path)
    require(hashlib.sha256(compressed).hexdigest() == COHORT, "Unexpected signed release roster")
    roster = json.loads(gzip.decompress(compressed))
    rows = []
    for entry in roster["occurrences"]:
        if not entry["signed"]:
            continue
        strain = int(entry["subject"].removeprefix("kgmicrobe.strain:bacdive_"))
        rows.append({"ordinal": entry["ordinal"], "occurrence_id": entry["occurrence_id"],
                     "row_sha256": entry["row_sha256"], "bacdive_id": strain,
                     "sign": SIGNS[entry["object"]]})
    require(len(rows) == roster["signed_occurrences"] == len({r["ordinal"] for r in rows}),
            "Signed release cardinality mismatch")
    return rows


def source_records(selected, raw, catalogue):
    by_strain = defaultdict(list)
    with closing(sqlite3.connect(":memory:")) as db:
        load_catalog(db, catalogue, CATALOG_SHA)
        db.row_factory = sqlite3.Row
        expected = defaultdict(list)
        for index, strain in db.execute("SELECT record_index, bacdive_id FROM records ORDER BY record_index"):
            if strain in selected:
                expected[strain].append(index)
        for index, record in iter_records(raw):
            strain = record["General"]["BacDive-ID"]
            if strain in selected:
                source = bind_pair(record, index, {"bacdive_id": strain, "occurrences": {}},
                                   record_dois(db, index))
                by_strain[strain].append({k: source[k] for k in
                                         ("raw_index", "observations", "other_gram_values", "record_doi_mentions")})
        for strain in selected:
            require([s["raw_index"] for s in by_strain[strain]] == expected[strain],
                    f"Raw and catalogue record identities disagree for strain {strain}")
    return by_strain


def describe(row, records):
    if len(records) != 1:
        return {**row, "status": "missing_record" if not records else "ambiguous_record",
                "fields": [], "direct_doi_keys": [], "typed_record_roles": None, "has_reference_gap": None}
    record = records[0]
    typed_roles = sorted({d["role"] for d in record["record_doi_mentions"] if d["role"] in TYPED_ROLES})
    observations = record["observations"][row["sign"]]
    direct = set()
    gap = False
    for field in observations:
        gap |= not field["bindings"]
        for binding in field["bindings"]:
            if binding["resolution"] == "unique":
                direct.update(d["normalized_doi"] for d in binding["items"][0]["doi_mentions"])
            else:
                gap = True
    if not observations:
        status = "no_matching_raw_sign"
    elif direct:
        status = "matching_field_with_doi"
    elif typed_roles:
        status = "matching_field_record_dois_only"
    else:
        status = "matching_field_no_typed_doi"
    return {**row, "status": status, "fields": [f["field_pointer"] for f in observations],
            "direct_doi_keys": sorted(direct), "typed_record_roles": typed_roles, "has_reference_gap": gap}


def report(rows, sources, phase):
    selected = {r["bacdive_id"] for r in rows}
    entries = [describe(row, sources[row["bacdive_id"]]) for row in rows]
    counts = {}
    for sign in SIGNS.values():
        group = [r for r in entries if r["sign"] == sign]
        counts[sign] = {"occurrences": len(group), "by_status": dict(Counter(r["status"] for r in group)),
                        "with_unresolved_reference": sum(r["has_reference_gap"] is True for r in group),
                        "only_record_version_doi": sum(r["typed_record_roles"] == ["record_doi"] for r in group),
                        "distinct_direct_doi_keys": len({doi for r in group for doi in r["direct_doi_keys"]})}
    return {"phase": phase, "inputs": INPUTS, "occurrences": entries,
            "records_by_bacdive_id": {str(i): sources[i] for i in sorted(selected)},
            "summary": {"occurrences": len(entries), "distinct_subjects": len(selected), "by_sign": counts,
                        "distinct_direct_doi_keys": len({doi for r in entries for doi in r["direct_doi_keys"]})},
            "individual_assessments_added": 0, "calibration_admissions_added": 0,
            "production_admissions_added": 0}


def run(args):
    rows = release_rows(args.roster)
    pilot = [r for r in rows if r["ordinal"] == args.pilot_ordinal]
    require(len(pilot) == 1, "Pilot must identify one signed original")
    selected = rows if args.verified_canary else pilot
    sources = source_records({r["bacdive_id"] for r in selected}, args.raw, args.catalogue)
    canary = report(pilot, sources, "canary")
    result = canary
    if args.verified_canary:
        saved = private_read(args.verified_canary)
        require(gzip.decompress(saved) == canonical(canary), "Pilot differs from the previously saved canary")
        result = report(rows, sources, "full")
        result["canary_sha256"] = hashlib.sha256(saved).hexdigest()
    payload = canonical(result)
    save_once(args.out, gzip.compress(payload, compresslevel=6, mtime=0))
    stored = private_read(args.out)
    require(gzip.decompress(stored) == payload, "Persisted cohort readback differs")
    print(hashlib.sha256(stored).hexdigest(), json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "raw", "catalogue", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--pilot-ordinal", required=True, type=int)
    parser.add_argument("--verified-canary", type=Path)
    run(parser.parse_args())
