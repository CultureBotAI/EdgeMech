"""Count eligible generic MetaTraits cell-shape headers for EdgeMech #333, 2026-12-09.

Read the frozen graph member and eligibility bitmaps and save one aggregate triage receipt.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once

SCOPE_SHA = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
COLUMN_VALUES = {
    "primary_knowledge_source": b"infores:metatraits",
    "predicate": b"biolink:has_phenotype",
    "object": b"METPO:1000666",
}


def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    return data


def measure(release, scope_dir, partition):
    scope = json.loads(checked(scope_dir / "selected-scope-manifest.json", SCOPE_SHA))
    manifest = json.loads(checked(release / "manifest.json", scope["release_manifest_sha256"]))
    member = "merged-kg_edges.tsv"
    binding = manifest["members"][member]
    if binding["sha256"] != scope["edge_member_sha256"] or binding["rows"] != scope["occurrences"]:
        raise ValueError("Scope and release disagree")
    if partition is not None and not 0 <= partition < len(scope["partitions"]):
        raise ValueError("Unknown partition")
    counts = Counter(eligible=0, excluded=0, generic_shape=0, literal_zero=0, other_percentage=0)
    release_digest = hashlib.sha256()
    ordinal = 0
    selected_case_is_zero = False
    with (release / member).open("rb") as stream:
        header = stream.readline()
        release_digest.update(header)
        fields = header.rstrip(b"\r\n").decode().split("\t")
        filters = [(fields.index(k), value) for k, value in COLUMN_VALUES.items()]
        percentage = fields.index("has_percentage")
        for part in scope["partitions"]:
            selected = partition is None or part["index"] == partition
            if part["first"] != ordinal + 1:
                raise ValueError("Unexpected partition boundary")
            if selected:
                mask = zlib.decompress(checked(scope_dir / part["file"], part["sha256"]))
                size = part["last"] - part["first"] + 1
                if (digest(mask) != part["bitmap_sha256"] or len(mask) != (size + 7) // 8
                        or sum(byte.bit_count() for byte in mask) != part["eligible"]):
                    raise ValueError("Unexpected eligibility mask")
                counts.update(eligible=part["eligible"], excluded=part["excluded"])
            for ordinal in range(part["first"], part["last"] + 1):
                row = stream.readline()
                release_digest.update(row)
                if not selected or COLUMN_VALUES["object"] not in row:
                    continue
                offset = ordinal - part["first"]
                if not mask[offset // 8] & (1 << (offset % 8)):
                    continue
                cells = row.rstrip(b"\r\n").split(b"\t")
                if len(cells) != len(fields):
                    raise ValueError("Column count differs")
                if all(cells[pos] == expected for pos, expected in filters):
                    is_zero = cells[percentage] == b"0.0"
                    counts["generic_shape"] += 1
                    counts["literal_zero" if is_zero else "other_percentage"] += 1
                    if ordinal == 649340:
                        selected_case_is_zero = is_zero
        if stream.read(1) or ordinal != binding["rows"] or release_digest.hexdigest() != binding["sha256"]:
            raise ValueError("Frozen release member differs")
    return {
        "scope_sha256": SCOPE_SHA, "member_sha256": binding["sha256"], "partition": partition,
        "source": COLUMN_VALUES["primary_knowledge_source"].decode(),
        "predicate": COLUMN_VALUES["predicate"].decode(), "object": COLUMN_VALUES["object"].decode(),
        "percentage_literal": "0.0", "counts": dict(counts),
        "contains_issue_333_zero_row": selected_case_is_zero, "scientific_review_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("release", "scope", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--partition", type=int)
    args = parser.parse_args()
    data = encoded(measure(args.release, args.scope, args.partition))
    save_once(args.output, data)
    checked(args.output, digest(data))
    print(digest(data))
