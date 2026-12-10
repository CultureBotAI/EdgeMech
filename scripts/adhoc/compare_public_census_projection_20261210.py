"""Join independently witnessed public assessment metadata to the September census.

Inputs are enrolled public projection/readback pairs and the preserved #701
release/census sources. The private output separates observed authorship from
reopened six-axis evidence. #708, December 10, 2026.
"""

import argparse
import hashlib
import json
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from check_pending_native_original_ids_20261210 import identities
from verified_native_table_20261210 import checked_value
from verified_public_census_batch_20261210 import PROJECTION, READBACK, SCOPE_NOTE, project_batch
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
NINETEEN = (
    5924024, 5924500, 5965733, 5966089, 5950743, 5950840, 5950896, 5950946, 5951042, 5951187,
    5951384, 5924586, 5924629, 5956887, 5951222, 5951295, 5951355, 5951467, 5951530,
)
NINETEEN_FILES = (
    ("CENSUS-NINETEEN-PUBLIC-PROJECTION-443-02.json", PROJECTION),
    ("CENSUS-NINETEEN-PUBLIC-READBACK-443-02.json", READBACK),
    ("CENSUS-NINETEEN-PUBLIC-READBACK-SCOPE-443-02A.md", SCOPE_NOTE),
)
PHYSICAL_ID_SOURCE = "September release member at the public ordinal"
PRIOR_PUBLIC_ONE_SHA = "0e0bc090b5303db7262d619cd7f38ba77c88b0fc0b83f92a4174c28eaa68fbc9"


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


def batch_rows(source_dir, requested):
    checked_value(len(requested), len(set(requested)), "distinct requested batch originals")
    core.require(requested and set(requested) <= set(NINETEEN), "Original not enrolled in this public batch")
    buffers = [core.pinned(source_dir / name, sha) for name, sha in NINETEEN_FILES]
    cases = project_batch(*buffers)
    checked_value(sorted(r["ordinal"] for r in cases), sorted(NINETEEN), "batch identities")
    rows = {r["ordinal"]: {**r, "public_projection_sha256": NINETEEN_FILES[0][1],
                           "public_readback_sha256": NINETEEN_FILES[1][1]} for r in cases}
    original, sources = public_rows(source_dir, [5924024])
    earlier = original[5924024]
    _, pilot_projection, _ = SOURCES[0]
    first = json.loads(core.pinned(source_dir / pilot_projection[0], pilot_projection[1]))["cases"][0]
    expanded = [r for r in json.loads(buffers[0])["cases"] if r["release_ordinal"] == 5924024]
    checked_value(len(expanded), 1, "unique expanded pilot")
    for key, value in expanded[0].items():
        checked_value(first[key], value, f"original and expanded projection {key}")
    # The enlarged public table omits the original's URN and pathways to its
    # caller. Keep the earlier, more detailed receipt as the counted case.
    for key in ("ordinal", "assessment_sha256", "native_final_sha256", "independent_final_sha256",
                "native_task_complete_utc", "artifact_status", "process_status", "source_status",
                "source_extent", "scope_level", "outer_status"):
        checked_value(rows[5924024][key], earlier[key], f"first public assessment {key}")
    rows[5924024] = earlier
    sources.update(NINETEEN_FILES)
    return {n: (rows[n] if n == 5924024 else {**rows[n], "occurrence_id_source": PHYSICAL_ID_SOURCE})
            for n in requested}, sources


def summarize(previous, physical, rows, source_hashes):
    checked_value(physical["comparison_sha256"], PREDECESSOR[1], "physical comparison predecessor")
    previous_count = previous["observed_authored_across_hosts"]
    checked_value(physical["verified_originals_before"], previous_count, "reconstructed previous identities")
    checked_value(physical["additional_assessments_verified"], 0, "identity lookup scope")
    checked_value(sorted(row["ordinal"] for row in physical["rows"]), sorted(rows), "physical original set")
    result = []
    for entry in physical["rows"]:
        row = rows[entry["ordinal"]]
        if "occurrence_id" in row:
            checked_value(row["occurrence_id"], entry["occurrence_id"], "operator and actual released occurrence")
        else:
            checked_value(row.get("occurrence_id_source"), PHYSICAL_ID_SOURCE, "source for derived occurrence ID")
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


def compare(root, release, source_dir, requested, cohort=None):
    if cohort == "nineteen":
        requested = list(NINETEEN) if requested is None else requested
        published, sources = batch_rows(source_dir, requested)
    else:
        core.require(cohort is None and requested, "Select an enrolled cohort or original")
        published, sources = public_rows(source_dir, requested)
    path = root / PREDECESSOR[0]
    previous = json.loads(core.pinned(path, PREDECESSOR[1]))
    physical = identities(root, release, path, PREDECESSOR[1], requested)
    result = summarize(previous, physical, published, sources)
    if cohort == "nineteen" and 5924024 in published:
        retained = dict(physical, rows=[r for r in physical["rows"] if r["ordinal"] == 5924024])
        _, projection, readback = SOURCES[0]
        first = summarize(previous, retained, {5924024: published[5924024]}, dict((projection, readback)))
        data = (json.dumps(first, indent=2, sort_keys=True) + "\n").encode()
        checked_value(hashlib.sha256(data).hexdigest(), PRIOR_PUBLIC_ONE_SHA, "identical first public census receipt")
        result["retained_first_public_comparison_sha256"] = PRIOR_PUBLIC_ONE_SHA
        result["additional_observed_beyond_first_public_cutoff"] = (
            result["observed_authored_across_hosts"] - first["observed_authored_across_hosts"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "release", "source-dir", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--ordinal", type=int, action="append")
    parser.add_argument("--cohort", choices=["nineteen"])
    args = parser.parse_args()
    receipt = compare(args.root, args.release, args.source_dir, args.ordinal, args.cohort)
    print(publish(args.release.resolve(strict=True), args.out.absolute(), receipt))
