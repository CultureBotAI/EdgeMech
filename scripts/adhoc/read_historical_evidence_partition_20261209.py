"""Look up one frozen #224 ordinal or find bounded no-evidence candidates, 2026-12-09.

Standalone, read-only, standard-library CLI. Requires the expected capsule digest.
Optional current reservations/completions are skipped for this search only.
"""

import argparse
import base64
import bisect
import gzip
import hashlib
import json
import zlib
from pathlib import Path

WITH = "eligible_with_verified_pre_cutoff_assessment"
WITHOUT = "eligible_without_such_evidence_in_these_inventories"
EXCLUDED = "excluded_ontology"
STATUSES = (WITH, WITHOUT, EXCLUDED)
LIMITS = {
    "archive_coverage_exhaustive": False,
    "formal_queue_A_B_assigned": False,
    "post_cutoff_completions_in_historical_set": False,
    "scientific_review_credit_added": 0,
}


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def is_set(bits, offset):
    return bool(bits[offset // 8] & (1 << (offset % 8)))


def partition_lookup(part):
    bits = zlib.decompress(base64.b64decode(part["compressed_scope_bitmap_b64"], validate=True))
    require(sha(bits) == part["bitmap_sha256"], "Stored eligibility bitmap differs")
    return bits, {r["ordinal"]: r for r in part["historical_rows"]}


def state(n, part, bits, witnesses):
    if not is_set(bits, n - part["first"]):
        return EXCLUDED
    return WITH if n in witnesses else WITHOUT


def lookup(index, n):
    parts = index["partitions"]
    require(1 <= n <= index["covered_occurrences"], "Ordinal outside the indexed extent")
    part = parts[bisect.bisect_left([p["last"] for p in parts], n)]
    bits, witnesses = partition_lookup(part)
    return {"ordinal": n, "status": state(n, part, bits, witnesses), "historical_witness": witnesses.get(n)}


def search(index, after, limit, skip):
    require(0 <= after <= index["covered_occurrences"] and 1 <= limit <= 1000, "Invalid search bounds")
    require(all(1 <= n <= index["covered_occurrences"] for n in skip), "Skipped ordinal outside index")
    found = []
    for part in index["partitions"]:
        if part["last"] <= after or part["counts"][WITHOUT] == 0:
            continue
        bits, witnesses = partition_lookup(part)
        for n in range(max(part["first"], after + 1), part["last"] + 1):
            if n not in skip and state(n, part, bits, witnesses) == WITHOUT:
                found.append(n)
                if len(found) == limit:
                    return found
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    point = actions.add_parser("lookup")
    point.add_argument("--ordinal", type=int, required=True)
    scan = actions.add_parser("search")
    scan.add_argument("--after", type=int, required=True)
    scan.add_argument("--limit", type=int, required=True)
    scan.add_argument("--skip-file", type=Path, help="Optional current completions/reservations, one ordinal per line")
    for reader in (point, scan):
        reader.add_argument("--index", type=Path, required=True)
        reader.add_argument("--index-sha256", required=True)
    args = parser.parse_args()
    data = args.index.read_bytes()
    require(sha(data) == args.index_sha256, "Capsule digest differs")
    index = json.loads(gzip.decompress(data))
    require(index["format"] == "edgemech-precutoff-evidence-partition/v1"
            and index["phase"] in {"canary", "full"} and index["limits"] == LIMITS,
            "Different historical evidence authority")
    if args.action == "lookup":
        answer = lookup(index, args.ordinal)
    else:
        skip_data = b"" if args.skip_file is None else args.skip_file.read_bytes()
        skip = {int(n) for n in skip_data.splitlines() if n.strip()}
        answer = {"ordinals": search(index, args.after, args.limit, skip), "status": WITHOUT,
                  "skip_file_sha256": sha(skip_data) if args.skip_file is not None else None}
    print(json.dumps({"index_sha256": args.index_sha256, "phase": index["phase"],
                      "covered_occurrences": index["covered_occurrences"], "limits": index["limits"], **answer},
                     sort_keys=True))


if __name__ == "__main__":
    main()
