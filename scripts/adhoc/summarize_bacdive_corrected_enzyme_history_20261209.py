"""Build the finite #224 historical overlay for #1249/#1250, 2026-12-09.

Inputs are both completed, checksum-pinned case readbacks. The output is a
small private receipt suitable for an occurrence-based first-review skip list.
"""

import argparse
import json
from pathlib import Path

from trace_bacdive_corrected_enzyme_substrates_20261209 import MANIFEST, Pinned, save

VERSIONS = {
    "original": (
        "07b86270794252f073f85ba7cc0d93ee8296b4785ca4060f697aedda10a9d86b",
        "70c2d74a561ae8c378e4786812f1d0c5300cc764051b589cfdd22203a945bcff",
    ),
    "portable": (
        "3cdc3ea717df9417716003ca4d1efde747178960738352593b1d3ea58a1cc388",
        "9b7bef9e9f97eddb39933458c66ae997ab1631a348fef20b54235be506f6f3d6",
    ),
    "historical": (
        "6c089fd2d96bc47ca5b71bd90d1b73169679c47b75fbe4f445fec8e67740534a",
        "9b7bef9e9f97eddb39933458c66ae997ab1631a348fef20b54235be506f6f3d6",
    ),
}


def summarize(paths, generation):
    rows = []
    seen = set()
    for path, expected in zip(paths, VERSIONS[generation], strict=True):
        case = json.loads(Pinned(path, expected).read_bytes())
        row = {
            k: case[k]
            for k in (
                "release_ordinal",
                "release_occurrence_id",
                "release_row_sha256",
                "producer_data_ordinal",
                "producer_row_sha256",
                "assertion",
                "precutoff_source",
            )
        }
        row["correction_policy_ids"] = [c["policy_id"] for c in case["source_corrections"]]
        row["original_mapping_physical_lines"] = [
            c["physical_line"] for c in case["source_corrections"]
        ]
        row["case_sha256"] = expected
        if (
            case["cutoff"] != "2026-11-20T05:26:45Z"
            or case["eligible"] is not True
            or case["historical_occurrences_supported"] != 1
            or any(case["overlap"].values())
            or case["credits"] != {"calibration": 0, "scientific": 0, "production": 0}
            or case["release_occurrence_id"] in seen
        ):
            raise ValueError("source scope, overlapping case or scope change")
        seen.add(case["release_occurrence_id"])
        rows.append(row)
    if [row["release_ordinal"] for row in rows] != [7526, 7532]:
        raise ValueError("original release ordinals")
    return {
        "format": "edgemech-finite-historical-corrections/"
        + {"original": "v1", "portable": "v2", "historical": "history-only-v1"}[generation],
        "manifest_sha256": MANIFEST,
        "edge_member_sha256": "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a",
        "cutoff": "2026-11-20T05:26:45Z",
        "rows": rows,
        "prior_minimum": 485,
        "prior_four_inventory_eligible": 475,
        "prior_named_taxonomy_increment": 10,
        "new_disjoint_occurrences": len(rows),
        "eligible_historical_minimum": 485 + len(rows),
        "calibration_credit": 0,
        "scientific_credit": 0,
        "production_credit": 0,
        "formal_queues_assigned": False,
        "limits": "Counts only dated individual substrate-correction decisions bound to exact producer and release rows. Bulk preservation of 16 finalized assertions adds no other historical assessments.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", choices=VERSIONS, required=True)
    parser.add_argument("--glucoside", type=Path, required=True)
    parser.add_argument("--galactoside", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    save(options.output, summarize((options.glucoside, options.galactoside), options.generation))
