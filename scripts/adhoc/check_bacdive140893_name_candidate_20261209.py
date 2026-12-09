"""Build or verify the isolated one-row name correction for #318 (2026-12-09).

Read the pinned release and tracked correction spec. Write only a new private candidate file.
"""

import argparse
import hashlib
import json
from pathlib import Path

from prepare_bacdive_citation_20261208 import save_once
from trace_kacc16954_designations_20261209 import BACDIVE_NODE, MANIFEST_SHA

SPEC = Path(__file__).resolve().parents[2] / "docs/reviews/bacdive-140893-node-name-candidate.json"


def checked_candidate(original, columns, spec):
    if hashlib.sha256(original).hexdigest() != spec["source_row_sha256_including_lf"]:
        raise ValueError("Unexpected source row bytes")
    parts = original.split(b"\t")
    if len(parts) != len(columns) or parts[columns.index("id")] != BACDIVE_NODE:
        raise ValueError("Unexpected source node identity or field count")
    name = columns.index("name")
    if parts[name] != spec["old_value"].encode() or spec["field"] != "name":
        raise ValueError("Unexpected source name")
    parts[name] = spec["candidate_value"].encode()
    candidate = b"\t".join(parts)
    if hashlib.sha256(candidate).hexdigest() != spec["candidate_row_sha256_including_lf"]:
        raise ValueError("Unexpected candidate row bytes")
    return candidate


def persist_or_verify(mode, output, expected):
    if mode == "write":
        save_once(output, expected)
    if output.is_symlink() or not output.is_file():
        raise ValueError("Expected a regular private candidate file")
    actual = output.read_bytes()
    if actual != expected:
        raise ValueError("Persisted candidate differs from the reconstructed name-only change")
    return actual


def make_or_check(mode, directory, output):
    directory = directory.resolve()
    output = output.parent.resolve() / output.name
    if output.is_relative_to(directory):
        raise ValueError("Choose a private candidate path outside the release directory")
    spec = json.loads(SPEC.read_bytes())
    manifest = (directory / "manifest.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA or spec["manifest_sha256"] != MANIFEST_SHA:
        raise ValueError("Unexpected release manifest")
    if spec["id"].encode() != BACDIVE_NODE or spec["member"] != "merged-kg_nodes.tsv":
        raise ValueError("Unexpected candidate target")
    members = json.loads(manifest)["members"]
    member = directory / spec["member"]
    with member.open("rb") as stream:
        header = next(stream)
        cols = header.rstrip(b"\r\n").decode().split("\t")
        sha = hashlib.sha256(header)
        old = None
        for ordinal, line in enumerate(stream, 1):
            sha.update(line)
            if ordinal == spec["ordinal"]:
                old = line
        if sha.hexdigest() != members[member.name]["sha256"] or ordinal != members[member.name]["rows"]:
            raise ValueError("Unexpected node release member")
    if old is None:
        raise ValueError("Missing target row")
    expected = checked_candidate(old, cols, spec)
    edges = "merged-kg_edges.tsv"
    with (directory / edges).open("rb") as source:
        edge_sha = hashlib.file_digest(source, "sha256").hexdigest()
    if edge_sha != members[edges]["sha256"]:
        raise ValueError("Unexpected edge release member")
    actual = persist_or_verify(mode, output, expected)
    return {
        "status": spec["status"], "ordinal": spec["ordinal"], "id": spec["id"],
        "manifest_sha256": MANIFEST_SHA, "node_member_sha256": sha.hexdigest(),
        "edge_member_sha256": edge_sha, "source_row_sha256": hashlib.sha256(old).hexdigest(),
        "persisted_candidate_row_sha256": hashlib.sha256(actual).hexdigest(),
        "field_count": len(cols), "differing_fields": [
            key for key, a, b in zip(cols, old.split(b"\t"), actual.split(b"\t"), strict=True)
            if a != b
        ],
        "scientific_review_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "verify"])
    parser.add_argument("release", type=Path)
    parser.add_argument("private_candidate", type=Path)
    args = parser.parse_args()
    print(json.dumps(make_or_check(args.mode, args.release, args.private_candidate),
                     indent=2, sort_keys=True))
