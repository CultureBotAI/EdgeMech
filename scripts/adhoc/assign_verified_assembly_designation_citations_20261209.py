"""Apply 52 record-bibliography ownership decisions to the #456 assembly ledger.

Read the frozen #457 decisions, their original source inventory, and the previously
accepted citation overlays. Save a private, occurrence-bound differential with all
source mentions and the single withheld decision. EdgeMech, 2026-12-09.
"""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from assign_verified_assembly_deposit_citations_20261209 import GTDB_FULL, release_source
from corroborate_residual_gtdb_strain_identifiers_20261209 import INPUTS
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import (
    BASE_READBACK,
    differential,
    save_verified_private,
)
from triage_assembly_source_mismatches_20261209 import SUPPLEMENT
from verify_assembly_bacdive_k24_hold_20261209 import V4
from verify_assembly_citation_correction_20261209 import DOI_FIELDS, index, require

DESIGNATIONS = "10b7b52b384e960bc6d7deab9190353ec68f673df85a48ce2de05e9f3ef23927"
DEPOSITS = "eb0b70da377953f171e019ac9b34b20bd3194b518d60180ea2585cf7c038011b"
ACCEPT = "accept_record_bibliography_owner"
CANARY = 8127022
HELD = 7801801


def add_layer(rows, records, new_rows, new_records):
    """Reject repeated release identities and conflicting original record payloads."""
    require(not rows.keys() & new_rows.keys(), "An occurrence already has a prior assignment")
    merged = rows | new_rows
    index(merged.values(), "occurrence_id")
    require(
        all(records[i] == new_records[i] for i in records.keys() & new_records.keys()),
        "Shared raw record differs between source inventories",
    )
    return merged, records | new_records


def bind(row, decision, record, reader):
    require(decision["decision"] == ACCEPT and not decision["hold_reasons"], "Decision is held")
    require(
        all(
            row[key] == decision[key]
            for key in (
                "ordinal",
                "occurrence_id",
                "row_sha256",
                "native_row",
                "assembly",
                "native_lpsn",
                "released_lpsn",
            )
        )
        and not row["held_in_join_policy"],
        "Released identity differs from decision",
    )
    idx, bid = decision["raw_index"], decision["bacdive_id"]
    (candidate,) = row["raw_record_candidates"]
    designation = decision["literal_designation"]
    require(
        candidate["raw_index"] == record["raw_index"] == idx
        and row["native_bacdive_id_class"] == "single_decimal_bacdive_id"
        and row["native_bacdive_id"] == str(bid)
        and record["bacdive_id"] == bid
        and decision["matching_raw_designation_and_deposit_indices"] == [idx]
        and designation in candidate["shared_designation_tokens"]
        and decision["native_type_has_designation"]
        and set(candidate["shared_deposit_tokens"]) == set(decision["shared_collection_deposits"])
        and set(decision["native_type_matching_deposits"])
        & set(decision["shared_collection_deposits"])
        and reader.db.execute(
            "SELECT record_index FROM records WHERE bacdive_id=?", (bid,)
        ).fetchall()
        == [(idx,)],
        "Source record, original deposit or designation binding differs",
    )
    mentions = [
        {k: v for k, v in m.items() if k != "reference_title"} for m in record["typed_mentions"]
    ]
    require(
        Counter(map(encoded, mentions)) == Counter(map(encoded, decision["source_mentions"]))
        and any(m["role"] in DOI_FIELDS for m in mentions),
        "Bibliographic DOI owners or mentions differ",
    )
    return {
        "ordinal": row["ordinal"],
        "occurrence_id": row["occurrence_id"],
        "row_sha256": row["row_sha256"],
        "source_record": release_source(reader, row),
        "assembly": row["assembly"],
        "bacdive_id": bid,
        "designation_decision_ordinal": decision["ordinal"],
        "gtdb_metadata_row": decision["gtdb_metadata_source"],
        "literal_designation": designation,
        "shared_collection_deposits": decision["shared_collection_deposits"],
        "released_gss_type_has_designation_and_shared_deposit": (
            decision["released_type_has_designation"]
            and bool(
                set(decision["released_type_matching_deposits"])
                & set(decision["shared_collection_deposits"])
            )
        ),
        "citation_record_indices": [idx],
        "citation_record_basis": "adjudicated_designation_and_collection_deposit",
    }


def run(args):
    dossier = json.loads(checked(args.decisions, DESIGNATIONS))
    residual = json.loads(checked(args.residual, INPUTS["full"]))
    deposits = json.loads(checked(args.deposit_overlay, DEPOSITS))
    earlier = json.loads(checked(args.supplement, SUPPLEMENT))
    v4 = json.loads(gzip.decompress(checked(args.base, V4["full"])))
    readback = json.loads(checked(args.base_readback, BASE_READBACK))
    rows, records = (
        index(residual["occurrences"], "ordinal"),
        index(residual["raw_records"], "raw_index"),
    )
    decisions = index(dossier["records"], "ordinal")
    selected = sorted(n for n, d in decisions.items() if d["decision"] == ACCEPT)
    withheld = decisions[HELD]
    require(
        all(withheld[key] == rows[HELD][key] for key in ("ordinal", "occurrence_id", "row_sha256")),
        "The documented hold belongs to another release occurrence",
    )
    require(
        dossier["phase"] == "full"
        and dossier["inventory_sha256"] == INPUTS["full"]
        and dossier["gtdb_receipt_sha256"] == GTDB_FULL
        and len(decisions) == 53
        and len(selected) == 52
        and CANARY in selected
        and withheld["decision"] == "hold"
        and withheld["hold_reasons"],
        "Decision roster differs",
    )
    prior_rows, prior_records = (
        index(earlier["added_occurrences"], "ordinal"),
        index(earlier["added_source_records"], "raw_index"),
    )
    two = differential(v4, readback, prior_rows, prior_records)
    require(
        two == earlier["full_differential"] == deposits["prior_differential"],
        "Earlier two-case union differs",
    )
    prior_rows, prior_records = add_layer(
        prior_rows,
        prior_records,
        index(deposits["added_occurrences"], "ordinal"),
        index(deposits["added_source_records"], "raw_index"),
    )
    before = differential(v4, readback, prior_rows, prior_records)
    require(
        before == deposits["full_differential"]
        and not decisions.keys() & prior_rows.keys()
        and not decisions.keys() & index(v4["release_occurrences"], "ordinal").keys(),
        "Prior deposit union or disjointness differs",
    )
    if args.phase == "canary":
        selected = [CANARY]
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        additions = {
            n: bind(rows[n], decisions[n], records[decisions[n]["raw_index"]], reader)
            for n in selected
        }
    indices = {decisions[n]["raw_index"] for n in selected}
    added_records = {i: records[i] for i in sorted(indices)}
    combined, combined_records = add_layer(prior_rows, prior_records, additions, added_records)
    index([*v4["release_occurrences"], *combined.values()], "occurrence_id")
    after = differential(v4, readback, combined, combined_records)
    require(
        after["distinct_raw_or_graph_route_union"] - before["distinct_raw_or_graph_route_union"]
        == len(additions),
        "New occurrence union differs",
    )
    return dict(
        format="edgemech-verified-designation-citation-overlay/v2",
        phase=args.phase,
        input_sha256=dict(
            decisions=DESIGNATIONS,
            residual=INPUTS["full"],
            deposit_overlay=DEPOSITS,
            supplement=SUPPLEMENT,
            v4=V4["full"],
            v4_readback=BASE_READBACK,
        ),
        added_occurrences=list(additions.values()),
        added_source_records=list(added_records.values()),
        held_decisions=[
            {k: withheld[k] for k in ("ordinal", "occurrence_id", "row_sha256", "hold_reasons")}
        ],
        prior_differential=before,
        full_differential=after,
        incremental_qualifying=len(additions),
        occurrence_accounting={
            "v4_and_new_assignment_rows": after["considered_assembly_occurrences"],
            "with_documented_designation_hold": after["considered_assembly_occurrences"] + 1,
            "qualifying": after["qualifying_assembly_occurrences"],
            "held_across_these_ledgers": after["considered_assembly_occurrences"]
            + 1
            - after["qualifying_assembly_occurrences"],
            "new_assignments_without_released_gss_type_combination": sum(
                not r["released_gss_type_has_designation_and_shared_deposit"]
                for r in additions.values()
            ),
        },
        evidence_extent="BacDive record-level citation leads",
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in (
        "decisions",
        "residual",
        "deposit-overlay",
        "supplement",
        "base",
        "base-readback",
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
