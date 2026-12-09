"""Look up one saved BacDive cell-shape observation from #345 with #406 build provenance.

2026-12-09. Inputs are the published full inventory, its summary and the full September
build receipt. Output is one private evidence packet. No assessment categories are assigned.
"""

import argparse
import hashlib
import io
import json
import os
import stat
import tempfile
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

SUMMARY = "b9178a0aab0164714b4b8a007f2218189bd42fff693e9cffbb402162f6fb07e7"
ROWS = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
BUILD = "e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff"
MEMBER = "merged-kg_edges.tsv"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def save_once(path, data):
    """Publish a complete private file; an identical existing receipt can be reopened."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
        try:
            os.link(handle.name, path)
        except FileExistsError:
            pass
    # Check mode and content on the same opened file, including on idempotent replay.
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Cannot open a regular private output") from exc
    try:
        mode = os.fstat(fd).st_mode
        require(stat.S_ISREG(mode) and not mode & 0o077, "Output must be a private regular file")
        with os.fdopen(fd, "rb", closefd=False) as saved:
            require(saved.read() == data, "Output bytes differ")
    finally:
        os.close(fd)


def checked(path, pin):
    data = path.read_bytes()
    require(digest(data) == pin, f"Digest mismatch for {path.name}")
    return data


def context(summary, build):
    final = build["admitted_bacdive_members"]
    require(
        summary["ordinal"] is None
        and build["phase"] == "full"
        and build["full_retained_member_pairs_rehashed"] is True
        and build["scientific_before_after_maps_equal"] is True
        and summary["raw_sha256"] == build["raw_file"]["sha256"]
        and summary["release_manifest_sha256"] == build["release_manifest_sha256"]
        and summary["producer_finalization_sha256"] == final["source_finalization.json"]["sha256"]
        and summary["occurrence_jsonl_sha256"] == ROWS,
        "Inventory and September source receipt do not identify the same full production inputs",
    )
    return {
        "inventory_summary_sha256": SUMMARY,
        "inventory_jsonl_sha256": ROWS,
        "build_receipt_sha256": BUILD,
        "release_manifest_sha256": build["release_manifest_sha256"],
        "release_edge_member_sha256": build["release_members"][MEMBER]["sha256"],
        "selected_scope_manifest_sha256": summary["scope_sha256"],
        "producer_finalization_sha256": summary["producer_finalization_sha256"],
        "producer_edge_member_sha256": final["edges.tsv"]["sha256"],
        "raw_sha256": summary["raw_sha256"],
        "metpo_sheet_sha256": summary["metpo_sheet_sha256"],
        "catalog_sha256": summary["catalog_sha256"],
        "catalog_verifier_sha256": summary["catalog_verifier_sha256"],
        "historical_raw_guard_before_sha256": build["archived_inputs"][
            "attempt-5cenu5jq/raw-before.json"
        ]["sha256"],
        "historical_raw_guard_after_sha256": build["archived_inputs"][
            "attempt-5cenu5jq/raw-after.json"
        ]["sha256"],
        "raw_guard_sidecar_digests_embedded_in_transform_receipt": build[
            "raw_guard_sidecar_digests_embedded_in_transform_receipt"
        ],
        "operating_system_file_open_event_attested": build[
            "operating_system_file_open_event_attested"
        ],
    }


def offsets(data, count):
    """Index offsets into the authenticated bytes. Keep no parsed copy of individual records."""
    previous = 0
    result = {}
    start = 0
    for line in io.BytesIO(data):
        row = json.loads(line)
        n = row["row_number"]
        require(type(n) is int and n > previous, "Repeated, invalid or unordered original ordinal")
        end = start + len(line)
        result[n] = (start, end)
        previous, start = n, end
    require(len(result) == count, "Different eligible field inventory cardinality")
    return result


class ShapeEvidence:
    """Authenticate a full inventory once, then return independent views of its original rows."""

    def __init__(self, inventory, build_receipt):
        summary = json.loads(checked(inventory / "summary.json", SUMMARY))
        build = json.loads(checked(build_receipt, BUILD))
        self._context = encoded(context(summary, build))
        self._data = checked(inventory / "occurrences.jsonl", ROWS)
        self._offsets = offsets(self._data, summary["eligible"])

    def lookup(self, ordinal, expected_occurrence_id=None):
        if type(ordinal) is not int or ordinal <= 0:
            raise ValueError("Expected a positive one-based release ordinal")
        if ordinal not in self._offsets:
            raise ValueError("Release ordinal outside the frozen eligible cell-shape inventory")
        start, end = self._offsets[ordinal]
        line = self._data[start:end]
        row = json.loads(line)
        proof = json.loads(self._context)
        actual_id = occurrence_id(
            manifest_sha256=proof["release_manifest_sha256"],
            member=MEMBER,
            member_sha256=proof["release_edge_member_sha256"],
            row_number=ordinal,
            row_sha256=row["row_sha256"],
        )
        require(
            row["occurrence_id"] == actual_id
            and (expected_occurrence_id is None or expected_occurrence_id == actual_id),
            "Different original release occurrence",
        )
        return {
            "schema": "edgemech-bacdive-shape-field-lookup/v1",
            "source_context": proof,
            "inventory_row_sha256": digest(line),
            "inventory_row": row,
            "extent": "saved_eligible_field_evidence_with_generating_file_provenance",
            "field_evidence_source": "original_hash_bound_inventory",
            "scientific_review_credit": 0,
            "calibration_credit": 0,
            "production_credit": 0,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inventory", type=Path, required=True, help="Full #345 inventory directory"
    )
    parser.add_argument(
        "--build-receipt", type=Path, required=True, help="Full #406 whole-file.json"
    )
    parser.add_argument("--ordinal", type=int, required=True)
    parser.add_argument("--expected-occurrence-id")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inventory = ShapeEvidence(args.inventory, args.build_receipt)
    data = encoded(inventory.lookup(args.ordinal, args.expected_occurrence_id))
    save_once(args.output, data)
    print(digest(data))


if __name__ == "__main__":
    main()
