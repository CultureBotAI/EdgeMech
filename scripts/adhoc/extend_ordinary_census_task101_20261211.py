"""Join one public Task101 ordinary completion to the Task94 census, 2026-12-11.

Inputs are the pinned public return, physical preflight, release row, eligibility
shard and predecessor census. Reopen the saved private pilot before appending.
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

ORDINAL = 3059059
PREVIOUS = "611522c96f4656f2fd42700f19702bbb547e5704b3c65f6263bde4b66a6e3b4b"
RETURN = "7fd9ff3e1dbe4971b1e036801fce90b4af8059ce4eb87aec439ebf3efdc573e8"
PHYSICAL = "a368dc3279b3b7085e8bbff740ac06fcb550bd5e542089b15323d77dafc3f2a8"
ROW_FILE = "bacdive-lpsn-strain-sources-20261211/candidate-3059059/neutral/release.tsv"
ACCEPTED = "ACCEPTED_ONE_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"


def check_scope(owner):
    summary = owner["finite_summary"]
    registration = owner["source_accounting321"]
    require(
        owner["schema"] == "edgemech-public-combined-final-owner-return/v1"
        and owner["visibility"] == "PUBLIC_STATUS_ONLY"
        and owner["task"] == "Ordinary Task101"
        and summary["selected_original"] == ORDINAL
        and summary["ordinary_completion_delta"]
        == summary["source_registration_completion_delta"]
        == 1
        and registration["source_registration_added_assessments"] == 0
        and registration["source_registration_added_credit"] == 0
        and all(
            summary[key] == 0
            for key in (
                "qualified_paired_delta",
                "formal_credit_added",
                "calibration_credit_added",
                "production_credit_added",
                "scientific_credit_added",
                "new_quoted_words",
                "canonical_saves",
            )
        ),
        "Combined return changes accounting scope",
    )


def admit(owner, physical, raw):
    check_scope(owner)
    case = owner["case_disposition"]
    identity = {k: physical[k] for k in IDENTITY}
    require(
        case["identity"] == dict(identity, row_bytes=len(raw))
        and identity["ordinal"] == ORDINAL
        and physical["eligible"] is True
        and all(
            physical[k] is False
            for k in ("already_observed", "historical_overlap", "frozen_overlap")
        ),
        "Public and eligible physical identities differ",
    )
    independent = case["independent_dispositions"]
    structure = case["structure"]
    completion = case["completion"]
    start = case["scientific_start"]
    require(
        case["disposition"] == independent["root_acceptance"] == ACCEPTED
        and independent["source_artifact"] == "PASS_BOUNDED_SAVED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and independent["runtime_terminal"]
        == "PASS_BOUNDED_NATIVE_TERMINAL_RUNTIME_INPUT_AND_OUTPUT_CONSISTENCY"
        and (structure["axes"], structure["required_nonempty_details"]) == (6, 19)
        and case["ordinary_originals_accepted"] == 1
        and start["acceptance_before_science"] is True
        and completion["outer_exit_code"] == 0
        and completion["exact_outer_process_exit_utc"] == "UNKNOWN",
        "Missing bounded ordinary completion",
    )
    times = [
        datetime.fromisoformat(value)
        for value in (
            start["actual_native_started_utc"],
            start["acceptance_reopen_result_utc"],
            start["first_scientific_call_utc"],
            completion["native_completed_utc"],
            completion["outer_observed_utc"],
        )
    ]
    require(all(t < u for t, u in zip(times, times[1:])), "Unexpected terminal chronology")
    receipts = owner["public_receipts"]
    pins = {
        "assessment_sha256": case["artifact_pins"]["ASSESSMENT.json"]["sha256"],
        "native_final_sha256": case["artifact_pins"]["NATIVE-FINAL.md"]["sha256"],
        "source": receipts["PUBLIC-TASK101-SOURCE-ARTIFACT-COMPLETION-3059059-01"]["sha256"],
        "runtime": receipts["PUBLIC-TASK101-ASSESSOR-TERMINAL-3059059-01"]["sha256"],
    }
    record = evidence(
        ORDINAL,
        pins,
        "source",
        "runtime",
        completion["native_completed_utc"],
        case["actual_reader_extent"],
        case,
    )
    record.update(
        assessed_axes=structure["axes"], required_details=structure["required_nonempty_details"]
    )
    return dict(identity, role="authored", public_evidence=record)


def extend(previous, pilot, denominators):
    rows = sorted(previous["rows"] + pilot["newly_enrolled"], key=lambda r: r["ordinal"])
    require(
        [r for r in rows if r["ordinal"] != ORDINAL] == previous["rows"], "Predecessor rows differ"
    )
    sources = source_counts(rows, denominators)
    totals = {k: sum(s[k] for s in sources.values()) for k in previous["totals"]}
    expected = dict(
        previous["totals"],
        authored=230,
        documented_or_reported=721,
        outside_documented_or_reported=16044031,
    )
    require(totals == expected, "Unexpected cumulative population")
    return dict(pilot, phase="full", rows=rows, sources=sources, totals=totals)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "owner-return", "physical", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    phase = cli.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    previous = json.loads(pinned(args.root / "task94-census-229-20261211/full-229.json", PREVIOUS))
    owner = json.loads(pinned(args.owner_return, RETURN))
    (physical,) = json.loads(pinned(args.physical, PHYSICAL))["rows"]
    raw = pinned(args.root / ROW_FILE, physical["row_sha256"])
    row = admit(owner, physical, raw)
    added, denominators, historical = release_sources(args.root, args.census, {ORDINAL: row})
    require(
        len(previous["rows"]) == 720
        and historical == 488
        and len(added) == 1
        and not added[0]["historical_overlap"]
        and added[0]["primary_knowledge_source"] == "infores:bacdive",
        "Unexpected census scope",
    )
    check_identities(previous["rows"], added)
    pilot = dict(
        phase="pilot",
        input_sha256=dict(previous=PREVIOUS, public_return=RETURN, physical=PHYSICAL),
        newly_enrolled=added,
        new_formal_credit=0,
        new_qualified_paired_credit=0,
        new_versioned_assessments=0,
        previous_reported_versioned_six_axis=previous["previous_reported_versioned_six_axis"],
        task101_finite_summary=owner["finite_summary"],
    )
    if args.pilot:
        publish(args.out, pilot)
        return
    private_readback(
        args.verified_pilot,
        (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode(),
        owner_uid=os.geteuid(),
    )
    publish(args.out, extend(previous, pilot, denominators))


if __name__ == "__main__":
    main()
