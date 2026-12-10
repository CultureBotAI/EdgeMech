"""Reconcile 22 identified M5 preparations with the frozen 63 and November history.

Use a byte-authenticated, metadata-only output of the native projector, original census
shards, scope map, 63-case ledger, and historical receipts. No new reviews. 2026-12-10.
"""

import argparse
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from append_nonblind_assessments_20261209 import ANCHOR_SHA, anchor_rows
from extend_nonblind_six_axis_coverage_20261209 import PRIOR_SHA
from kg_microbe_curation.identity import occurrence_id
from nonblind_six_axis_coverage_20261209 import (
    FROZEN,
    FROZEN_SHA,
    HISTORY,
    MANIFEST,
    MEMBER,
    MEMBER_SHA,
    SCOPE,
    eligible,
    historical_pairs,
    pinned,
    private_readback,
    require,
    sha,
)
from project_native_authored_coverage_20261210 import ROSTER

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
CURRENT_FILE = "drc1506-bcrc-4391464-deposit-20261209/ledger-append-01.json"
CURRENT_SHA = "15dac0be86fa047acbee356c94ddec77daedbb51192f64a9e7f1341afb621f98"
NATIVE_PINS = {
    "canary": "549172e091868f32493e8edeb6691623e5d6c360d93d0b1b1203e8542a01af45",
    "full": "19b17aeca0566110a92a7edf5fd2d5af3a58c0fa94686c6a6a67a9335e659351",
}
AUTHORED = {"authored_categories", "authored_narrative"}


def view(root):
    current = anchor_rows(root)
    additions = json.loads(pinned(root / CURRENT_FILE, CURRENT_SHA))
    current.update({row["ordinal"]: row for row in additions["rows"]})
    require(len(current) == len({r["occurrence_id"] for r in current.values()}) == 63, "Wrong named census")
    return current


def reconcile(root, census_dir, projection, phase):
    native = json.loads(pinned(projection, NATIVE_PINS[phase]))
    expected = [7594] if phase == "canary" else sorted(ROSTER)
    require(native["format"] == "edgemech-native-authored-projection/v1" and native["phase"] == phase
            and [r["ordinal"] for r in native["rows"]] == expected, "Wrong native scope")

    current = view(root)
    history = historical_pairs(root)
    frozen = set(pinned(root / FROZEN, FROZEN_SHA).decode().splitlines())
    require(len(frozen) == 10, "Wrong calibration roster")
    archive = json.loads(pinned(census_dir / "census-manifest.json", CENSUS))
    scope_dir = root / "selected-review-scope-v1"
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    require(scope["release_manifest_sha256"] == MANIFEST and scope["edge_member_sha256"] == MEMBER_SHA,
            "Wrong release for selected scope")

    prior_shard = None
    current_ids = {r["occurrence_id"] for r in current.values()}
    history_ids = set(history.values())
    authored_ids = set()
    observed_ids = set()
    counts = Counter()
    for row in native["rows"]:
        n, oid = row["ordinal"], row["occurrence_id"]
        part = archive["partitions"][(n - 1) // 20000]
        if part != prior_shard:
            table = pq.read_table(pa.BufferReader(pinned(census_dir / part["path"], part["sha256"])),
                                  columns=["row_number", "row_sha256", "occurrence_id", "source_row"])
            prior_shard = part
        require(part["first_row"] <= n <= part["last_row"] and len(table) == part["rows"], "Wrong release partition")
        stored = table.slice(n - part["first_row"], 1).to_pylist()[0]
        row_sha = sha(stored["source_row"])
        generated = occurrence_id(manifest_sha256=MANIFEST, member=MEMBER, member_sha256=MEMBER_SHA,
                                  row_number=n, row_sha256=row_sha)
        require((stored["row_number"], stored["row_sha256"], stored["occurrence_id"], oid)
                == (n, row_sha, generated, generated), "Native identity differs from original occurrence")
        require(eligible(scope_dir, scope, n), "Outside selected review scope")
        require((n in current) == (oid in current_ids) and
                (n not in current or current[n]["occurrence_id"] == oid),
                "Versioned ordinal/ID mismatch")
        require((n in history) == (oid in history_ids) and
                (n not in history or history[n] == oid), "Historical ordinal/ID mismatch")
        require(oid not in observed_ids, "Repeated native identity")
        observed_ids.add(oid)
        row.update(row_sha256=row_sha, partition_sha256=part["sha256"], scope="eligible",
                   in_versioned_63=n in current, in_historical_488=n in history,
                   in_frozen_ten=oid in frozen)
        if n in current:
            row["versioned_decision_sha256"] = current[n]["versions"][-1]["sha256"]
        counts[row["native_extent"]] += 1
        if row["native_extent"] in AUTHORED:
            authored_ids.add(oid)
    return {
        "format": "edgemech-native-authored-coverage/v1", "phase": phase,
        "authority": {"native_projection": NATIVE_PINS[phase], "original_manifest": MANIFEST,
                      "original_member": MEMBER_SHA, "census": CENSUS, "scope": SCOPE,
                      "named_43": PRIOR_SHA, "increment_to_45": ANCHOR_SHA, "versioned_63": CURRENT_SHA,
                      "historical_sources": HISTORY, "frozen_ten": FROZEN_SHA},
        "rows": native["rows"],
        "summary": {"originals_examined": len(observed_ids), "native_extents": dict(sorted(counts.items())),
                    "versioned": len(current_ids), "historical": len(history_ids),
                    "versioned_or_historical": len(current_ids | history_ids),
                    "native_six_authored": len(authored_ids),
                    "native_six_already_versioned": len(authored_ids & current_ids),
                    "native_six_outside_versioned": len(authored_ids - current_ids),
                    "new_authored_in_history": len((authored_ids - current_ids) & history_ids),
                    "new_authored_in_frozen_ten": len((authored_ids - current_ids) & frozen),
                    "any_current_authored": len(authored_ids | current_ids),
                    "any_current_authored_or_historical": len(authored_ids | current_ids | history_ids),
                    "new_formal_scientific_credit": 0, "new_calibration_credit": 0, "new_production_credit": 0},
    }


def publish(path, report):
    data = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.link(tmp, path)
            private_readback(path, data)
            require(os.path.samestat(os.fstat(f.fileno()), path.lstat()), "Published inode changed")
        finally:
            tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "projection", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--phase", choices=["canary", "full"], required=True)
    a = p.parse_args()
    publish(a.out, reconcile(a.root, a.census, a.projection, a.phase))
