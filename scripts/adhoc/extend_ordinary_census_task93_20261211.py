"""Join the December 11 Task93 public return to the September physical census.

Inputs are the pinned Task92 predecessor, the 12-case public return and release
partitions. Save a private one-original pilot before producing the cumulative file.
"""

import argparse
import json
import os
from pathlib import Path

from authored_source_coverage_20261210 import release_sources
from extend_ordinary_census_208_20261211 import evidence
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require
from reconcile_native_authored_coverage_20261210 import publish
from review_coverage_by_source_20261211 import IDENTITY, source_counts

PILOT = 17609938
ORIGINALS = {
    PILOT,
    3420713,
    3420735,
    3503546,
    3503547,
    3503570,
    3508859,
    3508860,
    3509019,
    6834769,
    6834781,
    6895211,
}
PREVIOUS = "7aa871ad270b5d4f4b98cbf98bc1687cdd0f2fb63bab7e398f6a73356608c72c"
OWNER_RETURN = "e2ff6f09258245cfccae646dd1fb60ff1f2df68a23ef18b0d94c530496e91787"


def selected_cases(document, pilot):
    cases = document["cases"]
    common = document["common_case_fields"]
    gates = document["counts_and_gates"]
    require(
        document["visibility"] == "PUBLIC_STATUS_ONLY"
        and len(cases) == gates["finite_ordinary_completed_originals"] == 12
        and {case["original"] for case in cases} == ORIGINALS
        and common["assessed_axes"] == 6
        and common["required_detail_fields"] == 19
        and common["source_artifact_check"] == "PASS"
        and common["source_and_runtime_reviews_distinct"] is True
        and not any(
            gates[k]
            for k in (
                "formal_qualified_pairs_added",
                "scientific_approval",
                "calibration_credit",
                "production_credit",
                "canonical_save",
            )
        ),
        "Unexpected population, assessment or credit scope",
    )
    selected = {}
    for case in cases:
        n = case["original"]
        if pilot and n != PILOT:
            continue
        source = case["source_review"]
        runtime = case["runtime_review"]
        require(
            source["status"] == "PASS_WITH_EXPLICIT_ACCESS_AND_PROVENANCE_LIMITS"
            and runtime["status"] == "BOUNDED_PASS"
            and case["outer_exit_code"] == 0,
            "Missing independent source, process or outer result",
        )
        artifacts = case["artifact_sha256"]
        pins = dict(
            assessment_sha256=artifacts["assessment"],
            native_final_sha256=artifacts["native_final"],
            source=source["independent_source_receipt_sha256"],
            runtime=runtime["independent_runtime_receipt_sha256"],
        )
        record = evidence(
            n,
            pins,
            "source",
            "runtime",
            case["native_completed_utc"],
            case["source_access_limit"],
            case,
        )
        record.update(
            assessed_axes=common["assessed_axes"], required_details=common["required_detail_fields"]
        )
        selected[n] = dict(
            ordinal=n,
            occurrence_id=case["occurrence_id"],
            row_sha256=case["release_row_sha256"],
            role="authored",
            public_evidence=record,
        )
    return selected


def check_identities(previous, additions):
    for key in IDENTITY:
        values = [row[key] for group in (previous, additions) for row in group]
        require(len(set(values)) == len(values), f"Repeated census {key}")


def measure(root, census, document, previous, pilot):
    additions, denominators, historical = release_sources(
        root, census, selected_cases(document, pilot)
    )
    require(
        len(previous["rows"]) == 700
        and historical == 488
        and all(not row["historical_overlap"] for row in additions),
        "Historical scope differs",
    )
    for row in additions:
        expected = "infores:prego" if row["ordinal"] == PILOT else "infores:bacdive"
        require(row["primary_knowledge_source"] == expected, "Released primary source differs")
    check_identities(previous["rows"], additions)
    result = dict(
        phase="pilot" if pilot else "full",
        input_sha256=dict(previous=PREVIOUS, public_return=OWNER_RETURN),
        newly_enrolled=additions,
        new_formal_credit=0,
        new_versioned_assessments=0,
        new_qualified_paired_credit=0,
        previous_reported_versioned_six_axis=previous["previous_reported_versioned_six_axis"],
    )
    if not pilot:
        complete = sorted(previous["rows"] + additions, key=lambda r: r["ordinal"])
        sources = source_counts(complete, denominators)
        totals = {
            key: sum(source[key] for source in sources.values()) for key in previous["totals"]
        }
        require(
            (
                totals["authored"],
                totals["historical"],
                totals["authored_and_historical"],
                totals["public_report_only"],
                totals["documented_or_reported"],
            )
            == (221, 488, 1, 4, 712),
            "Unexpected cumulative totals",
        )
        result.update(
            rows=complete,
            sources=sources,
            totals=totals,
            task93_source_and_process_limits=document["preserved_exceptions"],
            task93_common_case_fields=document["common_case_fields"],
        )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "owner-return", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--pilot", action="store_true")
    modes.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    previous = json.loads(pinned(args.root / "task92-census-209-20261211/full-209.json", PREVIOUS))
    document = json.loads(pinned(args.owner_return, OWNER_RETURN))
    pilot = measure(args.root, args.census, document, previous, True)
    if args.pilot:
        publish(args.out, pilot)
        return
    private_readback(
        args.verified_pilot,
        (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode(),
        owner_uid=os.geteuid(),
    )
    result = measure(args.root, args.census, document, previous, False)
    require(
        pilot["newly_enrolled"] == [r for r in result["newly_enrolled"] if r["ordinal"] == PILOT],
        "Pilot changed in full population",
    )
    publish(args.out, result)


if __name__ == "__main__":
    main()
