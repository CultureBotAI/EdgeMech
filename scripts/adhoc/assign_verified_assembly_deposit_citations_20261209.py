"""Assign BacDive bibliographies to frozen September assembly rows, 2026-12-09.

Follow-up to EdgeMech #446, #454 and #455. Read two authenticated source
inventories, the original eligible release, the six special GSS decisions and
prior citation ledgers. Save a private occurrence-level overlay with the full
raw citation witnesses and a disjoint, reproducible coverage count.
"""

import argparse
import gzip
import json
from bisect import bisect_left
from pathlib import Path

from corroborate_residual_gtdb_strain_identifiers_20261209 import INPUTS
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from plan_microbedecoder_assembly_locators_20261209 import CSV_SHA
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import (
    BASE_READBACK,
    differential,
    save_verified_private,
)
from triage_assembly_source_mismatches_20261209 import SUPPLEMENT, gss_route
from verify_assembly_bacdive_k24_hold_20261209 import V4
from verify_assembly_citation_correction_20261209 import DOI_FIELDS, index, require

from edgemech.evidence_campaign import references

GTDB_FULL = "e0e0c930e4eae537fda388f8b928801829b04870da6f3c4efa0411f312a2f9cc"
SIX = "34321250a63b2a7fc21cb0db4fc6b3a7f7620d0f5c75772bad9a9c8a0927906b"
CANARY = 7682713


def release_source(reader, row):
    """Bind the unique source row and exclude routes counted in the earlier union."""
    ordinal = row["ordinal"]
    bound = reader.lookup(ordinal, row["occurrence_id"])
    require(
        bound["scope_disposition"] == "eligible"
        and bound["row_sha256"] == row["row_sha256"]
        and not bound["release_locators"]
        and not bound["unresolved_release_inputs"],
        "Wrong release row, ontology exclusion or pre-existing BacDive route",
    )
    part = bisect_left(reader.ends, ordinal)
    table, _ = reader.shard(part)
    offset = ordinal - reader.census["partitions"][part]["first_row"]
    raw = table.slice(offset, 1).to_pylist()[0]["source_row"]
    header = reader.census["source"]["header"]
    edge = dict(zip(header, raw.decode().rstrip("\r\n").split("\t"), strict=True))
    source = f"sha256:{CSV_SHA}#record={row['native_row']}"
    fields = (
        "subject",
        "predicate",
        "object",
        "relation",
        "primary_knowledge_source",
        "source_record",
    )
    require(
        tuple(edge[k] for k in fields)
        == (
            "lpsn:" + row["released_lpsn"],
            "biolink:close_match",
            "ncbi.assembly:" + row["assembly"],
            "skos:closeMatch",
            "infores:microbedecoder",
            source,
        ),
        "Released source identity differs or overlaps a strain-accession endpoint",
    )
    keys, warnings = references(edge)
    require(not keys and not warnings, "Existing or unresolved graph publication route")
    return source


def bind(row, proof, records, special, reader):
    common = (
        "ordinal",
        "occurrence_id",
        "row_sha256",
        "native_row",
        "native_lpsn",
        "released_lpsn",
        "native_strain_cell",
    )
    require(
        all(row[k] == proof[k] for k in common) and not row["held_in_join_policy"],
        "Source mismatch or held native join",
    )
    require(
        row["native_bacdive_id_class"] == "single_decimal_bacdive_id"
        and row["native_bacdive_id"] == proof["reported_bacdive_id"]
        and row["assembly"] == proof["release_assembly"]
        and proof["release_metadata_hits"] == proof["native_metadata_hits"],
        "Unbound record or versioned assembly",
    )
    (meta,) = proof["release_metadata_hits"]
    (comparison,) = proof["token_comparisons"]
    (candidate,) = row["raw_record_candidates"]
    idx, bid = candidate["raw_index"], int(row["native_bacdive_id"])
    record = records[idx]
    deposits = set(comparison["three_source_deposits"])
    require(
        deposits
        and deposits <= set(candidate["shared_deposit_tokens"])
        and deposits <= set(comparison["raw_deposit_and_gtdb"])
        and deposits <= set(comparison["native_and_gtdb"])
        and comparison["metadata_row"] == [meta["source"], meta["data_ordinal"]]
        and proof["raw_indices_checked"] == [idx]
        and comparison["raw_index"] == idx
        and comparison["bacdive_id"] == record["bacdive_id"] == bid,
        "No uniquely owned three-source deposit",
    )
    require(
        reader.db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (bid,)).fetchall()
        == [(idx,)],
        "Ambiguous catalogued BacDive identity",
    )
    route = gss_route(row["native_lpsn"], row["released_lpsn"], row["gss_rows"])
    require(route == row["gss_route"] == proof["existing_gss_disposition"], "GSS path differs")
    ordinal = row["ordinal"]
    if ordinal in special:
        decision = special[ordinal]
        require(
            route == "direct_gss_link_other_status"
            and decision["record_citation_owner"] == "supported_for_this_source_row"
            and decision["occurrence_id"] == row["occurrence_id"]
            and decision["row_sha256"] == row["row_sha256"]
            and decision["raw_json_index"] == idx
            and decision["three_source_deposit"] in deposits,
            "Special GSS decision differs",
        )
    else:
        require(route in {"direct_synonym_to_correct_name", "same_id"}, "Unreviewed GSS link")
    source = release_source(reader, row)
    require(
        any(m["role"] in DOI_FIELDS for m in record["typed_mentions"]),
        "No typed reference or bibliography DOI in this record",
    )
    return dict(
        ordinal=ordinal,
        occurrence_id=row["occurrence_id"],
        row_sha256=row["row_sha256"],
        source_record=source,
        assembly=row["assembly"],
        bacdive_id=bid,
        gss_route=route,
        gtdb_metadata_row=comparison["metadata_row"],
        three_source_deposits=sorted(deposits),
        citation_record_indices=[idx],
        citation_record_basis="three_source_literal_collection_deposit",
    )


def run(args):
    residual = json.loads(checked(args.residual, INPUTS["full"]))
    proof = json.loads(checked(args.gtdb, GTDB_FULL))
    decisions = index(json.loads(checked(args.six, SIX))["decisions"], "ordinal")
    originals = index(residual["occurrences"], "ordinal")
    corroboration = index(proof["occurrences"], "ordinal")
    require(
        originals.keys() == corroboration.keys()
        and len(originals) == 185
        and len(decisions) == 6
        and proof["input_inventory_sha256"] == INPUTS["full"],
        "Parent rosters differ",
    )
    records = index(residual["raw_records"], "raw_index")
    selected = sorted(
        n for n, p in corroboration.items() if p["strain_status"] == "literal_deposit_in_all_three"
    )
    require(
        len(selected) == 120 and decisions.keys() <= set(selected) and CANARY in selected,
        "The reviewed deposit cohort differs",
    )
    if args.phase == "canary":
        selected = [CANARY]
    v4 = json.loads(gzip.decompress(checked(args.base, V4["full"])))
    readback = json.loads(checked(args.base_readback, BASE_READBACK))
    earlier = json.loads(checked(args.supplement, SUPPLEMENT))
    old_rows = index(earlier["added_occurrences"], "ordinal")
    old_records = index(earlier["added_source_records"], "raw_index")
    before = differential(v4, readback, old_rows, old_records)
    require(
        before == earlier["full_differential"] and not old_rows.keys() & set(selected),
        "Prior two-case accounting changed or overlaps this selection",
    )
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        added = {
            n: bind(originals[n], corroboration[n], records, decisions, reader) for n in selected
        }
    raw = {i: records[i] for row in added.values() for i in row["citation_record_indices"]}
    require(
        all(raw[i] == old_records[i] for i in raw.keys() & old_records.keys()),
        "Prior record differs",
    )
    after = differential(v4, readback, old_rows | added, old_records | raw)
    require(
        after["distinct_raw_or_graph_route_union"] - before["distinct_raw_or_graph_route_union"]
        == len(added),
        "Net union increase differs from new disjoint occurrences",
    )
    return dict(
        format="edgemech-verified-deposit-citation-overlay/v1",
        phase=args.phase,
        input_sha256=dict(
            residual=INPUTS["full"],
            gtdb=GTDB_FULL,
            special_status_decisions=SIX,
            v4=V4["full"],
            v4_readback=BASE_READBACK,
            earlier_overlay=SUPPLEMENT,
        ),
        added_occurrences=list(added.values()),
        added_source_records=list(raw.values()),
        prior_differential=before,
        full_differential=after,
        incremental_qualifying=len(added),
        evidence_extent="BacDive record-level citation leads",
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in (
        "residual",
        "gtdb",
        "six",
        "base",
        "base-readback",
        "supplement",
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "out",
    ):
        parser.add_argument("--" + opt, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    payload = encoded(run(args))
    save_verified_private(args.out, payload)
    print(digest(payload))
