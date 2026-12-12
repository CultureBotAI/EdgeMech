"""Choose physical occurrences for fixed DOI-to-record assignments, EdgeMech #321, 2026-12-12.

Inputs are sealed record and census TSVs, the seven-source SQLite index, its
nonliteral comparator and a disjoint catalogue supplement. Write selected
DOI witnesses and auditable per-occurrence scores to a new private directory.
"""

import argparse
import copy
import csv
import gzip
import json
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def tsv(path, fields=None):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, fieldnames=fields, delimiter="\t", quoting=csv.QUOTE_NONE)


def record_identity(items, ordinal, urn, digest):
    require(
        items.setdefault(ordinal, (urn, digest)) == (urn, digest), "Contradictory physical identity"
    )


def choose(local, supplied):
    """Maximum exact-DOI count, preferring a supplied witness then the smaller ordinal."""
    return min(local, key=lambda o: (-len(local[o]), o not in supplied, o))


def read_physical_census(args):
    cols = ["ordinal", "occurrence_id", "row_sha256", "census_role"]
    ledger, reached = {}, defaultdict(set)
    ledger_roles = {}
    for row in tsv(args.ledger, cols):
        ordinal = int(row["ordinal"])
        require(ordinal not in ledger, "Duplicate ledger ordinal")
        record_identity(ledger, ordinal, row["occurrence_id"], row["row_sha256"])
        ledger_roles[ordinal] = row["census_role"]
    for row in tsv(args.census_records, ["record_id", *cols]):
        ordinal = int(row["ordinal"])
        require(
            ledger.get(ordinal) == (row["occurrence_id"], row["row_sha256"]),
            "Unenrolled census witness",
        )
        require(ledger_roles[ordinal] == row["census_role"], "Inconsistent census role")
        reached[int(row["record_id"])].add(ordinal)
    return ledger, reached


def solve(args):
    if args.out.exists() or args.out.is_symlink():
        raise FileExistsError(args.out)
    with tempfile.TemporaryDirectory(dir=args.out.parent, prefix=".doi-plan-") as staging:
        staged = copy.copy(args)
        staged.out = Path(staging) / "completed"
        solve_at(staged)
        if args.out.exists() or args.out.is_symlink():
            raise FileExistsError(args.out)
        staged.out.rename(args.out)


def solve_at(args):
    ledger, reached = read_physical_census(args)
    groups, roles, raw_ids, records, original, physical = defaultdict(set), {}, {}, {}, {}, {}
    supplied = defaultdict(set)
    for row in tsv(args.roster):
        r, raw, k = int(row["bacdive_id"]), int(row["raw_record_index"]), row["doi"]
        if args.record is not None and r != args.record:
            continue
        route, o = row["route"], int(row["physical_ordinal"])
        require(route in {"in_census", "required_record", "supplemental_record"}, "Unknown route")
        require(
            k not in records and roles.setdefault(r, route) == route,
            "Duplicate DOI or mixed record routes",
        )
        require(raw_ids.setdefault(raw, r) == r, "Contradictory record index")
        require((r in reached) == (route == "in_census"), "Incorrect record census credit")
        require((o in ledger) == (route == "in_census"), "Incorrect ordinal census credit")
        record_identity(physical, o, row["occurrence_id"], row["row_sha256"])
        if r in reached:
            require(o in reached[r] and physical[o] == ledger[o], "Unverified prior witness")
        groups[r].add(k)
        supplied[r].add(o)
        records[k] = r
        original[k] = o
    require(
        records and len(set(raw_ids.values())) == len(raw_ids),
        "Empty roster or ambiguous raw records",
    )
    resolved = set()
    for row in tsv(args.work_records):
        k, r = row["doi"], int(row["bacdive_id"])
        if records.get(k) == r:
            require(
                k not in resolved and raw_ids.get(int(row["raw_record_index"])) == r,
                "Invalid native membership",
            )
            resolved.add(k)
    require(resolved == records.keys(), "Missing native DOI/record membership")
    candidates = {r: set(reached[r] if r in reached else supplied[r]) for r in groups}
    for r, ordinals in candidates.items():
        if roles[r] == "in_census":
            for o in ordinals:
                record_identity(physical, o, *ledger[o])
    # The nonliteral source provides the raw-record identity for alternative discovery.
    # Check even disallowed alternatives to reproduce the older, unconstrained per-key counts.
    alternatives = defaultdict(set)
    alt_evidence = {}
    with closing(sqlite3.connect(args.nonliteral.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for k, o, raw, urn, digest, qualification in db.execute("""
            SELECT w.doi,w.ordinal,o.record_index,o.occurrence_id,o.row_sha256,
                   coalesce(json_extract(w.witnesses,'$.position_extent'),w.support)
            FROM works w JOIN originals o USING(ordinal)
        """):
            r = raw_ids.get(raw)
            if r is None or records.get(k) != r:
                continue
            record_identity(physical, o, urn, digest)
            alt_evidence[o, k] = qualification
            if o != original[k]:
                alternatives[k].add(o)
            if roles[r] == "in_census":
                if o in ledger:
                    require(
                        o in reached[r] and ledger[o] == (urn, digest),
                        "Census record bridge mismatch",
                    )
            else:
                require(o not in ledger, "New record has a census alternative")
                candidates[r].add(o)
    by_ordinal = defaultdict(set)
    for r, os in candidates.items():
        for o in os:
            by_ordinal[o].add(r)
    all_ordinals = set(by_ordinal) | {o for o, _ in alt_evidence}
    qualifying, positive_sources, verified_alts = set(), {}, set()
    seven_pairs = set()
    with closing(sqlite3.connect(args.lookup.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("CREATE TEMP TABLE wanted(ordinal INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO wanted VALUES (?)", ((o,) for o in all_ordinals))
        for o, urn, digest, k, family, qualification, strong in db.execute("""
            SELECT i.ordinal,i.occurrence_id,i.row_sha256,p.doi,s.family,q.qualification,q.sole_or_all
            FROM wanted w CROSS JOIN originals i ON i.ordinal=w.ordinal
            JOIN pairs p USING(ordinal) JOIN qualities q USING(quality_id) JOIN sources s USING(family_id)
        """):
            require(physical[o] == (urn, digest), "Seven-source physical identity mismatch")
            if (o, k) in alt_evidence:
                require(
                    family == "nonliteral DOI" and alt_evidence[o, k] == qualification,
                    "Nonliteral qualification mismatch",
                )
                verified_alts.add((o, k))
            if k in records:
                seven_pairs.add((o, k))
            if k in records and strong:
                qualifying.add((o, k))
                positive_sources[o, k] = family
    require(verified_alts == alt_evidence.keys(), "Missing independent nonliteral qualification")
    catalogue_seen = set()
    for row in tsv(args.catalogue):
        o, k = int(row["ordinal"]), row["doi"]
        require(
            row["attribution"]
            in {"unique_source_field", "alternative_fields_different_numbered_sources"},
            "Unknown catalogue qualification",
        )
        require((o, k) not in catalogue_seen, "Duplicate catalogue pair")
        catalogue_seen.add((o, k))
        if o not in all_ordinals or k not in records:
            continue
        require(
            physical[o] == (row["occurrence_id"], row["row_sha256"]),
            "Catalogue physical identity mismatch",
        )
        require(
            row["pair_in_seven"] == "0" and (o, k) not in seven_pairs,
            "Overlapping catalogue evidence",
        )
        if row["attribution"] == "unique_source_field":
            qualifying.add((o, k))
            positive_sources[o, k] = "catalogue level one"
    scores = {r: {o: set() for o in os} for r, os in candidates.items()}
    permitted = set()
    for o, k in qualifying:
        r = records[k]
        if o in candidates[r]:
            scores[r][o].add(k)
            permitted.add(k)
    best = {r: choose(local, supplied[r]) for r, local in scores.items()}
    multi_existing = {}
    for r, local in scores.items():
        for o in sorted(local):
            if roles[r] == "in_census":
                for k in local[o]:
                    multi_existing.setdefault(k, o)
    baseline = sum((o, k) in qualifying for k, o in original.items())
    old_available = {
        k
        for k, o in original.items()
        if (o, k) in qualifying or any((alt, k) in qualifying for alt in alternatives[k])
    }
    args.out.mkdir(mode=0o700, exist_ok=False)
    with (args.out / "candidate-support.tsv").open("w") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["record", "ordinal", "doi", "source", "discovered_as_nonliteral_pair"])
        for r, local in sorted(scores.items()):
            for o, keys in sorted(local.items()):
                for k in sorted(keys):
                    writer.writerow([r, o, k, positive_sources[o, k], int((o, k) in alt_evidence)])
    with (args.out / "record-candidates.tsv").open("w") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "record",
                "route",
                "assigned_keys",
                "ordinal",
                "occurrence_id",
                "row_sha256",
                "supplied",
                "strong_keys",
                "best",
            ]
        )
        for r, local in sorted(scores.items()):
            for o, keys in sorted(local.items()):
                writer.writerow(
                    [
                        r,
                        roles[r],
                        len(groups[r]),
                        o,
                        *physical[o],
                        int(o in supplied[r]),
                        len(keys),
                        int(o == best[r]),
                    ]
                )
    achieved, all_reached = Counter(), Counter()
    with (args.out / "doi-choices.tsv").open("w") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "doi",
                "record",
                "route",
                "supplied_ordinal",
                "best_ordinal",
                "best_strong",
                "best_source",
                "with_existing_ordinal",
                "with_existing_strong",
                "with_existing_source",
                "supplied_strong",
                "prior_independently_strong",
                "permitted_independently_strong",
            ]
        )
        for k, r in sorted(records.items()):
            o = best[r]
            credit = o if (o, k) in qualifying else multi_existing.get(k, o)
            achieved[roles[r]] += (o, k) in qualifying
            all_reached[roles[r]] += (credit, k) in qualifying
            writer.writerow(
                [
                    k,
                    r,
                    roles[r],
                    original[k],
                    o,
                    int((o, k) in qualifying),
                    positive_sources.get((o, k), ""),
                    credit,
                    int((credit, k) in qualifying),
                    positive_sources.get((credit, k), ""),
                    int((original[k], k) in qualifying),
                    int(k in old_available),
                    int(k in permitted),
                ]
            )
    bound = sum(max(map(len, local.values())) for local in scores.values())
    require(sum(achieved.values()) == bound, "Unattained sum of record maxima")
    union_bound = sum(
        len(set().union(*local.values()))
        if roles[r] == "in_census"
        else max(map(len, local.values()))
        for r, local in scores.items()
    )
    require(sum(all_reached.values()) == union_bound, "Unattained reached-record union")
    summary = {
        "keys": len(records),
        "records": dict(Counter(roles.values())),
        "distinct_new_ordinals": len({o for r, o in best.items() if roles[r] != "in_census"}),
        "candidate_record_ordinal_pairs": sum(map(len, candidates.values())),
        "qualified_original_key_pairs_in_permitted_record_candidates": sum(
            sum(map(len, s.values())) for s in scores.values()
        ),
        "baseline_single_key": baseline,
        "prior_independent_per_key": len(old_available),
        "prior_strong_missing_from_permitted": len(old_available - permitted),
        "newly_strong_on_permitted_ordinals": len(permitted - old_available),
        "one_per_record": dict(achieved),
        "one_per_record_total": bound,
        "all_existing_plus_one_per_new": dict(all_reached),
        "all_existing_plus_one_per_new_total": union_bound,
        "permitted_per_key_unconstrained": sum(
            len(set().union(*s.values())) for s in scores.values()
        ),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in [
        "roster",
        "work-records",
        "ledger",
        "census-records",
        "nonliteral",
        "lookup",
        "catalogue",
        "out",
    ]:
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--record", type=int, help="Check all assigned keys for exactly this record"
    )
    solve(parser.parse_args())
