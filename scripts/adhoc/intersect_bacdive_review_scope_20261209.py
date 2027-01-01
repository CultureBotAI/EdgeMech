"""Intersect frozen BacDive locator coverage with the user's review population, 2026-12-09.

Inputs are the certified scope bitmaps, four-column locator bridge, SQLite DOI catalogue
and accepted gross join receipt. Output is a private aggregate-only coverage receipt.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import zlib
from collections import Counter
from contextlib import closing
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
SCOPE_REPLAY = "3ee8ffc808f8fb08f31943bf59bc5af6244d95ecd6415d5baf6828d3a7108028"
BRIDGE = "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b"
CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
GROSS_JOIN = "5ebb6393f42c54f28c081da8b6b7763a9b9cdfc901eba51f52b0376c77c5420f"
LOCATOR_ROLES = ("publications", "subject", "object")
DOI_ROLES = ("record_doi", "reference_doi", "bibliography_doi", "text_candidate")
EXPLICIT, RAW = 1, 2
DOI_BITS = {name: 1 << (i + 2) for i, name in enumerate(DOI_ROLES)}


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    return data


def eligibility(directory, selected):
    manifest = json.loads(checked(directory / "selected-scope-manifest.json", SCOPE))
    proof = json.loads(checked(directory / "verification-receipt.json", SCOPE_REPLAY))
    if not proof["compared_every_ordinal_to_source"] or proof["selected_manifest_sha256"] != SCOPE:
        raise ValueError("Unaccepted mask replay")
    parts = manifest["partitions"]
    if not parts or (selected is None and parts[0]["first"] != 1):
        raise ValueError("Expected nonempty, one-based release scope")
    if selected is not None:
        if not 0 <= selected < len(parts):
            raise ValueError("Invalid zero-based partition")
        parts = [parts[selected]]
    first, last = parts[0]["first"], parts[-1]["last"]
    if first < 1 or last < first:
        raise ValueError("Invalid scope bounds")
    mask = np.zeros(last - first + 1, dtype=np.bool_)
    next_row = first
    for part in parts:
        if part["first"] != next_row or part["last"] < next_row:
            raise ValueError("Noncontiguous scope partition")
        raw = zlib.decompress(checked(directory / part["file"], part["sha256"]))
        if hashlib.sha256(raw).hexdigest() != part["bitmap_sha256"]:
            raise ValueError("Decoded bitmap digest mismatch")
        bits = np.unpackbits(np.frombuffer(raw, dtype=np.uint8), bitorder="little")
        size = part["last"] - part["first"] + 1
        if len(raw) != (size + 7) // 8 or bits[size:].any() or int(bits.sum()) != part["eligible"]:
            raise ValueError("Invalid eligibility bitmap extent, padding or count")
        mask[next_row - first : part["last"] - first + 1] = bits[:size]
        next_row = part["last"] + 1
    return mask, first, last, manifest


def raw_flags(catalog):
    # Query the exact frozen bytes; external SQLite journals do not participate.
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(catalog, CATALOG))
        db.execute("PRAGMA query_only=ON")
        flags = ", ".join(
            f"max(CASE WHEN d.role='{role}' THEN {bit} ELSE 0 END)"
            for role, bit in DOI_BITS.items()
        )
        rows = db.execute(
            "SELECT r.bacdive_id, " + flags + " FROM records r LEFT JOIN doi_occurrences d "
            "ON r.record_index=d.record_index GROUP BY r.bacdive_id ORDER BY r.bacdive_id"
        ).fetchall()
    if not rows or any(type(row[0]) is not int for row in rows):
        raise ValueError("Expected integer IDs in a nonempty catalogue")
    ids = np.asarray([r[0] for r in rows], dtype=np.int64)
    if np.any(ids[1:] <= ids[:-1]):
        raise ValueError("Expected strictly increasing catalogue IDs")
    values = np.asarray([EXPLICIT | RAW | sum(r[1:]) for r in rows], dtype=np.uint8)
    return ids, values


def classify_batch(ordinals, strains, roles, first, mask, flags, ids, catalogue, tokens):
    if not ids.size or len(catalogue) != ids.size:
        raise ValueError("Invalid catalogue lookup")
    if ordinals.dtype.kind not in "iu" or strains.dtype.kind not in "iu":
        raise ValueError("Expected integer locator IDs and ordinals")
    if np.any(ordinals < first) or np.any(ordinals >= first + len(mask)):
        raise ValueError("Locator ordinal outside the selected scope")
    matches = {role: roles == role for role in LOCATOR_ROLES}
    if not np.logical_or.reduce(list(matches.values())).all():
        raise ValueError("Unknown locator role")
    offsets = ordinals - first
    found_at = np.searchsorted(ids, strains)
    present = (found_at < ids.size) & (ids[np.minimum(found_at, ids.size - 1)] == strains)
    record_flags = np.full(len(offsets), EXPLICIT, dtype=np.uint8)
    record_flags[present] = catalogue[found_at[present]]
    # A source ordinal has one occurrence ID in the accepted full join. OR retains all
    # matching IDs/roles without double-counting repeated locators on one occurrence.
    np.bitwise_or.at(flags, offsets, record_flags)
    selected = mask[offsets]
    for role, match in matches.items():
        tokens["eligible"][role] += int(np.count_nonzero(match & selected))
        tokens["excluded"][role] += int(np.count_nonzero(match & ~selected))


def coverage(values):
    fields = {
        "any_explicit_locator": EXPLICIT,
        "any_raw_record": RAW,
        "any_bibliographic_locator": DOI_BITS["reference_doi"] | DOI_BITS["bibliography_doi"],
        "any_doi_locator": sum(DOI_BITS.values()),
        **{"any_" + name: bit for name, bit in DOI_BITS.items()},
    }
    totals = {name: int(np.count_nonzero(values & bits)) for name, bits in fields.items()}
    totals["input_rows"] = len(values)
    totals["no_explicit_locator"] = len(values) - totals["any_explicit_locator"]
    totals["explicit_locator_no_raw_record"] = (
        totals["any_explicit_locator"] - totals["any_raw_record"]
    )
    return totals


def verified_coverage(scope, bridge, catalog, gross, partition=None):
    """Return per-ordinal flags and their reconciled aggregate from the same verified bytes."""
    accepted = json.loads(checked(gross, GROSS_JOIN))
    mask, first, last, manifest = eligibility(scope, partition)
    if (
        accepted["source_identity"]["edge_member_sha256"] != manifest["edge_member_sha256"]
        or accepted["source_identity"]["release_manifest_sha256"]
        != manifest["release_manifest_sha256"]
        or accepted["locator_sha256"] != BRIDGE
        or accepted["catalog_sha256"] != CATALOG
    ):
        raise ValueError("Incompatible release bindings")
    ids, catalogue = raw_flags(catalog)
    locators = pq.ParquetFile(pa.BufferReader(checked(bridge, BRIDGE)))
    flags = np.zeros(len(mask), dtype=np.uint8)
    tokens = {name: Counter(dict.fromkeys(LOCATOR_ROLES, 0)) for name in ("eligible", "excluded")}
    names = ["row_number", "bacdive_id", "locator_role"]
    schema = locators.schema_arrow
    for name in names:
        if schema.get_field_index(name) < 0:
            raise ValueError(f"Missing or ambiguous locator column: {name}")
        if name != "locator_role" and not pa.types.is_integer(schema.field(name).type):
            raise ValueError(f"Expected integer column: {name}")
    row_col = locators.schema.names.index("row_number")
    selected_rows = 0
    for i in range(locators.num_row_groups):
        stats = locators.metadata.row_group(i).column(row_col).statistics
        if partition is not None and stats and stats.has_min_max and (
            stats.max < first or stats.min > last
        ):
            continue
        for batch in locators.iter_batches(row_groups=[i], columns=names):
            if any(batch.column(name).null_count for name in names):
                raise ValueError("Unexpected null in locator bridge")
            numbers, strain, roles = (
                batch.column(name).to_numpy(zero_copy_only=False) for name in names
            )
            relevant = (numbers >= first) & (numbers <= last)
            selected_rows += int(np.count_nonzero(relevant))
            classify_batch(
                numbers[relevant],
                strain[relevant],
                roles[relevant],
                first,
                mask,
                flags,
                ids,
                catalogue,
                tokens,
            )
    eligible, excluded = coverage(flags[mask]), coverage(flags[~mask])
    combined = {k: eligible[k] + excluded[k] for k in eligible}
    if sum(sum(counter.values()) for counter in tokens.values()) != selected_rows:
        raise ValueError("Locator roles do not exhaust selected rows")
    if partition is None:
        if any(accepted["graph_occurrences"][k] != n for k, n in combined.items()):
            raise ValueError(
                "Eligible and excluded do not exhaust the accepted gross locator counts"
            )
        if (eligible["input_rows"], excluded["input_rows"]) != (
            manifest["eligible"],
            manifest["excluded"],
        ):
            raise ValueError("Scope partition counts do not reconcile")
        if selected_rows != locators.metadata.num_rows:
            raise ValueError("Locator role counts do not exhaust the bridge")
    summary = {
        "phase": "full" if partition is None else "canary",
        "partition": partition,
        "first_row": first,
        "last_row": last,
        "scope_manifest_sha256": SCOPE,
        "scope_verification_sha256": SCOPE_REPLAY,
        "release_manifest_sha256": manifest["release_manifest_sha256"],
        "edge_member_sha256": manifest["edge_member_sha256"],
        "bridge_sha256": BRIDGE,
        "catalog_sha256": CATALOG,
        "gross_join_sha256": GROSS_JOIN,
        "graph_occurrences": {"eligible": eligible, "excluded": excluded, "gross": combined},
        "locator_tokens": tokens,
        "scientific_review_credit": 0,
        "meaning": "Counts of exact released record locators and record-level DOI leads. Paper support and scientific assessment require separate review.",
    }
    return mask, flags, summary


def run(scope, bridge, catalog, gross, output, partition=None):
    _, _, summary = verified_coverage(scope, bridge, catalog, gross, partition)
    encoded = (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        draft = Path(directory) / "summary.json"
        draft.write_bytes(encoded)
        draft.chmod(0o600)
        os.link(draft, output)
    if output.read_bytes() != encoded:
        raise ValueError("Aggregate readback failed")
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("scope", "bridge", "catalog", "gross", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--partition", type=int)
    result = run(**vars(cli.parse_args()))
    print(json.dumps(result["graph_occurrences"], sort_keys=True))
