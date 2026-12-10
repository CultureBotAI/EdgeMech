"""Join independently witnessed public assessment metadata to the September census.

Inputs are enrolled public projection/readback pairs and the preserved #701
release/census sources. The private output separates observed authorship from
reopened six-axis evidence. #708, December 10, 2026.
"""

import argparse
import json
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from check_pending_native_original_ids_20261210 import identities
from verified_native_table_20261210 import checked_value
from verified_public_census_projection_20261210 import project
from verify_native_local_assessment_delta_20261210 import publish

PREDECESSOR = (
    "native-local-task52-check-20261210/compare-task52-three-706.json",
    "0866717e31c954b95cade1b53c56ff9c3784d3c3204ee67ca9b73715f7bcbcb4",
)
SOURCES = (
    ((5924024,),
     ("CENSUS-5924024-PUBLIC-PROJECTION-443-01.json",
      "cf953b8e408b6193e84f7cb4e1bdabcde82e475667906020737784063c364118"),
     ("CENSUS-5924024-PUBLIC-READBACK-443-01.json",
      "1f09773d37e47a72f5fa504f556f6438a189192c3719a726ecd3a0a61d85c9ff")),
)


def public_rows(source_dir, requested):
    checked_value(len(requested), len(set(requested)), "distinct requested originals")
    enrolled = [n for originals, _, _ in SOURCES for n in originals]
    checked_value(len(enrolled), len(set(enrolled)), "disjoint public enrollments")
    chosen = set(requested)
    core.require(chosen and chosen <= set(enrolled), "Requested original outside the public census enrollment")
    rows = {}
    sources = {}
    for originals, projection, readback in SOURCES:
        if not chosen.intersection(originals):
            continue
        source_bytes = [core.pinned(source_dir / name, sha) for name, sha in (projection, readback)]
        cases = project(*source_bytes)
        checked_value(sorted(row["ordinal"] for row in cases), sorted(originals), "complete enrolled public pair")
        sources.update((projection, readback))
        for row in cases:
            n = row["ordinal"]
            if n in chosen:
                rows[n] = {**row, "public_projection_sha256": projection[1], "public_readback_sha256": readback[1]}
    return rows, sources


def summarize(previous, physical, rows, source_hashes):
    checked_value(physical["comparison_sha256"], PREDECESSOR[1], "physical comparison predecessor")
    previous_count = previous["observed_authored_across_hosts"]
    checked_value(physical["verified_originals_before"], previous_count, "reconstructed previous identities")
    checked_value(physical["additional_assessments_verified"], 0, "identity lookup scope")
    checked_value(sorted(row["ordinal"] for row in physical["rows"]), sorted(rows), "physical original set")
    result = []
    for entry in physical["rows"]:
        row = rows[entry["ordinal"]]
        checked_value(row["occurrence_id"], entry["occurrence_id"], "operator and actual released occurrence")
        checked_value(entry["eligible"], True, "eligible released row")
        checked_value(row["artifact_status"], "PASS", "independently witnessed original")
        result.append({**row, **entry})
    additions = [r for r in result if not r["already_observed"]]
    return {
        "format": "edgemech-public-metadata-authorship-comparison/v1",
        "predecessor_sha256": PREDECESSOR[1],
        "public_sources_sha256": source_hashes,
        "previous_authored": previous_count,
        "previous_authored_or_historical": previous["observed_authored_or_historical_across_hosts"],
        "new_publicly_attested_originals": len(additions),
        "observed_authored_across_hosts": previous_count + len(additions),
        "observed_authored_or_historical_across_hosts": previous["observed_authored_or_historical_across_hosts"]
          + sum(not r["historical_overlap"] for r in additions),
        "previous_versioned_six_axis": previous["m1_versioned"] + previous["distinct_new_native_local_only"],
        "new_versioned_six_axis": 0,
        "private_assessor_files_reopened": 0,
        "new_formal_credit": 0,
        "new_calibration_credit": 0,
        "new_production_credit": 0,
        "rows": result,
    }


def compare(root, release, source_dir, requested):
    published, sources = public_rows(source_dir, requested)
    path = root / PREDECESSOR[0]
    previous = json.loads(core.pinned(path, PREDECESSOR[1]))
    physical = identities(root, release, path, PREDECESSOR[1], requested)
    return summarize(previous, physical, published, sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "release", "source-dir", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--ordinal", type=int, action="append", required=True)
    args = parser.parse_args()
    receipt = compare(args.root, args.release, args.source_dir, args.ordinal)
    print(publish(args.release.resolve(strict=True), args.out.absolute(), receipt))
