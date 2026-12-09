"""Queue BacDive citation preparation after the verified PR #295 pilot, 2026-12-08.

Inputs are the frozen checkout and the accepted 25-case batch readback. Output is
private JSONL with original occurrence rows. Metadata cases come first, with an
explicit BacDive endpoint preferred within each group. No scientific verdicts are added.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from bacdive_citation_cases_20261208 import (
    FIRST,
    FRESH,
    MANIFEST,
    STRAIN_ID,
    pinned_rows,
    select_cases,
)
from bacdive_citation_json_20261208 import load_artifact_json
from prepare_bacdive_citation_20261208 import RAW_SHA, save_once

# Hash the accepted revision's sorted occurrence-to-sidecar map, excluding replay timing.
ACCEPTED_SIDECARS_SHA256 = "021edf8e1cef7f16328a28d066c86562087ae15b8f6daf35205fad480d99305c"


def checked_sidecars(receipt, expected_ids):
    counts = {"checked": 25, "new_in_phase": 24, "queued": 25, "production_credit": 0}
    if receipt.get("phase") != "batch" or any(
        type(receipt.get(k)) is not int or receipt[k] != n for k, n in counts.items()
    ):
        raise ValueError("Expected a completed 25-case batch readback with zero production credit")
    if receipt.get("raw_sha256") != RAW_SHA or receipt.get("manifest_sha256") != MANIFEST[3]:
        raise ValueError("Readback differs from the pinned BacDive or sample manifest digest")
    dispositions = receipt.get("dispositions")
    if dispositions != {"agreeing_field": 23, "record_only": 2} or any(
        type(n) is not int for n in dispositions.values()
    ):
        raise ValueError("Unexpected disposition counts for the accepted batch")
    hashes = receipt.get("sidecar_sha256")
    if not isinstance(hashes, dict) or set(hashes) != expected_ids:
        raise ValueError("Readback sidecars differ from the frozen selected occurrence IDs")
    if any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes.values()):
        raise ValueError("Invalid sidecar SHA-256")
    if len(set(hashes.values())) != len(hashes):
        raise ValueError("Distinct selected occurrences require distinct sidecar digests")
    mapping_digest = hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if mapping_digest != ACCEPTED_SIDECARS_SHA256:
        raise ValueError("Sidecar digests differ from the accepted revision")
    return mapping_digest


def order_key(row):
    metadata = row["predicate"] == "biolink:close_match" or (
        row["predicate"] == "biolink:subclass_of" and row["object"].startswith(("NCBITaxon:", "lpsn:"))
    )
    direct = any(STRAIN_ID.fullmatch(row[role]) for role in ("subject", "object"))
    return not metadata, not direct, row["sample_hash"], row["occurrence_id"]


def publish_queue(root, receipt, output):
    selection = select_cases(root)
    prepared = {r["occurrence_id"] for r in [selection["canary"], *selection["batch"]]}
    accepted_digest = checked_sidecars(receipt, prepared)
    historical = {r["occurrence_id"] for pin in (FIRST, FRESH) for r in pinned_rows(root, pin)}
    exclude = historical | prepared
    pending = [r for r in pinned_rows(root, MANIFEST) if r["origin_transform"] == "bacdive/edges.tsv"
               and r["occurrence_id"] not in exclude]
    if len(pending) != 623:
        raise ValueError("Unexpected remaining BacDive-origin count")
    records = ({"occurrence": r, "preparation_status": "preparation_pending",
                "scientific_review_status": "scientific_review_queued",
                "manifest_sha256": MANIFEST[3], "prepared_batch_sidecars_sha256": accepted_digest}
               for r in sorted(pending, key=order_key))
    data = "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in records).encode()
    save_once(output, data)
    return {"queued": len(pending), "queue_sha256": hashlib.sha256(data).hexdigest(),
            "prepared_batch_sidecars_sha256": accepted_digest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--readback", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(publish_queue(args.repo_root, load_artifact_json(args.readback.read_bytes()), args.output),
                     sort_keys=True))
