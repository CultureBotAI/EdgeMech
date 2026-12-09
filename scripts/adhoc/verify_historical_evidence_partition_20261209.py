"""Independently reopen the #224 evidence-status capsule against #315 and #382, 2026-12-09.

Authenticate the two original inventories and each eligibility file. Check one or
all partition ranges with independent integer set operations and ordinal identities.
"""

import argparse
import base64
import gzip
import json
import zlib
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_historical_quote_release_20261209 import MEMBER_SHA, SOURCE_SHA, pinned, require

SCOPE_PIN = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
HISTORY_PIN = "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9"
LABELS = ("eligible_with_verified_pre_cutoff_assessment",
          "eligible_without_such_evidence_in_these_inventories", "excluded_ontology")
BOUNDARY = {"archive_coverage_exhaustive": False, "formal_queue_A_B_assigned": False,
            "post_cutoff_completions_in_historical_set": False, "scientific_review_credit_added": 0}


def masks(eligible, witnessed, width):
    universe = (1 << width) - 1
    require(width > 0 and not (eligible | witnessed) >> width, "Bits outside partition")
    groups = (eligible & witnessed, eligible & ~witnessed, universe ^ eligible)
    yes, unknown, excluded = groups
    require((yes | unknown | excluded) == universe
            and not ((yes & unknown) | (yes & excluded) | (unknown & excluded)), "Incomplete partition")
    return dict(zip(LABELS, (bits.bit_count() for bits in groups), strict=True))


def same_json(actual, expected):
    """Compare sorted JSON representations so numeric and Boolean types survive replay."""
    return encoded(actual) == encoded(expected)


def examine(index, scope, receipts, scope_dir, phase):
    require(set(index) == {"format", "phase", "cutoff", "release_manifest_sha256", "edge_member_sha256",
                           "scope_sha256", "historical_evidence_sha256", "source_groups", "limits", "counts",
                           "covered_occurrences", "partitions"}, "Unexpected index fields")
    parts = scope["partitions"] if phase == "full" else scope["partitions"][:1]
    result = dict.fromkeys(LABELS, 0)
    all_rows = {r["ordinal"]: r for r in receipts["rows"]}
    seen = set()
    require(len(all_rows) == len(receipts["rows"]) == 600, "Different historical inventory")
    require(index["format"] == "edgemech-precutoff-evidence-partition/v1"
            and index["phase"] == phase and same_json(index["limits"], BOUNDARY)
            and index["cutoff"] == receipts["historical_attestation"]["cutoff"]
            and index["release_manifest_sha256"] == scope["release_manifest_sha256"] == SOURCE_SHA
            and index["edge_member_sha256"] == scope["edge_member_sha256"] == MEMBER_SHA
            and index["scope_sha256"] == SCOPE_PIN and index["historical_evidence_sha256"] == HISTORY_PIN
            and same_json(index["source_groups"], receipts["groups"]), "Different index or review authority")
    previous = 0
    for section, original in zip(index["partitions"], parts, strict=True):
        require(set(section) == {"index", "first", "last", "bitmap_sha256", "scope_file_sha256",
                                 "compressed_scope_bitmap_b64", "historical_rows", "counts"},
                "Unexpected partition fields")
        first, last = original["first"], original["last"]
        require(same_json([section["index"], section["first"], section["last"]],
                [original["index"], first, last]) and first == previous + 1, "Shifted partition")
        previous = last
        width = last - first + 1
        packed = pinned(scope_dir / original["file"], original["sha256"])
        stored = base64.b64decode(section["compressed_scope_bitmap_b64"], validate=True)
        require(stored == packed and section["scope_file_sha256"] == original["sha256"], "Changed scope bytes")
        raw = zlib.decompress(packed)
        require(len(raw) == (width + 7) // 8
                and digest(raw) == original["bitmap_sha256"] == section["bitmap_sha256"], "Changed eligibility")
        eligible = int.from_bytes(raw, "little")
        subset = sorted(n for n in all_rows if first <= n <= last)
        require(same_json(section["historical_rows"], [all_rows[n] for n in subset]), "Partial or changed historical bindings")
        witnessed = 0
        for n in subset:
            row = all_rows[n]
            bit = 1 << (n - first)
            require(row["eligible"] is bool(eligible & bit) and row["eligibility_bitmap_sha256"] == digest(raw)
                    and row["occurrence_id"] == occurrence_id(manifest_sha256=SOURCE_SHA, member="merged-kg_edges.tsv",
                       member_sha256=MEMBER_SHA, row_number=n, row_sha256=row["row_sha256"]),
                    "Different eligibility or historical occurrence identity")
            witnessed |= bit
            seen.add(n)
        counts = masks(eligible, witnessed, width)
        require(same_json(counts, section["counts"]) and counts[LABELS[0]] + counts[LABELS[1]] == original["eligible"]
                and counts[LABELS[2]] == original["excluded"], "Different partition totals")
        for key, count in counts.items():
            result[key] += count
    require(same_json(index["covered_occurrences"], previous) and sum(result.values()) == previous and same_json(index["counts"], result),
            "Incorrect index extent or totals")
    if phase == "full":
        require(len(seen) == 600 and previous == scope["occurrences"] and len(parts) == 882,
                "Incomplete historical or release coverage")
    return {"phase": phase, "partitions": len(parts), "release_occurrences": previous,
            "historical_rows_all_scopes": len(seen), "counts": result, "limits": BOUNDARY}


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate manifest field")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("index", "scope", "history", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    capsule = args.index.read_bytes()
    index = json.loads(gzip.decompress(capsule), object_pairs_hook=unique_fields)
    source = json.loads(pinned(args.scope / "selected-scope-manifest.json", SCOPE_PIN))
    history = json.loads(pinned(args.history, HISTORY_PIN))
    summary = examine(index, source, history, args.scope, args.phase)
    summary.update(index_sha256=digest(capsule), scope_manifest_sha256=SCOPE_PIN, historical_source_sha256=HISTORY_PIN)
    data = encoded(summary)
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Persisted verification receipt differs")
    print(digest(data))


if __name__ == "__main__":
    main()
