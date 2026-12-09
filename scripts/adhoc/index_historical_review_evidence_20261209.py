"""Build or query the private all-ordinal four-inventory evidence partition for #224, 2026-12-09.

Inputs: authenticated #315 scope bitmaps and #382's pre-cutoff occurrence bindings.
Output: deterministic portable compressed JSON, or bounded lookup and search results.
"""

import argparse
import base64
import bisect
import gzip
import io
import json
import zlib
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from read_historical_evidence_partition_20261209 import (
    EXCLUDED,
    LIMITS,
    STATUSES,
    WITH,
    WITHOUT,
    is_set,
)
from verify_historical_quote_release_20261209 import MEMBER_SHA, SOURCE_SHA, pinned, require

SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
HISTORY = "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9"
CUTOFF = "2026-11-20T05:26:45Z"


def pack(value):
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0, compresslevel=6) as stream:
        stream.write(encoded(value))
    return buffer.getvalue()


def scope_bits(part, compressed):
    require(digest(compressed) == part["sha256"], "Changed compressed eligibility bitmap")
    bits = zlib.decompress(compressed)
    size = part["last"] - part["first"] + 1
    require(size > 0 and len(bits) == (size + 7) // 8 and digest(bits) == part["bitmap_sha256"],
            "Changed bitmap identity or length")
    packed = int.from_bytes(bits, "little")
    require(packed >> size == 0 and packed.bit_count() == part["eligible"]
            and part["eligible"] + part["excluded"] == size, "Wrong eligible count or padding")
    return bits


def partition(part, compressed, rows):
    bits = scope_bits(part, compressed)
    for row in rows:
        n = row["ordinal"]
        require(part["first"] <= n <= part["last"] and row["eligibility_bitmap_sha256"] == part["bitmap_sha256"]
                and row["eligible"] is is_set(bits, n - part["first"]), "Historical row disagrees with scope")
    with_history = sum(r["eligible"] for r in rows)
    return {
        "index": part["index"], "first": part["first"], "last": part["last"],
        "bitmap_sha256": part["bitmap_sha256"], "scope_file_sha256": part["sha256"],
        "compressed_scope_bitmap_b64": base64.b64encode(compressed).decode("ascii"),
        "historical_rows": rows,
        "counts": {WITH: with_history, WITHOUT: part["eligible"] - with_history, EXCLUDED: part["excluded"]},
    }


def build(scope_dir, history_path, phase):
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    history = json.loads(pinned(history_path, HISTORY))
    rows = history["rows"]
    ordinals = [r["ordinal"] for r in rows]
    require(ordinals == sorted(set(ordinals)) and len(rows) == len({r["occurrence_id"] for r in rows}) == 600
            and sum(r["eligible"] for r in rows) == 475, "Incomplete or duplicate historical bindings")
    require(history["historical_attestation"]["cutoff"] == CUTOFF and history["december_selected_scope_sha256"] == SCOPE
            and history["source_manifest_sha256"] == scope["release_manifest_sha256"] == SOURCE_SHA
            and history["member_sha256"] == scope["edge_member_sha256"] == MEMBER_SHA
            and history["phase"] == scope["phase"] == "full", "Different historical universe")
    parts = scope["partitions"] if phase == "full" else scope["partitions"][:1]
    roster = []
    prior_end = 0
    for i, source in enumerate(parts):
        require(source["index"] == i and source["first"] == prior_end + 1, "Gap or overlap in original scope")
        first = bisect.bisect_left(ordinals, source["first"])
        last = bisect.bisect_right(ordinals, source["last"])
        roster.append(partition(source, (scope_dir / source["file"]).read_bytes(), rows[first:last]))
        prior_end = source["last"]
    totals = {name: sum(p["counts"][name] for p in roster) for name in STATUSES}
    require(sum(totals.values()) == prior_end, "Incomplete selected range")
    if phase == "full":
        require(prior_end == scope["occurrences"] and totals[WITH] == 475
                and len(rows) == sum(len(p["historical_rows"]) for p in roster)
                and totals[WITH] + totals[WITHOUT] == scope["eligible"]
                and totals[EXCLUDED] == scope["excluded"], "Exhaustive partition differs from original receipts")
    return {
        "format": "edgemech-precutoff-evidence-partition/v1", "phase": phase, "cutoff": CUTOFF,
        "release_manifest_sha256": SOURCE_SHA, "edge_member_sha256": MEMBER_SHA, "scope_sha256": SCOPE,
        "historical_evidence_sha256": HISTORY, "source_groups": history["groups"], "limits": LIMITS,
        "counts": totals, "covered_occurrences": prior_end, "partitions": roster,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build",))
    for key in ("scope", "history", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    data = pack(build(args.scope, args.history, args.phase))
    save_once(args.output, data)
    require(data == args.output.read_bytes(), "Persisted evidence index differs")
    print(digest(data))


if __name__ == "__main__":
    main()
