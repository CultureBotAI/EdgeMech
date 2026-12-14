"""Count additional non-subclass originals needed for unresolved PMID coverage.

Reads the pinned September citation lookup. Writes a JSON record of physical
witnesses and disjoint lower-bound neighborhoods. EdgeMech, 2026-12-14.
"""

import argparse
import hashlib
import json
import shutil
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from unresolved_pmid_review_reach import validate_september_lookup


def incidence(db, pilot):
    rows = db.execute("""
        WITH unresolved AS (
            SELECT DISTINCT pmid::BIGINT AS pmid, bacdive_id
            FROM native_positions WHERE doi IS NULL AND (? IS NULL OR pmid=?)
        ), eligible AS (
            SELECT l.bacdive_id,l.ordinal,s.status FROM record_locators l
            JOIN ordinal_status s USING(ordinal) WHERE (s.status & 3)=3
        )
        SELECT DISTINCT u.pmid,e.ordinal,e.status FROM unresolved u
        LEFT JOIN eligible e USING(bacdive_id) ORDER BY u.pmid,e.ordinal
    """, [pilot, pilot]).fetchall()
    options = defaultdict(set)
    statuses = {}
    for pmid, ordinal, status in rows:
        if pmid is None or pmid <= 0:
            raise ValueError("Invalid unresolved PMID")
        candidates = options[pmid]
        if ordinal is not None:
            candidates.add(ordinal)
            statuses[ordinal] = status
    if pilot is not None and not options:
        raise ValueError("Pilot PMID is outside the unresolved source positions")
    return options, statuses


def coverage(options, statuses, flag):
    represented = sorted(p for p, candidates in options.items()
                         if any(statuses[o] & flag for o in candidates))
    missing = options.keys() - set(represented)
    unreachable = sorted(p for p in missing if not options[p])
    reachable = sorted(missing - set(unreachable), key=lambda p: (len(options[p]), p))

    # Every finite nonempty neighborhood contains an inclusion-minimal one.
    # A witness from each minimal neighborhood therefore covers all targets.
    minimal = []
    for pmid in reachable:
        if not any(options[m] <= options[pmid] for m in minimal):
            minimal.append(pmid)
    witnesses = {min(options[p]) for p in minimal}
    lower_pmids = []
    occupied = set()
    for p in minimal:
        if occupied.isdisjoint(options[p]):
            lower_pmids.append(p)
            occupied.update(options[p])
    assignments = {p: min(witnesses & options[p]) for p in sorted(reachable)}
    # With overlapping minimal sets, some representatives can be redundant.
    witnesses = set(assignments.values())
    return {
        "represented_pmids": represented,
        "without_eligible_original": unreachable,
        "reachable_missing_pmids": len(reachable),
        "lower_bound": len(lower_pmids),
        "upper_bound": len(witnesses),
        "minimum_for_reachable_proved": len(lower_pmids) == len(witnesses),
        "disjoint_neighborhood_pmids": lower_pmids,
        "selected_ordinals": sorted(witnesses),
        "pmid_to_selected_ordinal": assignments,
    }


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("database", type=Path)
    args.add_argument("--database-sha256", required=True)
    args.add_argument("--pmid", type=int)
    options = args.parse_args()
    with TemporaryDirectory() as scratch:
        copy = Path(scratch) / "citations.duckdb"
        shutil.copyfile(options.database, copy)
        with copy.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != options.database_sha256:
                args.error("Physical citation database SHA-256 mismatch")
        with duckdb.connect(str(copy), read_only=True) as db:
            cutoff = validate_september_lookup(db)
            choices, statuses = incidence(db, options.pmid)
    result = {
        "database_sha256": options.database_sha256,
        "review_cutoff": cutoff,
        "pilot_pmid": options.pmid,
        "unresolved_pmids": len(choices),
        "eligible_original_pmid_pairs": sum(map(len, choices.values())),
        "cohorts": {name: coverage(choices, statuses, flag) for name, flag in
                    (("combined", 4), ("public_m5", 16), ("registered_m5", 64))},
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
