"""Add the Task65 public metadata to the preserved nineteen-original census.

Inputs are the #708 public cutoff and two Task65 public receipts. Checks
physical September rows and earlier memberships; exports private cumulative
identity rows with their earlier access qualifications. December 10, 2026.
"""

import argparse
import json
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from check_pending_native_original_ids_20261210 import identities
from compare_public_census_projection_20261210 import NINETEEN, PHYSICAL_ID_SOURCE, PREDECESSOR
from verified_native_table_20261210 import checked_value
from verified_public_task65_census_20261210 import project_task65
from verify_native_local_assessment_delta_20261210 import publish

CUTOFF = (
    "authorship-nineteen-verified-443.json",
    "6150a833a4f8bab66f0f4e5ed202740bebb87eb08a373e4645cb8d050aa146a3",
)
TASK65 = (3278882, 295101, 295096, 295128, 295121)
SOURCES = (
    (
        "CENSUS-TASK65-FIVE-PUBLIC-PROJECTION-446-01.json",
        "24ec0dd113f264de0915bdbe22faf1f4f246e77dd61879f3d6e6b0b6514d4169",
    ),
    (
        "CENSUS-TASK65-FIVE-PUBLIC-READBACK-446-01.json",
        "615f8e2ef1c90045df366d65cf263535615fb2ea5598388057827042c37ff0c3",
    ),
)


def extend(prior, physical, selected):
    checked_value(prior["predecessor_sha256"], PREDECESSOR[1], "original comparison")
    checked_value(physical["comparison_sha256"], PREDECESSOR[1], "physical lookup baseline")
    checked_value(
        physical["verified_originals_before"],
        prior["previous_authored"],
        "earlier authored baseline",
    )
    checked_value(physical["additional_assessments_verified"], 0, "physical lookup scope")
    checked_value(
        sorted(r["ordinal"] for r in prior["rows"]), sorted(NINETEEN), "prior public originals"
    )
    checked_value(prior["observed_authored_across_hosts"], 186, "verified preceding 186")
    checked_value(
        sorted(r["ordinal"] for r in physical["rows"]), sorted(selected), "selected physical rows"
    )
    checked_value(
        len({r["occurrence_id"] for r in physical["rows"]}),
        len(selected),
        "distinct physical identities",
    )
    previous = {r["ordinal"]: r for r in prior["rows"]}
    previous_urns = {r["occurrence_id"] for r in previous.values()}
    rows = []
    for edge in physical["rows"]:
        n = edge["ordinal"]
        row = selected[n]
        checked_value(row["ordinal"], n, "Task65 original")
        checked_value(row["artifact_status"], "PASS", "bounded artifact disposition")
        checked_value(edge["eligible"], True, "September eligibility")
        checked_value(edge["already_observed"], False, "already in initial 167")
        core.require(
            n not in previous and edge["occurrence_id"] not in previous_urns,
            "Already counted in #708",
        )
        if "occurrence_id" in row:
            checked_value(
                row["occurrence_id"], edge["occurrence_id"], "present occurrence identifier"
            )
        rows.append(
            {
                **row,
                **edge,
                "occurrence_id_source": PHYSICAL_ID_SOURCE,
                "public_projection_sha256": SOURCES[0][1],
                "public_readback_sha256": SOURCES[1][1],
            }
        )
    return {
        "format": "edgemech-public-metadata-authorship-extension/v1",
        "initial_comparison_sha256": PREDECESSOR[1],
        "prior_public_comparison_sha256": CUTOFF[1],
        "public_sources_sha256": {**prior["public_sources_sha256"], **dict(SOURCES)},
        "previous_authored": prior["observed_authored_across_hosts"],
        "previous_authored_or_historical": prior["observed_authored_or_historical_across_hosts"],
        "new_publicly_attested_originals": len(rows),
        "observed_authored_across_hosts": prior["observed_authored_across_hosts"] + len(rows),
        "observed_authored_or_historical_across_hosts": prior[
            "observed_authored_or_historical_across_hosts"
        ]
        + sum(not r["historical_overlap"] for r in rows),
        "verified_six_axis": prior["previous_versioned_six_axis"] + prior["new_versioned_six_axis"],
        "new_versioned_six_axis": 0,
        "private_assessor_files_reopened": 0,
        "new_formal_credit": 0,
        "new_calibration_credit": 0,
        "new_production_credit": 0,
        "rows": prior["rows"] + rows,
    }


def compare(root, release, source_dir, selection):
    wanted = list(TASK65) if selection is None else selection
    core.require(
        wanted and len(wanted) == len(set(wanted)) and set(wanted) <= set(TASK65),
        "Unknown or repeated Task65 original",
    )
    prior = json.loads(core.pinned(source_dir / CUTOFF[0], CUTOFF[1]))
    cases = project_task65(*(core.pinned(source_dir / name, sha) for name, sha in SOURCES))
    checked_value(
        sorted(r["ordinal"] for r in cases), sorted(TASK65), "complete enrolled public roster"
    )
    selected = {r["ordinal"]: r for r in cases if r["ordinal"] in wanted}
    physical = identities(root, release, root / PREDECESSOR[0], PREDECESSOR[1], wanted)
    return extend(prior, physical, selected)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "release", "source-dir", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--ordinal", type=int, action="append")
    a = p.parse_args()
    result = compare(a.root, a.release, a.source_dir, a.ordinal)
    print(publish(a.release.resolve(strict=True), a.out.absolute(), result))
