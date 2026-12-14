"""Recover exact merged-release rows for the historical ten-quote pilot, 2026-12-09.

Read the final historical bundle, original cohort, pinned census partitions and
merged TSV. Print private identifier-only reconciliation, with no review credit.
"""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from edgemech.evidence_campaign import load_cohort

BUNDLE_SHA = "1fecdea5b3c118d687096a3c3584fed95f5463ffd49d19501e2d8f543a700ccd"
COHORT_SHA = "bd3d9ad56e74a4661830a9253b4fc58006ac6b6a081b57ba42e6497e7a50681d"
CANDIDATES_SHA = "32522e9a12210217a15cbf17e6ef1be75234140480d010701a5abf7229cd56be"
CENSUS_SHA = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
SOURCE_SHA = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"


def require(value, msg):
    if not value:
        raise ValueError(msg)


def pinned(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"Input pin mismatch for {path.name}")
    return data


def check_member(member, expected_lines, expected_sha, expected_count, header):
    digest = hashlib.sha256()
    count = 0
    seen = set()
    with member.open("rb") as handle:
        first = handle.readline()
        require(first == header, "Release header mismatch")
        digest.update(first)
        for count, raw in enumerate(handle, 1):
            digest.update(raw)
            if count in expected_lines:
                require(raw == expected_lines[count], f"Different release bytes at row {count}")
                seen.add(count)
    require(count == expected_count and digest.hexdigest() == expected_sha, "Release SHA or row count mismatch")
    require(seen == set(expected_lines), "Release row locator missing")


def recover(workspace, release, candidates, phase):
    bundle = json.loads(pinned(workspace / "chemical-scope-full-v3-20261110/bundle.json", BUNDLE_SHA))
    ids = bundle["reviews"][0]["document"]["scope"]["reviewed_target_ids"]
    require(len(ids) == len(set(ids)) == 10, "Unexpected historical reviewed IDs")
    cohort_root = workspace / "literature-cohort-full-v2-20261109"
    pinned(cohort_root / "manifest.json", COHORT_SHA)
    cohort, originals, _ = load_cohort(cohort_root)
    census_root = workspace / "validation-20261107/full-native-overlap-expanded"
    census = json.loads(pinned(census_root / "census-manifest.json", CENSUS_SHA))
    require(cohort["census_sha256"] == CENSUS_SHA and cohort["source"] == census["source"], "Census scope mismatch")
    source = cohort["source"]
    original = json.loads(pinned(release / "manifest.json", SOURCE_SHA))
    member = source["edge_member"]
    descriptor = original["members"][member]
    require(source["manifest_sha256"] == SOURCE_SHA and source["edge_member_sha256"] == descriptor["sha256"]
            == MEMBER_SHA, "Different merged release or member")
    prior = set(json.loads(pinned(candidates, CANDIDATES_SHA))["candidate_union_ids"])
    selected_ids = ids[:1] if phase == "canary" else ids
    selected = {row["row_number"]: row for row in originals if row["occurrence_id"] in selected_ids}
    require(len(selected) == len(selected_ids), "Selected historical row missing or ambiguous")
    expected = {n: base64.b64decode(row["source_row_base64"], validate=True) for n, row in selected.items()}
    linked = []
    for part in census["partitions"]:
        numbers = [n for n in selected if part["first_row"] <= n <= part["last_row"]]
        if not numbers:
            continue
        buf = pinned(census_root / part["path"], part["sha256"])
        columns = ["row_number", "occurrence_id", "row_sha256", "source_row"]
        rows = pq.read_table(pa.BufferReader(buf), columns=columns, filters=[("row_number", "in", numbers)])
        for row in rows.to_pylist():
            n = row["row_number"]
            require(row["source_row"] == expected[n] and row["occurrence_id"] == selected[n]["occurrence_id"]
                    and row["row_sha256"] == selected[n]["row_sha256"], "Census row identity mismatch")
            linked.append({"occurrence_id": row["occurrence_id"], "row_number": n, "row_sha256": row["row_sha256"],
                           "census_partition_sha256": part["sha256"], "included_in_candidate_ledger":
                           row["occurrence_id"] in prior})
    require(sorted(r["row_number"] for r in linked) == sorted(selected), "Census row locator missing or duplicated")
    check_member(release / member, expected, MEMBER_SHA, descriptor["rows"], bytes.fromhex(source["header_hex"]))
    return {"phase": phase, "historical_bundle_sha256": BUNDLE_SHA, "historical_cohort_sha256": COHORT_SHA,
            "candidate_ledger_sha256": CANDIDATES_SHA, "source_manifest_sha256": SOURCE_SHA,
            "member": member, "member_sha256": MEMBER_SHA, "census_manifest_sha256": CENSUS_SHA,
            "exact_release_links": sorted(linked, key=lambda r: r["row_number"]), "production_credit": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("workspace", "release", "candidates"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    print(json.dumps(recover(args.workspace, args.release, args.candidates, args.phase), sort_keys=True))


if __name__ == "__main__":
    main()
