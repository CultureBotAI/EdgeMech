"""Verify a planner census against physical release bytes and frozen eligibility for #1600, 2026-12-13."""

import hashlib
import json
import zlib
from bisect import bisect_left
from collections import defaultdict

from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE, SCOPE
from verify_bacdive_med_completeness_20261210 import checked_file, require

EDGE_FILE = "merged-kg_edges.tsv"


def verify_rows(stream, entries, descriptor):
    expected = {row["ordinal"]: row for row in entries}
    total = descriptor["rows"]
    require(expected and len(expected) == len(entries) and min(expected) > 0 and max(expected) <= total,
            "Ledger ordinal outside release or repeated")
    digest = hashlib.sha256(stream.readline())
    row_number = 0
    for row_number, raw in enumerate(stream, 1):
        digest.update(raw)
        if entry := expected.get(row_number):
            row_sha = hashlib.sha256(raw).hexdigest()
            urn = occurrence_id(manifest_sha256=RELEASE, member=EDGE_FILE, member_sha256=MEMBER,
                                row_number=row_number, row_sha256=row_sha)
            require((urn, row_sha) == (entry["occurrence_id"], entry["row_sha256"]),
                    f"Physical identity differs at {row_number}")
    require(row_number == total and digest.hexdigest() == descriptor["sha256"],
            "Release member length or digest differs")


def verify_ledger(root, release_dir, entries):
    manifest = json.loads(checked_file(release_dir / "manifest.json", RELEASE))
    descriptor = manifest["members"][EDGE_FILE]
    require(descriptor["sha256"] == MEMBER, "Wrong release member")
    with (release_dir / EDGE_FILE).open("rb") as stream:
        verify_rows(stream, entries, descriptor)

    scope_dir = root / "selected-review-scope-v1"
    scope = json.loads(checked_file(scope_dir / "selected-scope-manifest.json", SCOPE))
    require(scope["release_manifest_sha256"] == RELEASE and scope["edge_member_sha256"] == MEMBER
            and scope["occurrences"] == descriptor["rows"], "Different eligibility release")
    shards = scope["partitions"]
    ends = [p["last"] for p in shards]
    selected = defaultdict(list)
    for row in entries:
        number = row["ordinal"]
        selected[bisect_left(ends, number)].append(number)
    for index, numbers in selected.items():
        shard = shards[index]
        bits = zlib.decompress(checked_file(scope_dir / shard["file"], shard["sha256"]))
        offsets = [n - shard["first"] for n in numbers]
        require(all(i >= 0 and bits[i // 8] & (1 << (i % 8)) for i in offsets),
                "Ledger contains an ineligible physical original")
