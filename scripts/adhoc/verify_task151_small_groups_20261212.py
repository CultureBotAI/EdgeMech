"""Reopen Task151's eight covered groups and the three-original assay group, 2026-12-12.

EdgeMech #321. Inputs are the September release, scope, Task151 group counts and
physical census, and the existing assay packet. Emit private occurrence identities
and census roles. Pilot authenticates one singleton before the full comparison.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from nonblind_six_axis_coverage_20261209 import (
    MANIFEST,
    MEMBER,
    MEMBER_SHA,
    SCOPE,
    eligible,
    pinned,
    require,
    sha,
)
from reconcile_native_authored_coverage_20261210 import publish

COVERAGE = "f9758d4456abf814e8cf5eb4d40d3a0f6129c2eb1e9a3863bf32d198161b93a7"
CENSUS = "10d77ce681cc92ae712e6f1227d1f68b599ffb40b693963488d9adc0777f9290"
ASSAY_PACKET = "82ce4e52902bdef736484803212a9ed7e459e9b3fea764a7e2dc5d5f505d1e2f"
CONTROL = ("infores:metatraits", "METPO:2000021")
ASSAY = ("infores:assay-metadata", "MICRO:0001215")


def measure(root, release, full):
    coverage = json.loads(pinned(root / "source-predicate-coverage-759-20261212/full.json", COVERAGE))
    census = pinned(root / "task151-census-268-20261212/handoff/exact-759.tsv", CENSUS)
    ledger = {}
    for line in census.decode().splitlines():
        n, urn, digest, role = line.split("\t")
        ledger[int(n)] = (urn, digest, role)
    require(len(ledger) == 759, "Different census")
    scope_dir = root / "selected-review-scope-v1"
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    manifest = json.loads(pinned(release / "manifest.json", MANIFEST))["members"][MEMBER]
    require(manifest["sha256"] == coverage["release_sha256"] == MEMBER_SHA
            and coverage["scope_sha256"] == SCOPE, "Different release or scope")

    counts = {(g["source"], g["predicate"]): g for g in coverage["groups"]
              if g["outside_documented_or_reported"] == 0 or (g["source"], g["predicate"]) == ASSAY}
    require(len(counts) == 9 and counts[ASSAY]["outside_documented_or_reported"] == 1
            and counts[CONTROL]["eligible"] == 1, "Different group selection")
    keys = sorted(counts) if full else [CONTROL]
    by_pair = {(s.encode(), p.encode()): (s, p) for s, p in keys}
    found = {key: [] for key in keys}
    h = hashlib.sha256()
    with (release / MEMBER).open("rb") as f:
        header = next(f)
        require(header.split(b"\t")[:5] ==
                [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"],
                "Unexpected release columns")
        h.update(header)
        for n, raw in enumerate(f, 1):
            h.update(raw)
            _, predicate, _, _, source, _ = raw.split(b"\t", 5)
            key = by_pair.get((source, predicate))
            if key is None or not eligible(scope_dir, scope, n):
                continue
            digest = sha(raw)
            urn = occurrence_id(manifest_sha256=MANIFEST, member=MEMBER, member_sha256=MEMBER_SHA,
                                row_number=n, row_sha256=digest)
            role = "outside"
            if n in ledger:
                expected_urn, expected_digest, role = ledger[n]
                require((urn, digest) == (expected_urn, expected_digest), "Different enrolled occurrence")
            found[key].append({"ordinal": n, "occurrence_id": urn, "row_sha256": digest, "role": role})
    require(n == manifest["rows"] and h.hexdigest() == MEMBER_SHA, "Incomplete or different release")
    groups = []
    for key, rows in found.items():
        group = counts[key]
        roles = Counter(r["role"] for r in rows)
        require(len(rows) == group["eligible"] and roles["outside"] == group["outside_documented_or_reported"]
                and roles["authored"] + roles["authored_and_historical"] == group["authored"]
                and roles["historical_only"] + roles["authored_and_historical"] == group["historical"]
                and roles["authored_and_historical"] == group["authored_and_historical"]
                and roles["reported_only"] == group["public_report_only"]
                and set(roles) <= {"outside", "authored", "historical_only", "authored_and_historical", "reported_only"},
                "Physical rows or roles differ from group table")
        groups.append({"source": key[0], "predicate": key[1], "rows": rows})
    return groups


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "release", "out"):
        cli.add_argument("--" + name, required=True, type=Path)
    cli.add_argument("--pilot-sha256")
    args = cli.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    full = args.phase == "full"
    pilot_bytes = None
    if full:
        require(bool(args.pilot_sha256), "Full inventory requires the saved pilot digest")
        pilot_bytes = pinned(args.out / "pilot.json", args.pilot_sha256)
    groups = measure(args.root, args.release, full)
    metadata = {"release_manifest_sha256": MANIFEST, "release_member_sha256": MEMBER_SHA,
                "scope_sha256": SCOPE, "census_sha256": CENSUS, "group_table_sha256": COVERAGE}
    pilot = {**metadata, "groups": [g for g in groups if (g["source"], g["predicate"]) == CONTROL]}
    if not full:
        publish(args.out / "pilot.json", pilot)
        return
    require(pilot_bytes == (json.dumps(pilot, sort_keys=True, indent=2) + "\n").encode(),
            "Full inventory did not reproduce the saved pilot")
    assay, = (g["rows"] for g in groups if (g["source"], g["predicate"]) == ASSAY)
    packet = pinned(args.root / "assay-metadata-process-remainder-20261211/operator/GROUP-IDENTITIES.tsv",
                    ASSAY_PACKET)
    expected = [[str(r["ordinal"]), r["occurrence_id"], r["row_sha256"], "eligible"] for r in assay]
    require([line.split("\t")[:4] for line in packet.decode().splitlines()] == expected,
            "Assay inventory differs from existing packet")
    publish(args.out / "inventory.json", {**metadata, "groups": groups, "pilot_sha256": sha(pilot_bytes),
                                        "assay_packet_identities_sha256": ASSAY_PACKET})


if __name__ == "__main__":
    main()
