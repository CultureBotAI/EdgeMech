"""Enroll six publicly attested ordinary reviews in the September census, 2026-12-11.

Inputs are the previous private census, two returned public status documents,
the physical identity check and the original census shards. Outputs are private.
"""

import argparse
import json
import re
from pathlib import Path

from authored_source_coverage_20261210 import release_sources
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require
from reconcile_native_authored_coverage_20261210 import publish
from review_coverage_by_source_20261211 import IDENTITY, source_counts

PINS = {
    "previous": "858c7ca60e61d4110b4c8c58a138079d404492ccfb6f5b975c68f8edb8396323",
    "pilot_physical": "ad60d8b0c47207b9d9161fe5a3efa010a6550a93be2c8dc9ff803d1355ce29ef",
    "physical": "fba0233541b2ed678204cd70ffc69ee774955f76519fdcfb90d8a6c9101910ee",
    "prior_status": "37f61ed1952d659f206256cbd3c04a6266cb64d7b3cd2189ae1df704d654ced8",
    "five_status": "0534e1d5b205037148be759823f7645064d9b54be7eeb830cc2f781c6a44598e",
}


def evidence(ordinal, pins, source_key, runtime_key, science_time, source_extent, process):
    values = [pins[key] for key in ("assessment_sha256", "native_final_sha256", source_key, runtime_key)]
    require(all(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) for value in values)
            and len(set(values)) == len(values), "Missing or conflated evidence pins")
    return {"ordinal": ordinal, "assessment_sha256": values[0], "native_final_sha256": values[1],
            "independent_source_artifact_sha256": values[2], "independent_native_linkage_sha256": values[3],
            "native_completion_utc": science_time, "source_extent": source_extent, "process": process}


def ordinary_records(earlier, five, identities, pilot):
    finite = earlier["ordinary_completion"]
    require(finite["assessed_axes"] == 6 and finite["required_detail_fields"] == 19
            and earlier["native_completion"]["saved_final_and_native_response_equal"] is True
            and earlier["outer_execution"]["exit_code"] == 0, "Earlier completion differs")
    records = [evidence(earlier["original"], earlier["exact_pins"], "accepted_source_review_sha256",
                        "independent_native_output_linkage_review_sha256", earlier["native_completion"]["task_complete_utc"],
                        earlier["source_access_and_limits"], finite["status"])]
    if not pilot:
        require(five["finite_completed_originals"] == len(five["cases"]) == 5, "Incomplete five-case status")
        for case in five["cases"]:
            ordinal = case["ordinal"]
            identity = identities[ordinal]
            require((case["occurrence_id"], case["release_row_sha256"]) ==
                    (identity["occurrence_id"], identity["row_sha256"]), "Public and physical identities differ")
            require(case["outer_status"] == "EXIT_0" and case["assessed_axes"] == 6 and case["required_details"] == 19
                    and {case[k] for k in ("artifact_result", "independent_source_readback",
                                           "independent_native_readback")} == {"PASS_WITHIN_SCOPE"},
                    "Missing bounded completion or independent check")
            records.append(evidence(ordinal, case["exact_pins"], "independent_source_artifact_sha256",
                                    "independent_native_linkage_sha256", case["native_completion_utc"],
                                    {"source_depth": case["source_depth"], "attribution": case["m1_access_attribution"],
                                     "personal_reading": case["personal_paper_or_abstract_reading"]},
                                    {"status": case["process_status"], "note": case.get("retained_process_note")}))
    selected = {}
    for record in records:
        n = record["ordinal"]
        source = identities[n]
        require(n not in selected and source["eligible"] is True and source["frozen_overlap"] is False
                and source["historical_overlap"] is False, "Repeated or ineligible original")
        selected[n] = {**{key: source[key] for key in IDENTITY}, "role": "authored", "public_evidence": record}
    require(selected.keys() == identities.keys(), "Unexpected physical cohort")
    return selected


def measure(root, census, docs, pilot):
    physical = docs["pilot_physical" if pilot else "physical"]["rows"]
    identities = {row["ordinal"]: row for row in physical}
    require(len(identities) == len(physical) == (1 if pilot else 6), "Duplicate or missing physical case")
    selected = ordinary_records(docs["prior_status"], docs.get("five_status"), identities, pilot)
    additions, denominators, _ = release_sources(root, census, selected)
    require(not any(r["historical_overlap"] for r in additions), "Already in the historical census")
    previous = docs["previous"]["rows"]
    for key in IDENTITY:
        old = {row[key] for row in previous}
        new = {row[key] for row in additions}
        require(len(new) == len(additions) and not old & new, "Previous or repeated identity")
    report = {"phase": "pilot" if pilot else "full", "input_sha256": {k: PINS[k] for k in docs}, "newly_enrolled": additions,
              "new_versioned_assessments": 0, "new_formal_credit": 0}
    if not pilot:
        rows = sorted([*previous, *additions], key=lambda r: r["ordinal"])
        sources = source_counts(rows, denominators)
        totals = {key: sum(s[key] for s in sources.values()) for key in next(iter(sources.values()))}
        require(totals["documented_or_reported"] == len(rows) == 699 and totals["authored"] == 208,
                "Unexpected census totals")
        report.update(rows=rows, sources=sources, totals=totals)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "out", "previous", "prior_status", "pilot_physical"):
        cli.add_argument("--" + name.replace("_", "-"), required=True, type=Path)
    cli.add_argument("--physical", type=Path, help="Full six-case physical receipt")
    cli.add_argument("--five-status", type=Path, help="Later five-case status")
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--pilot", action="store_true")
    modes.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    if args.verified_pilot and (args.physical is None or args.five_status is None):
        cli.error("Full enrollment requires --physical and --five-status")
    docs = {key: json.loads(pinned(getattr(args, key), PINS[key]))
            for key in ("previous", "prior_status", "pilot_physical")}
    pilot = measure(args.root, args.census, docs, True)
    result = pilot
    if args.verified_pilot:
        private_readback(args.verified_pilot, (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode())
        for key in ("physical", "five_status"):
            docs[key] = json.loads(pinned(getattr(args, key), PINS[key]))
        result = measure(args.root, args.census, docs, False)
        require(pilot["newly_enrolled"] == [r for r in result["newly_enrolled"]
                if r["ordinal"] == docs["prior_status"]["original"]], "Pilot changed in the full join")
    publish(args.out, result)


if __name__ == "__main__":
    main()
