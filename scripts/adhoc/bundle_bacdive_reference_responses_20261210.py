"""Package verified DSMZ citation responses for one private library transfer, 2026-12-10.

Input is the pinned local query register plus its recorded request and response files.
The archive contains only original queries, responses and their source receipts.
"""

import argparse
import gzip
import io
import json
import tarfile
from pathlib import Path

from bacdive_private_report_20261210 import publish
from resolve_current_bacdive_reference_ids_20261210 import (
    COHORT,
    ENDPOINT,
    query_bytes,
    reopen,
    sha,
)


def build(root, lookup, expected_digest, pilot_archive=None):
    raw = lookup.read_bytes()
    if sha(raw) != expected_digest:
        raise ValueError("Unexpected lookup digest")
    register = json.loads(raw)
    if register["endpoint"] != ENDPOINT or register["cohort_sha256"] != COHORT:
        raise ValueError("Unexpected source register")
    parts = register["parts"]
    ids = [n for part in parts for n in part["ids"]]
    if len(ids) != len(set(ids)) or set(ids) != set(register["references"]):
        raise ValueError("Repeated or missing source reference")
    if parts[0]["ids"] != ["28677"] or len(ids) != (3527 if pilot_archive else 1):
        raise ValueError("Expected registered control or complete cohort")
    members = {}
    for part in parts:
        query = query_bytes(part["ids"])
        receipt, _ = reopen(root / "responses", query, part["ids"])
        if receipt != part:
            raise ValueError("Stored source receipt differs from register")
        prefix = "responses/" + part["request_sha256"] + "/"
        members[prefix + "request.rq"] = query
        members[prefix + "response.srj"] = (root / (prefix + "response.srj")).read_bytes()
        if sha(members[prefix + "response.srj"]) != part["response_sha256"]:
            raise ValueError("Source response changed during packaging")
        receipt_bytes = (root / (prefix + "receipt.json")).read_bytes()
        if json.loads(receipt_bytes) != receipt:
            raise ValueError("Receipt changed during packaging")
        members[prefix + "receipt.json"] = receipt_bytes
    if pilot_archive:
        with tarfile.open(pilot_archive, mode="r:gz") as pilot:
            first = "responses/" + parts[0]["request_sha256"] + "/"
            expected = [n for n in members if n.startswith(first)]
            if pilot.getnames() != expected or any(pilot.extractfile(n).read() != members[n] for n in expected):
                raise ValueError("Pilot archive differs from the first complete-source member")
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(content), 0o600
            archive.addfile(info, io.BytesIO(content))
    return gzip.compress(output.getvalue(), mtime=0), members


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("cache", "lookup", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--lookup-sha256", required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    blob, members = build(args.cache, args.lookup, args.lookup_sha256, args.verified_pilot)
    publish(args.out, blob)
    with tarfile.open(args.out, mode="r:gz") as archive:
        if archive.getnames() != list(members) or any(
            archive.extractfile(n).read() != content for n, content in members.items()
        ):
            raise ValueError("Saved archive differs from enrolled sources")
    print(sha(args.out.read_bytes()), len(members), len(blob))


if __name__ == "__main__":
    main()
