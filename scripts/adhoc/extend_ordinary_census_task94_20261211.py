"""Join the Task94 public return to the September ordinary-review census, 2026-12-11.

Read the preceding census, independently measured physical identities and
public terminal metadata. Write a private single-case or cumulative report.
"""

import argparse
import json
import os
from datetime import datetime
from pathlib import Path

from authored_source_coverage_20261210 import release_sources
from extend_ordinary_census_208_20261211 import evidence
from extend_ordinary_census_task93_20261211 import check_identities
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require
from reconcile_native_authored_coverage_20261210 import publish
from review_coverage_by_source_20261211 import IDENTITY, source_counts

PREVIOUS = "1575bd7dfcd9e1a5ceecafc989aa76fb211d16661845817d58e982925361e179"
RETURN = "d406370d7c2a4dc7ffd81dc535b51a42c8c220d5fad3c657702cde16429844a8"
PHYSICAL = {
    "pilot": ("pilot.json", "52eb7d2ff3442002020e36bdd755609c0eed0a97c2447047daa432797513c22f"),
    "full": ("eight.json", "1db8ef3c74a30d8bc8a3c58110438f016eefdcca2a8f46742341e7c768b4e18f"),
}


def admit(case, physical):
    identity = {key: physical[key] for key in IDENTITY}
    require(
        (case["original"], case["occurrence_id"], case["row_sha256"])
        == (identity["ordinal"], identity["occurrence_id"], identity["row_sha256"]),
        "Public and physical original differ",
    )
    require(
        physical["eligible"]
        and not any(
            physical[k] for k in ("historical_overlap", "frozen_overlap", "already_observed")
        ),
        "Original outside scope",
    )
    require(
        case["disposition"] == "ORDINARY_COMPLETE_BOUNDED_SOURCE_ARTIFACT_AND_RUNTIME_READBACK"
        and (case["axes"], case["details"], case["outer_exit_code"]) == (6, 19, 0)
        and case["exact_outer_finish_utc"] == "UNKNOWN"
        and case["source_extent"],
        "Incomplete or differently scoped public result",
    )
    require(
        datetime.fromisoformat(case["native_started_utc"])
        < datetime.fromisoformat(case["native_completed_utc"])
        <= datetime.fromisoformat(case["outer_observed_utc"]),
        "Public terminal chronology differs",
    )
    artifacts = case["artifact_pins"]
    pins = {
        "assessment_sha256": artifacts["ASSESSMENT.json"]["sha256"],
        "native_final_sha256": artifacts["NATIVE-FINAL.md"]["sha256"],
        "source": case["source_owner_receipt_sha256"],
        "runtime": case["independent_runtime_receipt_sha256"],
    }
    record = evidence(
        case["original"],
        pins,
        "source",
        "runtime",
        case["native_completed_utc"],
        case["source_extent"],
        case,
    )
    record.update(assessed_axes=case["axes"], required_details=case["details"])
    return dict(identity, role="authored", public_evidence=record)


def measure(root, census, owner, previous, phase):
    counts = owner["counts"]
    cases = {case["original"]: case for case in owner["cases"]}
    require(
        owner["visibility"] == "PUBLIC_STATUS_ONLY"
        and owner["schema"] == "PUBLIC-eight-case-ordinary-final-return/v1"
        and len(cases)
        == len(owner["cases"])
        == counts["requested_originals"]
        == counts["distinct_ordinary_completed_originals_in_this_intake"]
        == 8
        and owner["common_limits"]["source_and_runtime_reviews_are_separate"]
        and not any(
            counts[key]
            for key in (
                "formal_qualified_pairs_added",
                "scientific_approval",
                "production_credit",
                "calibration_credit",
                "canonical_save",
            )
        ),
        "Public scope differs",
    )
    name, sha = PHYSICAL[phase]
    physical = json.loads(pinned(root / "task94-eight-physical-preflight-20261211" / name, sha))
    rows = physical["rows"]
    if phase == "full":
        require({r["ordinal"] for r in rows} == cases.keys(), "Public intake enrollment differs")
    else:
        require(len(rows) == 1 and cases[rows[0]["ordinal"]]["role"] == "pilot", "Pilot differs")
    selected = {r["ordinal"]: admit(cases[r["ordinal"]], r) for r in rows}
    additions, denominators, historical = release_sources(root, census, selected)
    require(
        len(previous["rows"]) == 712
        and historical == 488
        and not any(r["historical_overlap"] for r in additions),
        "Historical scope differs",
    )
    check_identities(previous["rows"], additions)
    result = dict(
        phase=phase,
        input_sha256=dict(previous=PREVIOUS, public_return=RETURN, physical=sha),
        newly_enrolled=additions,
        new_formal_credit=0,
        new_qualified_paired_credit=0,
        new_versioned_assessments=0,
        previous_reported_versioned_six_axis=previous["previous_reported_versioned_six_axis"],
    )
    if phase == "full":
        combined = sorted(previous["rows"] + additions, key=lambda r: r["ordinal"])
        sources = source_counts(combined, denominators)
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
            == (229, 488, 1, 4, 720),
            "Unexpected census totals",
        )
        result.update(
            rows=combined,
            sources=sources,
            totals=totals,
            task94_common_limits=owner["common_limits"],
            task94_source_reading_attribution=owner["source_reading_attribution"],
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
    previous = json.loads(pinned(args.root / "task93-census-221-20261211/full-221.json", PREVIOUS))
    owner = json.loads(pinned(args.owner_return, RETURN))
    pilot = measure(args.root, args.census, owner, previous, "pilot")
    if args.pilot:
        publish(args.out, pilot)
        return
    private_readback(
        args.verified_pilot,
        (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode(),
        owner_uid=os.geteuid(),
    )
    full = measure(args.root, args.census, owner, previous, "full")
    original = pilot["newly_enrolled"][0]
    require(
        [r for r in full["newly_enrolled"] if r["ordinal"] == original["ordinal"]] == [original],
        "Pilot changed in full census",
    )
    publish(args.out, full)


if __name__ == "__main__":
    main()
