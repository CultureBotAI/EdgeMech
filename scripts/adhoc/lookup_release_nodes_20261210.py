"""Find every exact node-ID row in a manifest-bound KGX release, December 10, 2026.

Input: extracted release directory, independently selected manifest SHA and endpoint IDs.
Output: private JSON with the original row text, physical locator and multiplicity for each ID.
Used for the September endpoint evidence missing from the Task 18 deposit reviews (#541).
"""

import argparse
import hashlib
import json
import stat
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once

MEMBER = "merged-kg_nodes.tsv"


def lookup(release, manifest_sha256, identifiers):
    requested = dict.fromkeys(identifiers)
    if not requested or any(not key or any(c.isspace() for c in key) for key in requested):
        raise ValueError("Supply nonempty node identifiers without whitespace")
    manifest_bytes = (release / "manifest.json").read_bytes()
    if digest(manifest_bytes) != manifest_sha256:
        raise ValueError("Release manifest digest differs")
    expected = json.loads(manifest_bytes)["members"][MEMBER]
    wanted = {key.encode(): key for key in requested}
    hits = {key: [] for key in requested}
    hasher = hashlib.sha256()
    rows = 0
    with (release / MEMBER).open("rb") as member:
        header = member.readline()
        columns = header.decode().rstrip("\r\n").split("\t")
        if columns[0] != "id" or len(set(columns)) != len(columns) or "category" not in columns:
            raise ValueError("Unexpected KGX node header")
        offset = len(header)
        hasher.update(header)
        for rows, raw in enumerate(member, start=1):
            hasher.update(raw)
            key = wanted.get(raw.partition(b"\t")[0])
            if key is not None:
                text = raw.decode()
                fields = text.rstrip("\r\n").split("\t")
                if len(fields) != len(columns):
                    raise ValueError(f"Selected row {rows} differs from the KGX header")
                hits[key].append({
                    "physical_line": rows + 1, "byte_offset": offset, "byte_length": len(raw),
                    "row_sha256": digest(raw), "row_text": text, "fields": dict(zip(columns, fields)),
                })
            offset += len(raw)
    if (hasher.hexdigest(), offset, rows) != (expected["sha256"], expected["bytes"], expected["rows"]):
        raise ValueError("Full node member digest, byte count or row count differs from manifest")
    return {
        "format": "edgemech-release-node-lookup/v1", "manifest_sha256": manifest_sha256,
        "member": MEMBER, "member_sha256": hasher.hexdigest(), "member_bytes": offset,
        "member_data_rows": rows, "matches_by_id": hits,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--id", action="append", dest="identifiers", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = lookup(args.release, args.manifest_sha256, args.identifiers)
    payload = encoded(report)
    save_once(args.out, payload)
    mode = args.out.lstat().st_mode
    if not stat.S_ISREG(mode) or mode & 0o077 or args.out.read_bytes() != payload:
        raise ValueError("Private persisted result differs in type, permissions or content")
    print(digest(payload), len(report["matches_by_id"]), args.out)


if __name__ == "__main__":
    main()
