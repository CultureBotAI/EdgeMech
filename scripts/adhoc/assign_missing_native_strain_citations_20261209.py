"""Account for ten MicrobeDecoder assembly rows whose native BacDive ID is NA.

Read the authenticated original occurrence ledger, hash-bound independent identity
decisions, BacDive catalogue and raw JSON. Retain missing native IDs, typed sources,
and explicit holds in a private differential relative to #465. 2026-12-09.
"""

import argparse
import gzip
import json
from pathlib import Path

from assign_two_external_deposit_citations_20261209 import PREVIOUS, merged_history
from assign_verified_assembly_deposit_citations_20261209 import release_source
from assign_verified_assembly_designation_citations_20261209 import DEPOSITS, add_layer
from corroborate_residual_gtdb_strain_identifiers_20261209 import INPUTS
from inventory_assembly_bacdive_citations_20261209 import record_witness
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
from verify_bacdive_citation_sidecars_20261208 import iter_records

EXTERNAL = "b10d45158d5622c300401c421c382f709b79bea923eda8a137877f862e00a37d"
LOOKUP = "fe5fe2056f63ee70f1923a97cdf3db59c1ba163229883dc2dff4d252fedbe577"
CANARY = 7800592


def decision_entry(case, original, reader):
    """Rebind the original source, including the non-identifier literal and candidate disposition."""
    require(
        case["source"] == original
        and original["native_bacdive_id"] == "NA"
        and original["native_bacdive_id_class"] == "empty_bacdive_id"
        and original["raw_record_candidates"] == []
        and not original["held_in_join_policy"],
        "Missing native BacDive identity does not match original inventory",
    )
    source = release_source(reader, original)
    require(source == case["source_record"], "Native source pointer differs")
    result = {
        k: original[k]
        for k in (
            "ordinal",
            "occurrence_id",
            "row_sha256",
            "assembly",
            "native_row",
            "native_bacdive_id",
        )
    }
    result.update(
        source_record=source,
        decision=case["disposition"],
        citation_record_indices=[],
        direct_native_bacdive_assignment=False,
    )
    matches = [r for r in case["raw_candidates"] if r["qualified"]]
    plausible = sorted(r["raw_index"] for r in case["raw_candidates"] if r["plausible"])
    require(plausible == sorted(case["plausible_raw_indices"]), "Plausible candidate list differs")
    owner = case["independent_record_bibliography"]
    if owner is None:
        require(
            case["disposition"] == "no_corroborated_raw_record"
            and not matches
            and not case["plausible_raw_indices"],
            "Held source has a recorded qualifying owner",
        )
        return result
    require(len(matches) == 1, "Expected one qualified original strain record")
    candidate = matches[0]
    idx, bid = owner["raw_index"], owner["bacdive_id"]
    require(
        case["disposition"] == "independent_corroborated_record"
        and case["plausible_raw_indices"] == [idx]
        and (candidate["raw_index"], candidate["bacdive_id"]) == (idx, bid)
        and candidate["plausible"]
        and candidate["independent_anchor"]
        and candidate["exact_gtdb_strain"]
        and candidate["same_gss_name"]
        and len(set(candidate["exact_deposit_namespaces"])) >= 2
        and not candidate["conflicting_raw_deposits"]
        and reader.db.execute(
            "SELECT record_index FROM records WHERE bacdive_id=?", (bid,)
        ).fetchall()
        == [(idx,)],
        "Missing or competing independent owner",
    )
    return dict(
        result,
        bacdive_id=bid,
        citation_record_indices=[idx],
        citation_record_basis="independently_recovered_strain_bibliography",
        gtdb_metadata_row=[case["gtdb"]["source"], case["gtdb"]["data_ordinal"]],
    )


def run(args):
    v4 = json.loads(gzip.decompress(checked(args.base, V4["full"])))
    base_read = json.loads(checked(args.base_readback, BASE_READBACK))
    layers = [
        json.loads(checked(p, s))
        for p, s in (
            (args.supplement, SUPPLEMENT),
            (args.deposit_overlay, DEPOSITS),
            (args.designation_overlay, PREVIOUS),
        )
    ]
    prior, source, old = merged_history(v4, base_read, layers)
    last = json.loads(checked(args.external_overlay, EXTERNAL))
    require(old == last["prior_differential"], "External overlay predecessor differs")
    prior, source = add_layer(
        prior,
        source,
        index(last["added_occurrences"], "ordinal"),
        index(last["added_source_records"], "raw_index"),
    )
    before = differential(v4, base_read, prior, source)
    require(
        before == last["full_differential"]
        and last["previous_designation_hold"] == layers[-1]["held_decisions"][0],
        "Previous occurrence accounting differs",
    )
    decisions = json.loads(checked(args.lookup, LOOKUP))
    originals = index(json.loads(checked(args.residual, INPUTS["full"]))["occurrences"], "ordinal")
    selected = index(
        [dict(case, ordinal=case["source"]["ordinal"]) for case in decisions["occurrences"]],
        "ordinal",
    )
    missing = {n for n, row in originals.items() if row["native_bacdive_id"] == "NA"}
    require(
        set(selected) == missing
        and len(missing) == 10
        and decisions["bindings"]["historical_inventory"] == INPUTS["full"]
        and decisions["phase"] == "full"
        and decisions["direct_native_bacdive_assignments"] == 0
        and not decisions["overlay_applied"],
        "Original ten-case roster differs",
    )
    historical_rows = index(v4["release_occurrences"], "ordinal") | prior
    previous_hold = last["previous_designation_hold"]
    accounted = [*historical_rows.values(), previous_hold]
    require(not missing & index(accounted, "ordinal").keys(), "Already counted release ordinal")
    index([*accounted, *(originals[n] for n in missing)], "occurrence_id")
    ordinals = [CANARY] if args.phase == "canary" else sorted(missing)
    wanted = {
        owner["raw_index"]
        for n in ordinals
        if (owner := selected[n]["independent_record_bibliography"]) is not None
    }
    raw = {idx: r for idx, r in iter_records(args.raw) if idx in wanted}
    rows, qualifying, records, held, no_doi = {}, {}, {}, [], []
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        for n in ordinals:
            case = selected[n]
            entry = decision_entry(case, originals[n], reader)
            owner = case["independent_record_bibliography"]
            if owner is None:
                held.append(entry)
                continue
            idx, bid = owner["raw_index"], owner["bacdive_id"]
            witness = record_witness(reader.db, idx, raw[idx], reader.malformed.get((idx, bid), []))
            projected = dict(
                witness,
                typed_mentions=[
                    {k: v for k, v in mention.items() if k != "reference_title"}
                    for mention in witness["typed_mentions"]
                ],
            )
            require(projected == owner, "Typed or untyped raw source owners differ")
            records[idx] = witness
            rows[n] = entry
            if any(m["role"] in DOI_FIELDS for m in witness["typed_mentions"]):
                qualifying[n] = entry
            else:
                no_doi.append(n)
    combined, sources = add_layer(prior, source, qualifying, records)
    after = differential(v4, base_read, combined, sources)
    require(
        after["distinct_raw_or_graph_route_union"] - before["distinct_raw_or_graph_route_union"]
        == len(qualifying),
        "Cumulative distinct citation union differs",
    )
    accounting = last["occurrence_accounting"]
    return dict(
        format="edgemech-independent-missing-native-citation-overlay/v1",
        phase=args.phase,
        input_sha256={
            "lookup": LOOKUP,
            "residual": INPUTS["full"],
            "external": EXTERNAL,
            "designations": PREVIOUS,
            "deposits": DEPOSITS,
            "supplement": SUPPLEMENT,
            "v4": V4["full"],
            "v4_readback": BASE_READBACK,
        },
        added_occurrences=list(rows.values()),
        added_source_records=list(records.values()),
        new_held_occurrences=held,
        original_designation_hold=previous_hold,
        assigned_ordinals_without_reference_or_bibliography_doi=no_doi,
        occurrence_accounting={
            "prior_distinct_including_both_holds": accounting[
                "including_separate_designation_hold"
            ],
            "distinct_originals_including_all_holds": accounting[
                "including_separate_designation_hold"
            ]
            + len(ordinals),
            "assignment_ledger_including_k24_hold": accounting[
                "assignment_ledger_including_k24_hold"
            ]
            + len(rows),
            "held_across_these_ledgers": accounting["held_across_these_ledgers"] + len(held),
            "qualifying": after["qualifying_assembly_occurrences"],
            "new_independent_owners": len(rows),
            "new_owners_with_typed_reference_or_bibliography": len(qualifying),
            "direct_native_bacdive_assignments": 0,
        },
        prior_differential=before,
        full_differential=after,
        incremental_qualifying=len(qualifying),
        evidence_extent="independently recovered strain-record citation leads",
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in (
        "lookup",
        "residual",
        "external-overlay",
        "designation-overlay",
        "deposit-overlay",
        "supplement",
        "base",
        "base-readback",
        "raw",
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "out",
    ):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    payload = encoded(run(args))
    save_verified_private(args.out, payload)
    print(digest(payload))
