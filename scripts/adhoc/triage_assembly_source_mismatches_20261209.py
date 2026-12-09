"""Trace the remaining September assembly citation mismatches, 2026-12-09.

Follow-up to EdgeMech #446. Inputs are the frozen cohort, CSV, GSS, raw BacDive
download, citation catalogue and accepted two-case supplement. Output is a
private, occurrence-indexed source lookup for individual review.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from inventory_assembly_bacdive_citations_20261209 import record_witness, strain_context
from lookup_release_bacdive_citations_20261209 import SCOPE, checked, open_lookup
from plan_microbedecoder_assembly_locators_20261209 import (
    CSV_SHA,
    POLICY,
    RECORD,
    direct_token,
    id_disposition,
    source_fields,
)
from prepare_bacdive_citation_20261208 import digest, encoded
from summarize_bacdive_locator_join_20261209 import CATALOG, MEMBER, RAW, RELEASE
from supplement_assembly_citation_routes_20261209 import GSS, save_verified_private
from verify_assembly_citation_correction_20261209 import require
from verify_bacdive_citation_sidecars_20261208 import iter_records

COHORT = "7db0afbc4ed6e717a893869f7a5656a3661d1ec9b8c32b204371b8c7ef7fb0de"
SUPPLEMENT = "bd43a72a27d4273680c1a70db0ce2527850e5584212f0ea3df254f2595a7a2b9"


def remaining_rows(cohort, native, accepted, holds):
    remaining = []
    mismatches = set()
    for row in cohort["rows"]:
        native_row = int(RECORD.fullmatch(row["source_record"])[1])
        lpsn, assembly_cell, bacdive, strain = native[native_row]
        target = row["subject"].removeprefix("lpsn:")
        assembly = row["object"].removeprefix("ncbi.assembly:")
        version_matches = direct_token(assembly_cell, assembly)
        if target == lpsn and version_matches:
            continue
        ordinal = row["ordinal"]
        mismatches.add(ordinal)
        if ordinal not in accepted:
            remaining.append(
                dict(
                    ordinal=ordinal,
                    occurrence_id=row["occurrence_id"],
                    row_sha256=row["row_sha256"],
                    native_row=native_row,
                    native_lpsn=lpsn,
                    released_lpsn=target,
                    assembly=assembly,
                    native_assembly_cell=assembly_cell,
                    literal_assembly_matches=version_matches,
                    native_bacdive_id=bacdive,
                    native_bacdive_id_class=id_disposition(bacdive),
                    native_strain_cell=strain,
                    held_in_join_policy=(native_row, bacdive) in holds,
                )
            )
    require(
        len(mismatches) == 187 and accepted <= mismatches and len(remaining) == 185,
        "Original literal-mismatch partition or prior overlay differs",
    )
    return remaining


def gss_route(source, released, gss):
    original, target = gss.get(source), gss.get(released)
    if not original or not target:
        return "missing_gss_id"
    if source == released:
        return "same_id"
    if original["record_lnk"] != released:
        return "no_direct_gss_link"
    status = {token.strip() for token in original["status"].lower().split(";")}
    accepted = {token.strip() for token in target["status"].lower().split(";")}
    source_terms = {"synonym", "synonym, not recommended for medical use"}
    target_terms = {"correct name", "correct name, recommended for medical use"}
    if status & source_terms and accepted & target_terms and not target["record_lnk"]:
        return "direct_synonym_to_correct_name"
    return "direct_gss_link_other_status"


def run(args):
    cohort = json.loads(gzip.decompress(checked(args.cohort, COHORT)))
    require(
        (
            cohort["release_manifest_sha256"],
            cohort["member_sha256"],
            cohort["selected_scope_sha256"],
            len(cohort["rows"]),
        )
        == (RELEASE, MEMBER, SCOPE, 15584),
        "Unexpected September cohort",
    )
    supplement = json.loads(checked(args.supplement, SUPPLEMENT))
    accepted = {r["ordinal"] for r in supplement["added_occurrences"]}
    policy = json.loads(checked(args.join_policy, POLICY))
    holds = {
        (r["ordinal"], r["bacdive_id"])
        for r in policy["decisions"]
        if r["disposition"] == "quarantine_contradicted_record_join"
    }
    rows = remaining_rows(cohort, source_fields(args.microbedecoder), accepted, holds)
    if args.phase == "canary":
        rows = rows[:1]
    gss = {
        r["record_no"]: r
        for r in csv.DictReader(io.StringIO(checked(args.gss, GSS).decode("utf-8-sig"), newline=""))
    }
    wanted = {
        int(r["native_bacdive_id"])
        for r in rows
        if r["native_bacdive_id_class"] == "single_decimal_bacdive_id"
    }
    raw_by_id = defaultdict(list)
    for i, raw in iter_records(args.raw):
        bid = raw["General"]["BacDive-ID"]
        if bid in wanted:
            raw_by_id[bid].append((i, raw))
    records = {}
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as lookup:
        for row in rows:
            check = lookup.lookup(row["ordinal"], row["occurrence_id"])
            require(
                check["scope_disposition"] == "eligible"
                and check["row_sha256"] == row["row_sha256"],
                "Original eligible occurrence differs",
            )
            row["gss_route"] = gss_route(row["native_lpsn"], row["released_lpsn"], gss)
            row["gss_rows"] = {
                gid: {
                    k: gss[gid][k]
                    for k in (
                        "record_lnk",
                        "status",
                        "genus_name",
                        "sp_epithet",
                        "subsp_epithet",
                        "nomenclatural_type",
                    )
                }
                for gid in (row["native_lpsn"], row["released_lpsn"])
                if gid in gss
            }
            row["raw_record_candidates"] = []
            if row["native_bacdive_id_class"] == "single_decimal_bacdive_id":
                bid = int(row["native_bacdive_id"])
                for i, raw in raw_by_id[bid]:
                    if i not in records:
                        records[i] = record_witness(
                            lookup.db, i, raw, lookup.malformed.get((i, bid), [])
                        )
                    row["raw_record_candidates"].append(
                        dict(
                            raw_index=i,
                            **strain_context(raw, i, row["assembly"], row["native_strain_cell"]),
                        )
                    )
    return dict(
        format="edgemech-remaining-assembly-citation-candidates/v1",
        phase=args.phase,
        release_manifest_sha256=RELEASE,
        edge_member_sha256=MEMBER,
        scope_manifest_sha256=SCOPE,
        cohort_sha256=COHORT,
        accepted_supplement_sha256=SUPPLEMENT,
        native_csv_sha256=CSV_SHA,
        raw_sha256=RAW,
        catalog_sha256=CATALOG,
        gss_sha256=GSS,
        join_policy_sha256=POLICY,
        gss_counts=dict(Counter(row["gss_route"] for row in rows)),
        native_id_counts=dict(Counter(row["native_bacdive_id_class"] for row in rows)),
        occurrences=rows,
        raw_records=[records[i] for i in sorted(records)],
        additional_verified_citation_routes=0,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    for option in (
        "cohort",
        "supplement",
        "microbedecoder",
        "join-policy",
        "gss",
        "raw",
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "out",
    ):
        parser.add_argument("--" + option, required=True, type=Path)
    args = parser.parse_args()
    payload = encoded(run(args))
    save_verified_private(args.out, payload)
    print(digest(payload), args.phase)


if __name__ == "__main__":
    main()
