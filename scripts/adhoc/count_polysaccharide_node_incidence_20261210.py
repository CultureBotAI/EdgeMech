"""Count frozen September endpoint occurrences for KG-Microbe #2168, 2026-12-10.

Read the release edge TSV and selected scope bitmaps. Write an immutable JSON
canary or a release-wide aggregate. Count each physical edge once per scope.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once

SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
TARGETS = {"CHEBI:15443": "inulin", "CHEBI:28017": "starch", "CHEBI:28087": "glycogen"}
TARGET_BYTES = {key.encode() for key in TARGETS}
PILOT = 5924063
PILOT_HASH = "9cc9ecfb7e12e2a924f745ac4d4bafa0469505369de245ef80f8fdb1bb6f3e05"


def totals():
    return {
        "occurrences": 0,
        "by_node": {key: Counter(subject=0, object=0, either=0) for key in TARGETS},
        "by_primary_knowledge_source": Counter(),
        "both_endpoints_targeted": 0,
        "two_distinct_targets": 0,
    }


def count_row(raw, counts):
    subject, _, obj, _, source, _ = raw.split(b"\t", 5)
    targets = {subject, obj} & TARGET_BYTES
    if not targets:
        return
    counts["occurrences"] += 1
    counts["by_primary_knowledge_source"][source.decode()] += 1
    counts["both_endpoints_targeted"] += subject in TARGET_BYTES and obj in TARGET_BYTES
    counts["two_distinct_targets"] += len(targets) == 2
    for curie in targets:
        node = counts["by_node"][curie.decode()]
        node["either"] += 1
        node["subject"] += subject == curie
        node["object"] += obj == curie


def read_bitmap(scope, part):
    packed = (scope / part["file"]).read_bytes()
    if digest(packed) != part["sha256"]:
        raise ValueError(f"Compressed scope mismatch for {part['file']}")
    bitmap = zlib.decompress(packed)
    if digest(bitmap) != part["bitmap_sha256"]:
        raise ValueError(f"Inflated scope mismatch for {part['file']}")
    return bitmap


def scan(edges, scope, full):
    metadata = (scope / "selected-scope-manifest.json").read_bytes()
    if digest(metadata) != SCOPE:
        raise ValueError("Wrong eligibility manifest")
    manifest = json.loads(metadata)
    result = {
        "phase": "full" if full else "one_occurrence",
        "scope_manifest_sha256": SCOPE,
        "target_nodes": TARGETS,
        "eligible": totals(),
        "excluded": totals(),
        "scientific_review_credit": 0,
    }
    with edges.open("rb") as stream:
        header = stream.readline()
        if header.split(b"\t")[:5] != [
            b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"
        ]:
            raise ValueError("Unexpected release header")
        member = hashlib.sha256(header)
        for part in manifest["partitions"]:
            bitmap = read_bitmap(scope, part)
            for index in range(part["last"] - part["first"] + 1):
                raw = stream.readline()
                if not raw:
                    raise ValueError("Release truncated")
                ordinal = part["first"] + index
                if full:
                    member.update(raw)
                elif ordinal != PILOT:
                    continue
                eligible = bool(bitmap[index // 8] & (1 << (index % 8)))
                if ordinal == PILOT:
                    if digest(raw) != PILOT_HASH or not eligible:
                        raise ValueError("Glycogen canary row or eligibility mismatch")
                    result["canary"] = {"ordinal": PILOT, "row_sha256": PILOT_HASH}
                count_row(raw, result["eligible" if eligible else "excluded"])
                if not full:
                    return result
        if stream.read(1) or member.hexdigest() != MEMBER:
            raise ValueError("Whole release edge member mismatch")
    result["verified_edge_member_sha256"] = MEMBER
    result["release_denominators"] = {
        key: manifest[key] for key in ("occurrences", "eligible", "excluded")
    }
    return result


def check_canary(data):
    eligible = totals()
    eligible["occurrences"] = 1
    eligible["by_node"]["CHEBI:28087"].update(object=1, either=1)
    eligible["by_primary_knowledge_source"]["infores:bacdive"] = 1
    expected = {
        "phase": "one_occurrence",
        "scope_manifest_sha256": SCOPE,
        "target_nodes": TARGETS,
        "canary": {"ordinal": PILOT, "row_sha256": PILOT_HASH},
        "eligible": eligible,
        "excluded": totals(),
        "scientific_review_credit": 0,
    }
    if data != encoded(expected):
        raise ValueError("Canary result differs from frozen eligible glycogen occurrence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edges", type=Path, required=True)
    parser.add_argument("--scope", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verified-canary", type=Path)
    args = parser.parse_args()
    if args.verified_canary:
        check_canary(args.verified_canary.read_bytes())
    data = encoded(scan(args.edges, args.scope, bool(args.verified_canary)))
    if not args.verified_canary:
        check_canary(data)
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Persisted result mismatch")


if __name__ == "__main__":
    main()
