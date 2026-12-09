"""Compare #224 November producer inventory to September source admission, 2026-12-09.

Only reads source metadata, the already-reconciled historical ID roster, and
September merge/finalizer receipts. Saves an aggregate, creditless JSON receipt.
"""

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from attest_historical_bundle_cutoff_20261209 import doc
from prepare_bacdive_citation_20261208 import encoded, save_once
from trace_lpsn_historical_lineage_20261209 import (
    AUDITED_INPUTS,
    MATERIALIZATION,
    META,
    NEXT_DAY,
    PRIOR,
    RUN,
    TRANSFORM_PROFILE,
    git_file,
    only,
)
from verify_historical_quote_release_20261209 import SOURCE_SHA, require

EARLY = "0e174ad1260f0b15d9a33de581e758f8db8fefa472de60a3328b89f5b8f08c53"
CONSOLIDATION = "5268308f34bd62bed4a9f23f96e40b02da9183211dd8cd7ad858d27b62cadd4d"
FULL_PRODUCERS = 13
SOURCES = {"prego_habitat": "prego"}


def class_for(historical_size, historical_count, current_member, current_count):
    if historical_size != current_member["bytes"]:
        return "different_bytes"
    if historical_count != current_count:
        return "different_reported_row_counts"
    return "unknown_equal_size_and_row_count"


def sampling_handoff(materialized, consolidated, sample):
    first = Path(materialized["non_ontology_edges_parquet"])
    final = Path(consolidated["final_parquet_path"])
    require(first.parent == final.parent and first.name != final.name, "Parquet stages differ from registered layout")
    require(sample["input_files"]["review"] == final.name, "Historical sample names a different review product")
    require(materialized["total_strict_non_ontology_rows"] == consolidated["global_totals"]["total_rows"],
            "Consolidation row counts disagree")
    return {"materialized_output": first.name, "distinct_consolidated_output": final.name,
            "named_sample_review_input": sample["input_files"]["review"],
            "reported_rows_at_both_stages": consolidated["global_totals"]["total_rows"],
            "sample_input_identity_limitation": sample["input_identity_limitation"],
            "intermediate_parquet_byte_lineage_certified": False}


def read_source(name, daily, later, profile, admitted_before, admitted_after, args):
    rel = "data/transformed/" + name + "/edges.tsv"
    pk = only(k for k in admitted_before if k.endswith("/" + rel))
    receipt_key = str(Path(pk).with_name("source_finalization.json"))
    member = admitted_before[pk]
    receipt_sha = admitted_before[receipt_key]["sha256"]
    require(member == admitted_after[pk] and admitted_before[receipt_key] == admitted_after[receipt_key],
            "September's before/after admission records disagree")
    receipt = doc(args.kg / Path(rel).with_name("source_finalization.json"), receipt_sha)
    require(receipt["members"]["edges.tsv"] == member and receipt["source"] == SOURCES.get(name, name),
            "Producer, physical input directory and finalization member disagree")
    observed = daily[name]["edges.tsv"]
    next_day = later[rel]
    require(observed["size_bytes"] == next_day["size"], "The two November size observations disagree")
    early_time = datetime.fromtimestamp(observed["mtime"], ZoneInfo("America/Los_Angeles")).replace(tzinfo=None)
    require(early_time == datetime.fromisoformat(next_day["mtime_iso"]), "November observed mtimes differ")
    prior_count = profile["total_rows"]
    current_count = receipt["summaries"]["rows"]["edges"]
    return {"origin_transform": profile["edge_file"], "september_producer": receipt["source"],
            "november_9_observed_bytes": observed["size_bytes"], "november_10_observed_bytes": next_day["size"],
            "november_observed_mtime_local": next_day["mtime_iso"], "november_profile_rows": prior_count,
            "november_profile_ontology_overlap": profile["overlapped_with_ont_transform"],
            "november_member_sha256": None, "september_finalized_bytes": member["bytes"],
            "september_finalized_rows": current_count, "september_member_sha256": member["sha256"],
            "september_finalization_sha256": receipt_sha,
            "identity": class_for(observed["size_bytes"], prior_count, member, current_count)}


def summarize(args):
    handoff = sampling_handoff(
        doc(args.history / "phase1-materialization-receipt.json", MATERIALIZATION),
        doc(args.history / "m5-non-ontology-review-final-summary.json", CONSOLIDATION),
        json.loads(git_file(args.repo, "sampling-metadata.json", META)),
    )
    early = doc(args.history / "m5-kg-microbe-transforms-summary.json", EARLY)["roots"]["kg-microbe"]["transform_dirs"]
    later = doc(args.history / "m5-metatraits-prego-and-mtimes.json", NEXT_DAY)["transformed_edges_mtimes"]
    profiles = doc(args.history / "phase1-transform-summary.json", TRANSFORM_PROFILE)["transform_profiles"]
    crosswalk = doc(args.evidence / "historical-transforms-full-v2.json", PRIOR)
    roster = crosswalk["rows"]
    require(crosswalk["phase"] == "full" and len(roster) == len({row["transform_id"] for row in roster}) == 100,
            "Incomplete historical roster")
    by_origin = Counter(row["origin"] for row in roster)
    require(len(profiles) == len(by_origin) == FULL_PRODUCERS
            and set(by_origin) == {p["edge_file"] for p in profiles}, "Producer domain differs")
    scope = doc(args.attempt / "source-admission.json", AUDITED_INPUTS)
    run = doc(args.attempt / "run-receipt.json", RUN)
    require(run["terminal_guards_passed"] and scope["guards_unchanged"]
            and run["source_admission_envelope"]["sha256"] == AUDITED_INPUTS
            and run["candidate"]["manifest_identity"]["sha256"] == SOURCE_SHA, "Invalid release binding")
    rows = []
    for p in profiles:
        name = p["transform_dir"]
        if args.phase == "pilot" and name != "lpsn":
            continue
        row = read_source(name, early, later, p, scope["admission_before"]["identities"],
                          scope["admission_after"]["identities"], args)
        rows.append(row | {"historical_assessments": by_origin[row["origin_transform"]]})
    require(len(rows) == (1 if args.phase == "pilot" else FULL_PRODUCERS), "Incomplete inventory")
    categories = Counter()
    for row in rows:
        categories[row["identity"]] += row["historical_assessments"]
    return {"phase": args.phase, "source_snapshots": rows, "producer_counts": dict(Counter(r["identity"] for r in rows)),
            "historical_assessment_counts": dict(categories),
            "membership_basis": "Producer directory named on the retained assessment",
            "historical_sampling_handoff": handoff,
            "historical_member_digest_evidence": "The pinned November metadata records size, mtime and profile counts.",
            "new_baseline_qualifications": 0, "new_scientific_reviews": 0,
            "pins": {"november_9_source_inventory": EARLY, "november_10_source_inventory": NEXT_DAY,
                     "november_profile": TRANSFORM_PROFILE, "historical_full_roster": PRIOR,
                     "release_manifest": SOURCE_SHA, "merge_run": RUN, "source_admission": AUDITED_INPUTS,
                     "materialization": MATERIALIZATION, "consolidation": CONSOLIDATION, "sample_metadata": META}}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("history", "kg", "attempt", "evidence", "out"):
        ap.add_argument("--" + name, required=True, type=Path)
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--phase", choices=("pilot", "full"), required=True)
    args = ap.parse_args()
    save_once(args.out, encoded(summarize(args)))


if __name__ == "__main__":
    main()
