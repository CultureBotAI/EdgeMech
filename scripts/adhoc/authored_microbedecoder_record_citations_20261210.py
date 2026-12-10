"""Audit native CSV citation routes for the 43 #711 originals without explicit release locators.

On 2026-12-10 this reader joins authenticated release rows, the MicrobeDecoder CSV,
reviewed strain corrections and the frozen BacDive citation catalogue. The private
result carries source-item pointers and bibliographic identities, with no claim credit.
"""

import argparse
import csv
import gzip
import io
import json
import re
from bisect import bisect_left
from collections import Counter
from pathlib import Path

from bacdive_occurrence_doi_identities_20261210 import (
    DOI_CENSUS,
    PMID_DISPOSITIONS,
    TYPED_ROLES,
    citation_identity,
    load_identities,
)
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import (
    CATALOG,
    CATALOG_READBACK,
    CENSUS,
    RAW,
    SCOPE,
    checked,
    digest,
    open_lookup,
    record_citations,
)
from replay_authored_bacdive_citations_20261210 import encoded, prepare_output_directory

CSV_SHA = "0c6ff730a108720a5d6972400f2bccf2eca8621713b62736abdf5df0fb188c95"
INDEX = "255496781032882de66f962c3df0b7bfe605629bb538fdd433d8101d7698dc2f"
ASSEMBLIES = "763e5995ff08315fd2e3a2db2ff316523ff97e565e87cd933c252baddfcf46f8"
SYNONYMS = "bd43a72a27d4273680c1a70db0ce2527850e5584212f0ea3df254f2595a7a2b9"
DEPOSIT = "c38217c327a90ef9490baeb5fccb7636f2efdb0f8d7c24fd9bc18ff7d4b89fd6"
EIGHT = "38c780a7eac78f63d370283ee1d0097cf70aab67c1ecaaecf94b6388e1c57f9e"
METHYLOBACILLUS = "732f9671da32f3280e3ab9951d0627e9152132bbdb2feeba29885d6851545a2f"
POLICY = "51c802a0650833d92d43707fd3705f1bba8d7b90f1e2a9a34b68b9562acab044"
PRIOR_KEYS = "4326090e64de39c599e286b4f9a1b604e13ac68b1a5f38208994c5c03d6a07db"
NATIVE = re.compile(rf"sha256:{CSV_SHA}#record=([1-9][0-9]*)")


def prior_evidence(root):
    assembly = json.loads(gzip.decompress(checked(root / "rosenbergiella-16880055/full-v4.json.gz", ASSEMBLIES)))
    later = json.loads(checked(root / "taxon-7773546/citation-full-v3.json", SYNONYMS))
    deposit = json.loads(checked(root / "parundibacterium-7779195/assessment.json", DEPOSIT))
    by_row = {}
    for witness in assembly["release_occurrences"] + later["added_occurrences"]:
        if witness["citation_record_basis"] != "unassessed_native_id":
            by_row[witness["native_row"]] = witness
    if deposit["decision"] != "accept_record_bibliography_owner":
        raise ValueError("Expected the independently accepted record-bibliography owner")
    by_row[deposit["native_row"]] = {
        **deposit, "citation_record_basis": deposit["decision"], "citation_record_indices": [deposit["raw_index"]]
    }
    reports = root / "eight-individual-taxon-crosswalks-20261209/full-final"
    for binding in json.loads(checked(reports / "readback.json", EIGHT))["occurrences"]:
        case = json.loads(checked(reports / str(binding["ordinal"]) / "assessment.json",
                                  binding["assessment_sha256"]))
        if case["ordinal"] != binding["ordinal"] or case["occurrence_id"] != binding["occurrence_id"]:
            raise ValueError("Source-strain citation witness has inconsistent release identity")
        owner = case["source_bacdive_bibliography"]
        number = case["native_record"]
        if number in by_row:
            existing = by_row[number]
            if (existing["bacdive_id"], existing["citation_record_indices"]) != (
                owner["bacdive_id"], [owner["raw_index"]]
            ):
                raise ValueError("Prior source-strain citation owners conflict")
            continue
        by_row[number] = dict(ordinal=case["ordinal"], bacdive_id=owner["bacdive_id"],
                              citation_record_basis="prior_source_strain_bibliography",
                              citation_record_indices=[owner["raw_index"]])
    prior = json.loads(checked(root / "methylobacillus-7681029/record-citations.json", METHYLOBACILLUS))
    row, source = prior["release"], prior["source"]
    if (row["bacdive_id"], row["citation_record_indices"]) != (source["bacdive_id"], [source["raw_index"]]):
        raise ValueError("Prior Methylobacillus record citation binding changed")
    by_row[row["native_row"]] = dict(row, citation_record_basis="prior_source_strain_bibliography")
    return by_row


def source_ids(data):
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="surrogateescape", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or reader.fieldnames.count("BacDive_ID") != 1:
            raise ValueError("Expected one BacDive_ID column")
        return {number: row["BacDive_ID"] for number, row in enumerate(reader, 1)}


def select_owner(number, bacdive_id, reported_indices, witnesses, holds):
    witness = witnesses.get(number)
    if witness:
        if witness["bacdive_id"] != bacdive_id:
            raise ValueError("Reviewed native row disagrees with its reported ID")
        return witness["citation_record_basis"], witness["citation_record_indices"], witness["ordinal"]
    if (number, bacdive_id) in holds:
        return "withheld_by_existing_join_policy", [], None
    if len(reported_indices) != 1:
        return ("ambiguous_catalog_records" if reported_indices else "missing_catalog_record"), [], None
    return "reported_native_id", reported_indices, None


def native_route(locator, cells):
    match = NATIVE.fullmatch(locator)
    if not match:
        status = "malformed_pinned_csv_locator" if CSV_SHA in locator else "no_pinned_csv_locator"
        return status, None, None
    number = int(match[1])
    if number not in cells:
        raise ValueError("Authenticated source_record points outside the pinned CSV")
    cell = cells[number]
    if not re.fullmatch(r"[1-9][0-9]*", cell):
        return ("absent_native_id" if cell in ("", "NA") else "unparsed_native_id"), number, cell
    return "single_native_id", number, cell


def occurrence(reader, previous, cells, witnesses, holds, identities):
    ordinal = previous["ordinal"]
    bound = reader.lookup(ordinal, previous["occurrence_id"])
    if (bound["row_sha256"], bound["record_resolution"], bound["scope_disposition"]) != (
        previous["row_sha256"], "no_explicit_locator", "eligible"
    ):
        raise ValueError("Prior and reopened release records disagree")
    part = bisect_left(reader.ends, ordinal)
    table, _ = reader.shard(part)
    raw = table["source_row"][ordinal - reader.census["partitions"][part]["first_row"]].as_py()
    edge = dict(zip(reader.census["source"]["header"], raw.decode().rstrip("\r\n").split("\t"), strict=True))
    locator = edge["source_record"]
    state, number, cell = native_route(locator, cells)
    result = {
        "ordinal": ordinal, "occurrence_id": bound["occurrence_id"], "row_sha256": bound["row_sha256"],
        "release_primary_source": edge["primary_knowledge_source"], "source_record": locator,
        "native_data_row": number, "bacdive_id_cell": cell, "disposition": state,
        "reported_raw_indices": [], "evidence_ordinal": None, "citation_records": [],
    }
    if state != "single_native_id":
        return result
    source_id = int(cell)
    indices = [row[0] for row in reader.db.execute(
        "SELECT record_index FROM records WHERE bacdive_id=? ORDER BY record_index", (source_id,)
    )]
    state, selected, prior = select_owner(number, source_id, indices, witnesses, holds)
    result.update(disposition=state, reported_raw_indices=indices, evidence_ordinal=prior)
    for i in selected:
        (actual_id,) = reader.db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (i,)).fetchone()
        if state == "reviewed_strain_correction":
            expected = witnesses[number]["strain_link_review"]["corrected_bacdive_id"]
            if actual_id != expected or actual_id == source_id:
                raise ValueError("Corrected citation owner differs from its independent source")
        elif indices != [i] or actual_id != source_id:
            raise ValueError("Selected source record differs from the unique reported ID")
        rec = record_citations(reader.db, i, reader.malformed.get((i, actual_id), []))
        for mention in rec["doi_occurrences"]:
            if mention["role"] in TYPED_ROLES:
                mention["identity"] = citation_identity(actual_id, mention, *identities)
        result["citation_records"].append({
            "record_index": i, "bacdive_id": actual_id, "doi_occurrences": rec["doi_occurrences"],
            "malformed_source_doi_leads": rec["malformed_source_doi_leads"],
        })
    return result


def count_cases(rows, prior):
    keys, datasets, owners, routes = set(), set(), set(), Counter()
    for row in rows:
        per_case = set()
        for record in row["citation_records"]:
            owners.add(record["record_index"])
            for mention in record["doi_occurrences"]:
                identity = mention.get("identity", {})
                if "acquisition_doi" in identity:
                    per_case.add(identity["acquisition_doi"])
                if "dataset_doi" in identity:
                    datasets.add(identity["dataset_doi"])
        keys.update(per_case)
        if per_case:
            routes["originals_with_acquisition_keys"] += 1
            routes["original_acquisition_pairs"] += len(per_case)
    return dict(originals_with_acquisition_keys=routes["originals_with_acquisition_keys"],
                original_acquisition_pairs=routes["original_acquisition_pairs"],
                distinct_raw_citation_records=len(owners), distinct_acquisition_keys=len(keys),
                acquisition_keys_outside_711=sorted(keys-prior), distinct_straininfo_dataset_keys=len(datasets),
                dispositions=dict(sorted(Counter(r["disposition"] for r in rows).items())))


def run(args):
    root = args.source_root
    prior = json.loads(checked(root / "authored-bacdive-citation-replay-20261210/final/index-full.json", INDEX))
    cohort = {r["ordinal"]: r for r in prior["rows"] if r["record_resolution"] == "no_explicit_locator"}
    if len(prior["rows"]) != 167 or len(cohort) != 43:
        raise ValueError("Unexpected reviewed release cohort")
    selected = sorted(cohort) if args.ordinal is None else [args.ordinal]
    if set(selected) - cohort.keys():
        raise ValueError("Original is outside the residual cohort")
    cells = source_ids(checked(args.database_csv, CSV_SHA))
    policy = json.loads(checked(args.join_policy, POLICY))
    if policy["source_sha256"] != CSV_SHA or policy["source_records"] != len(cells):
        raise ValueError("Quarantine policy and native CSV disagree")
    holds = {(r["ordinal"], int(r["bacdive_id"])) for r in policy["decisions"]
             if r["disposition"] == "quarantine_contradicted_record_join"}
    witnesses = prior_evidence(root)
    prior_keys = set(json.loads(checked(root / "authored-shared-library-availability-20261210/full-716.json",
                                        PRIOR_KEYS))["keys"])
    identities = load_identities(root / "bacdive-99-reuse-check-20261210/integrated-full.json.gz",
                                 root / "bacdive-nlm-deleted-pmids-20261210/full-700.json")
    with open_lookup(args.census, root / "selected-review-scope-v1", root / "doi-full.sqlite",
                     root / "doi-full-readback-v2.json") as reader:
        rows = [occurrence(reader, cohort[n], cells, witnesses, holds, identities) for n in selected]
        pins = dict(release_manifest=reader.census["source"]["manifest_sha256"],
                    release_edge_member=reader.census["source"]["edge_member_sha256"],
                    census=CENSUS, scope=SCOPE, raw_bacdive=RAW, catalog=CATALOG,
                    catalog_verification=CATALOG_READBACK, doi_identities=DOI_CENSUS,
                    pmid_dispositions=PMID_DISPOSITIONS)
    output = dict(pins=dict(pins, index=INDEX, csv=CSV_SHA, assembly=ASSEMBLIES, synonyms=SYNONYMS,
                            deposit=DEPOSIT, eight=EIGHT, methylobacillus=METHYLOBACILLUS, policy=POLICY,
                            prior_keys=PRIOR_KEYS), eligible_residual=43,
                  source_extent="record-level bibliography and reference leads", scientific_credit=0,
                  rows=rows, summary=count_cases(rows, prior_keys))
    prepare_output_directory(args.out.parent)
    payload = encoded(output)
    publish(args.out, payload, allow_identical=True)
    print(digest(payload), len(rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source-root", "database-csv", "join-policy", "census", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--ordinal", type=int)
    run(p.parse_args())
