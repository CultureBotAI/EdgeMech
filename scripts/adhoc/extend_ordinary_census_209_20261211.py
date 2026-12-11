"""Enroll one December 11 public ordinary completion in the verified September census.

Inputs are the public Task92 owner return, September release census, and #854 predecessor.
Outputs are a private single-original check and its cumulative census successor.
"""
import argparse
import json
from pathlib import Path

from authored_source_coverage_20261210 import release_sources
from extend_ordinary_census_208_20261211 import evidence
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require
from reconcile_native_authored_coverage_20261210 import publish
from review_coverage_by_source_20261211 import IDENTITY, source_counts

N = 3420714
RETURN = "39db1d9f3f5f66a4a5cd4636488e8a6c5c9c9f515e556ce677746c8b48946285"
PREVIOUS = "4c7f02e513314a7070fe687acdfe1e5bfccffc82d1ff77c3c6afaef5222152a9"
PRIOR_NOTE = "e0590f8d06438f9398a60f06911c5c99336f2d8e54b0acd46149922c11f307d8"


def completion(doc):
    case = doc["case"]
    origin = case["original"]
    end = case["completion"]
    verify = case["verification"]
    require(doc["visibility"] == "PUBLIC" and origin["ordinal"] == N and origin["physical_line"] == N + 1
            and end["status"] == "COMPLETED" and end["outer_exit_code"] == 0
            and (verify["axis_count"], verify["required_detail_count"]) == (6, 19)
            and verify["saved_artifact_pins_and_readback_correspondence"] == "PASS"
            and all(verify[k]["status"] == "BOUNDED_PASS" for k in ("complementary_source_review", "independent_runtime"))
            and doc["scope_limits"]["ordinary_new_case_in_this_return"] == 1
            and doc["scope_limits"]["qualified_paired_credit_added"] == 0 and not any(case["credits"].values()),
            "Public source or ordinary completion scope differs")
    artifacts = case["artifacts"]
    pins = dict(assessment_sha256=artifacts["ASSESSMENT.json"]["sha256"],
                native_final_sha256=artifacts["NATIVE-FINAL.md"]["sha256"],
                source=verify["complementary_source_review"]["receipt_sha256"],
                runtime=verify["independent_runtime"]["receipt_sha256"])
    source = dict(case["access_scope"], later_operator_source=case["later_operator_source"])
    rec = evidence(N, pins, "source", "runtime", end["native_completed_utc"], source, end)
    rec.update(artifacts=artifacts, assessed_axes=6, required_details=19,
               outer_observation_receipt_sha256=verify["outer_observation_receipt_sha256"])
    return {**{k: origin[k] for k in IDENTITY}, "role": "authored", "public_evidence": rec}


def disjoint(previous, row):
    for key in IDENTITY:
        seen = {item[key] for item in previous}
        require(len(seen) == len(previous) and row[key] not in seen, "Previous or repeated identity")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "owner-return", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--pilot", action="store_true")
    modes.add_argument("--verified-pilot", type=Path)
    a = parser.parse_args()
    prior_dir = a.root / "task91-and-lewin-public-census-return-20261211"
    previous = json.loads(pinned(prior_dir / "verified-full-208.json", PREVIOUS))
    pinned(prior_dir / "CENSUS-READBACK.md", PRIOR_NOTE)
    selected = completion(json.loads(pinned(a.owner_return, RETURN)))
    rows, denominators, history_count = release_sources(a.root, a.census, {N: selected})
    addition, = rows
    require(history_count == 488 and not addition["historical_overlap"]
            and addition["primary_knowledge_source"] == "infores:bacdive" and len(previous["rows"]) == 699,
            "Wrong historical or source enrollment")
    disjoint(previous["rows"], addition)
    pilot = dict(phase="pilot", input_sha256=dict(public_return=RETURN, previous=PREVIOUS, prior_note=PRIOR_NOTE),
                 newly_enrolled=rows, new_formal_credit=0, new_versioned_assessments=0,
                 new_qualified_paired_credit=0)
    if a.pilot:
        publish(a.out, pilot)
        return
    private_readback(a.verified_pilot, (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode())
    complete = sorted([*previous["rows"], addition], key=lambda r: r["ordinal"])
    sources = source_counts(complete, denominators)
    totals = {k: sum(r[k] for r in sources.values()) for k in previous["totals"]}
    require((totals["authored"], totals["historical"], totals["authored_and_historical"],
             totals["public_report_only"], totals["documented_or_reported"]) == (209, 488, 1, 4, 700),
            "Unexpected cumulative totals")
    publish(a.out, dict(pilot, phase="full", rows=complete, sources=sources, totals=totals,
                        previous_reported_versioned_six_axis=155))


if __name__ == "__main__":
    main()
