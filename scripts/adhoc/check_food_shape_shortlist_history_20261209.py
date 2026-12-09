"""Check the selected food-isolate original IDs against dated history and nonblind history files.

2026-12-09. Inputs are the shortlist and established finite inventories. Output is
a private, path-free receipt of the compared populations, with no reservation.
"""

import argparse
import json
import re
from pathlib import Path

from lookup_bacdive_shape_field_evidence_20261209 import (
    checked,
    digest,
    encoded,
    require,
    save_once,
)
from shortlist_food_shape_sources_20261209 import BINDINGS

PINS = {
    "historical_four": "261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9",
    "historical_ten": "9bcb1bcbdc068d4c6976960e9b395decf92e35222bd782d7b43784d29d59a20a",
    "historical_two": "dc2f299477cc46180d6c845db3c59365d92ff669f9c798b72d91f57b68781ed5",
    "historical_assembly": "5aa2b18e65eb4c16a36a5ce58db1bb9e68d168620346db458f1c0226d7f19abb",
    "candidate_ids": "32522e9a12210217a15cbf17e6ef1be75234140480d010701a5abf7229cd56be",
    "november_round": "14175634b794a90124bb66a458af3c30f23ca40e10731c4ba89226134a89f4ab",
    "november_cohort": "1dc756b0ba628756baf544cacf36f0a1ab2e4c68eed6724ee281205f22d606ee",
}
NONBLIND_HISTORY_ROSTER = "5dac3a8010e9a40ddf56131c4b0871bd24f5ae69dcbe8a5471a859cf0ca4aa63"


def roster_paths(entries, root, count, pin):
    """Authenticate the multiset of content digests, allowing each file to relocate."""
    values = sorted(e["sha256"] for e in entries)
    require(
        len(entries) == count and digest(("\n".join(values) + "\n").encode()) == pin,
        "Different nonblind history inventory",
    )
    root = root.resolve(strict=True)
    paths = {}
    for entry in entries:
        relative = Path(entry["file"])
        require(
            not relative.is_absolute() and ".." not in relative.parts,
            "Unsafe nonblind history file path",
        )
        path = (root / relative).resolve(strict=True)
        require(
            path.is_relative_to(root) and path.is_file() and path not in paths,
            "Missing, repeated or external nonblind history file",
        )
        paths[path] = entry["sha256"]
    return paths


def verify_nonblind_history(inputs, root, ordinals, ids):
    entries = inputs["other_m1_checks"] if isinstance(inputs, dict) else inputs
    paths = roster_paths(entries, root, 58, NONBLIND_HISTORY_ROSTER)
    tokens = set(ids)
    for n in ordinals:
        tokens.update((str(n), f"{n:,}"))
    token = (
        rb"(?<![a-zA-Z0-9])(?:"
        + b"|".join(re.escape(v.encode()) for v in sorted(tokens))
        + rb")(?![a-zA-Z0-9])"
    )
    pattern = re.compile(token)
    for path, sha in paths.items():
        require(
            pattern.search(checked(path, sha)) is None,
            "Original identity appears in a nonblind history source",
        )


def read_history(args):
    selected = [json.loads(line) for line in checked(args.input, BINDINGS[args.phase]).splitlines()]
    ordinals = {r["ordinal"] for r in selected}
    ids = {r["occurrence_id"] for r in selected}
    data = {key: json.loads(checked(getattr(args, key), pin)) for key, pin in PINS.items()}
    historical = [
        [
            (r["ordinal"], r["occurrence_id"])
            for r in data["historical_four"]["rows"]
            if r["eligible"]
        ],
        [
            (r["release_ordinal"], r["occurrence_id"])
            for r in data["historical_ten"]["rows"]
            if r["individual_producer_review"] is not None
        ],
        [
            (r["release_ordinal"], r["release_occurrence_id"])
            for r in data["historical_two"]["rows"]
        ],
        [
            (
                data["historical_assembly"]["original"]["ordinal"],
                data["historical_assembly"]["original"]["occurrence_id"],
            )
        ],
    ]
    require(
        [len(block) for block in historical] == [475, 10, 2, 1], "Historical group counts differ"
    )
    all_ordinals = {n for group in historical for n, _ in group}
    all_ids = {i for group in historical for _, i in group}
    require(len(all_ordinals) == len(all_ids) == 488, "Dated historical release identity differs")
    require(
        all_ordinals.isdisjoint(ordinals) and all_ids.isdisjoint(ids), "Prior dated review overlaps"
    )
    candidate_ids = set(data["candidate_ids"]["candidate_union_ids"])
    require(
        len(candidate_ids) == 1287 and candidate_ids.isdisjoint(ids),
        "Historical candidate IDs differ or overlap",
    )
    for key in ("november_round", "november_cohort"):
        cases = data[key]["cases"]
        known_ids = {r["occurrence_id"] for r in cases}
        require(
            len(known_ids) == len(cases) == 10
            and ids.isdisjoint(known_ids)
            and ordinals.isdisjoint(r.get("ordinal") for r in cases),
            "November cases differ or overlap",
        )
    verify_nonblind_history(
        json.loads(args.nonblind_inventory.read_bytes()), args.source_root, ordinals, ids
    )
    return {
        "phase": args.phase,
        "selected_ordinals": sorted(ordinals),
        "bindings_sha256": BINDINGS[args.phase],
        "inventory_sha256": PINS,
        "dated_eligible_originals": 488,
        "candidate_ids": 1287,
        "november_manifest_sizes": [10, 10],
        "nonblind_history_file_count": 58,
        "nonblind_history_digest_roster_sha256": NONBLIND_HISTORY_ROSTER,
        "overlaps_in_compared_inventories": 0,
        "live_reservations_checked": False,
        "reservation_created": False,
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=BINDINGS, required=True)
    for key in (*PINS, "input", "source_root", "nonblind_inventory", "output"):
        parser.add_argument("--" + key.replace("_", "-"), required=True, type=Path)
    args = parser.parse_args()
    result = encoded(read_history(args))
    save_once(args.output, result)
    print(digest(result))


if __name__ == "__main__":
    main()
