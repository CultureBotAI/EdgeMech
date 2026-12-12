"""Aggregate native numbered-reference positions on the BacDive side of PR 1498, 2026-12-12.

Inputs are the frozen physical release, two producer members, prior residual and raw
citation catalogue. Outputs are aggregate JSON. One physical control precedes full.
No organism, endpoint, culture observation, or work-to-record list is written.
"""

import argparse
import csv
import gzip
import io
import json
import os
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import pinned
from count_residual_catalogue_source_citations_20261212 import (
    PINS,
    PRODUCERS,
    RESIDUAL,
    physical_rows,
    producer_matches,
    read_pilot,
)
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

CONTROL = 6746588
CONTROL_ROW = "768f1f9cb41b95b90a7213b959428b4de366ae8abe3984e9128c5be2ab3940f4"
PRIOR = "residual-catalogue-citation-ownership-791-20261212/full.json"
PRIOR_SHA = "088554cd99b7f391fb84a2d0239c38de8a141aefc4ae36204c6882e52fb69818"
DB_SHA = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
PILOT_SHA = "cf9f4a82fd13b11b67947fca45aeb572be365019e27778580007b7d0e88ec862"
# Two historical producer inputs. Inspect only structural key presence and citations.
INPUTS = (
    ("Culture and growth conditions", "culture medium", "link"),
    ("Physiology and metabolism", "antibiogram", "medium"),
)


def selected(root, repo, pilot):
    prior = json.loads(pinned(root / PRIOR, PRIOR_SHA))
    paths = {k: repo / "data/transformed" / k / "edges.tsv" for k in PRODUCERS}
    headers = {}
    for name, path in paths.items():
        with path.open("rb") as stream:
            headers[name] = stream.readline().rstrip(b"\r\n").split(b"\t")
    rows, _ = physical_rows(root, repo, pilot, headers, CONTROL)
    counts = {
        k: producer_matches(path, PRODUCERS[k], headers[k], {v[2][k] for v in rows.values()})
        for k, path in paths.items()
    }
    selected_rows = {
        n: (urn, sha)
        for n, (urn, sha, keys) in rows.items()
        if counts["mediadive"][keys["mediadive"]] == 0 and counts["bacdive"][keys["bacdive"]] == 1
    }
    expected = prior["physical_producer_matches"]["mediadive_absent__bacdive_one"]
    require(len(selected_rows) == (1 if pilot else expected), "Producer population differs")
    require(selected_rows[CONTROL][1] == CONTROL_ROW, "Physical control differs")
    selected_records = Counter()
    control = None
    with gzip.open(io.BytesIO(pinned(root / RESIDUAL, PINS[RESIDUAL])), "rt") as source:
        for r in csv.DictReader(source, delimiter="\t"):
            n = int(r["ordinal"])
            if n in selected_rows:
                require(
                    selected_rows.pop(n) == (r["occurrence_id"], r["release_row_sha256"])
                    and r["disposition"] == "residual",
                    "Residual identity differs",
                )
                key = (int(r["bacdive_record_id"]), r["raw_record_pointer"])
                selected_records[key] += 1
                if n == CONTROL:
                    control = key
    require(not selected_rows and control is not None, "Missing residual entries")
    return selected_records, control


def objects(value, pointer):
    if isinstance(value, dict):
        return [(pointer, value)], 0
    if isinstance(value, list):
        rows = [(f"{pointer}/{i}", v) for i, v in enumerate(value) if isinstance(v, dict)]
        return rows, len(value) - len(rows)
    return [], int(value is not None)


def id_token(value):
    if type(value) is int or isinstance(value, str):
        raw = str(value)
        if raw.isascii() and raw.isdecimal() and not raw.startswith("0"):
            return raw
    return None


def reference_profile(record, index, occurrences):
    """Count possible writer inputs by shape; do not select one using a biological value."""
    numbered, malformed_items = objects(record.get("Reference"), f"/{index}/Reference")
    by_id = defaultdict(list)
    for pointer, item in numbered:
        by_id[id_token(item.get("@id"))].append(pointer)
    stats = Counter()
    sets = []
    used_items = set()
    excluded_items = set()
    for section, name, identifier in INPUTS:
        parent = record.get(section)
        if parent is None:
            continue
        if not isinstance(parent, dict):
            stats["unsupported_containers_or_elements"] += 1
            continue
        fields, malformed = objects(parent.get(name), f"/{index}/{section}/{name}")
        stats["unsupported_containers_or_elements"] += malformed
        for _, field in fields:
            candidate = bool(field.get(identifier)) and "growth" in field
            if not candidate:
                stats["fields_missing_required_key_or_identifier"] += 1
            works = set()
            if candidate:
                sets.append(works)
            refs = field.get("@ref")
            refs = refs if isinstance(refs, list) else [] if refs is None else [refs]
            if candidate and not refs:
                stats["candidate_fields_without_own_reference"] += 1
            for raw in refs:
                key = id_token(raw)
                hits = by_id.get(key, []) if key is not None else []
                if len(hits) != 1 or malformed_items:
                    if candidate:
                        stats["unresolved_or_ambiguous_reference_tokens"] += 1
                    continue
                found = occurrences.get((hits[0], key), set())
                works.update(found)
                if found:
                    (used_items if candidate else excluded_items).add(hits[0])
                if candidate:
                    stats[
                        "numbered_tokens_with_literal_doi"
                        if found
                        else "numbered_tokens_without_literal_doi"
                    ] += 1
            if works:
                stats[
                    "candidate_fields_with_numbered_literal_doi"
                    if candidate
                    else "excluded_fields_with_numbered_literal_doi"
                ] += 1
    stats["distinct_numbered_items_with_literal_doi_at_candidate_fields"] = len(used_items)
    stats["distinct_numbered_items_with_literal_doi_at_excluded_fields"] = len(excluded_items)
    union = set.union(*sets) if sets else set()
    common = (
        set.intersection(*sets)
        if sets and not stats["unsupported_containers_or_elements"]
        else set()
    )
    if stats["unsupported_containers_or_elements"]:
        cls = "unsupported_candidate_input"
    elif not sets:
        cls = "no_structural_candidate"
    elif len(sets) == 1:
        cls = "single_with_literal" if union else "single_without_literal"
    elif common:
        cls = "alternative_with_common_literal"
    else:
        cls = "alternative_some_literal_only" if union else "alternative_without_literal"
    return cls, stats, len(sets), union, common


def measure(root, repo, pilot):
    selected_records, control_key = selected(root, repo, pilot)
    total = sum(selected_records.values())
    db = sqlite3.connect(":memory:")
    db.deserialize(pinned(root / "doi-full.sqlite", DB_SHA))
    checked = set()
    states, record_states, positions, coverage = Counter(), Counter(), Counter(), Counter()
    unique, common_keys = set(), set()
    control = None
    for idx, record in iter_records(repo / "data/raw/bacdive_strains.json"):
        bid = record["General"]["BacDive-ID"]
        key = (bid, f"/{idx}")
        if key not in selected_records:
            continue
        weight = selected_records[key]
        require(key not in checked, "Native key duplicated")
        checked.add(key)
        require(
            db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (idx,)).fetchone()
            == (bid,),
            "Location catalogue record identity differs",
        )
        numbered = defaultdict(set)
        roles = set()
        for role, ptr, ref, doi in db.execute(
            "SELECT role,reference_pointer,reference_id,normalized_doi FROM doi_occurrences WHERE record_index=?",
            (idx,),
        ):
            roles.add(role)
            if role == "reference_doi":
                numbered[ptr, ref].add(doi)
        cls, stats, nfields, works, common = reference_profile(record, idx, numbered)
        states[cls] += weight
        record_states[cls] += 1
        positions.update(stats)
        positions["candidate_fields"] += nfields
        unique.update(works)
        common_keys.update(common)
        if weight > 1:
            coverage["originals_on_records_with_multiple_selected_originals"] += weight
        for role in ("reference_doi", "bibliography_doi"):
            if role in roles:
                coverage["originals_with_same_record_" + role] += weight
        if works:
            coverage["possible_original_work_pairs"] += weight * len(works)
        if common:
            coverage["common_candidate_original_work_pairs"] += weight * len(common)
        if key == control_key:
            control = dict(
                ordinal=CONTROL,
                row_sha256=CONTROL_ROW,
                status=cls,
                field_positions=nfields,
                native_numbered_counts=stats,
                possible_work_count=len(works),
                common_work_count=len(common),
            )
    db.close()
    absent = set(selected_records) - checked
    states["native_record_missing"] += sum(selected_records[k] for k in absent)
    require(
        control is not None
        and control["status"] == "alternative_without_literal"
        and control["native_numbered_counts"]["excluded_fields_with_numbered_literal_doi"] == 1
        and sum(states.values()) == total,
        "Control or population reconciliation failed",
    )
    return dict(
        physical_originals=total,
        record_id_and_location_keys=len(selected_records),
        observed_native_records=len(checked),
        original_classes=states,
        observed_record_classes=record_states,
        native_position_counts_counted_once_per_record=positions,
        aggregate_coverage=coverage,
        possible_distinct_normalized_dois=len(unique),
        common_candidate_distinct_normalized_dois=len(common_keys),
        independently_bound_source_fields_added=0,
        control=control,
        source_pins=dict(
            prior=PRIOR_SHA, raw=RAW_SHA, doi_locations=DB_SHA, residual=PINS[RESIDUAL]
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "repo", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    prior = None
    if args.verified_pilot:
        require(
            args.out.resolve() != args.verified_pilot.resolve(),
            "Pilot and full need distinct paths",
        )
        prior = read_pilot(args.verified_pilot, PILOT_SHA)
    report = measure(args.root, args.repo, args.pilot)
    if prior:
        require(
            prior["control"] == report["control"], "Full control differs from the persisted pilot"
        )
    save_once(args.out, encoded(report))
