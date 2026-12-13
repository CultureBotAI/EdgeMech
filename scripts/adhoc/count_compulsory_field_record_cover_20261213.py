"""Measure simultaneous coverage of every outside strict original and native citation record.

EdgeMech all-original follow-through, 2026-12-13. Read one sealed census,
its field/position inputs and frozen bridge. Emit exact field-original and record
representatives for the full cutoff or one real original. No case is assigned.
"""

import argparse
import csv
import gzip
import io
import json
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from compare_field_witness_groups_20261213 import census_rows, identity, pinned, require, rows
from count_remaining_field_pairs_20261213 import summarize, verified_field_pairs
from field_match_native_positions import verify_position_sources
from match_field_witnesses_to_records_20261213 import (
    checked_source_positions,
    position_input_paths,
    ranked_records,
    read_bridge,
    read_records,
    sealed_inputs,
    verify_baseline_routes,
    verify_documented_records,
    write_table,
)


def immutable(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True))


def source_path(conn, root, family):
    path, digest = conn.execute(
        "SELECT path_under_evidence_root,sha256 FROM sources WHERE family=?", (family,)
    ).fetchone()
    return pinned(root, {"file": path, "sha256": digest})


def extra_field_routes(database, root, works, identities, numbered):
    """Recover source routes from qualified deposits and BactoTraits numbered field items.

    Preserve all matching record IDs as a set. A shared field DOI alone cannot
    identify one particular record when qualified witnesses name alternatives.
    """
    result = defaultdict(set)
    with immutable(database) as lookup:
        deposits = source_path(lookup, root, "collection field")
        traits = source_path(lookup, root, "BactoTraits field")
        applicable = {
            (o, doi, family)
            for o, doi, family in lookup.execute(
                "SELECT ordinal,doi,family FROM lookup WHERE sole_or_all=1 "
                "AND family IN ('collection field','BactoTraits field')"
            )
            if doi in works.get(o, ())
        }
    seen = set()
    query = (
        "SELECT ordinal,occurrence_id,row_sha256,doi,witnesses FROM deposit_fields "
        "JOIN originals USING(ordinal) WHERE qualified=1"
    )
    with immutable(deposits) as conn:
        for o, occurrence, digest, doi, witnesses in conn.execute(query):
            key = o, doi, "collection field"
            if key not in applicable:
                continue
            require(identities[o] == (occurrence, digest), "Deposit physical identity mismatch")
            pair_witnesses = json.loads(witnesses)
            require(
                isinstance(pair_witnesses, list) and pair_witnesses,
                "Missing deposit source witness",
            )
            for witness in pair_witnesses:
                require(witness["qualified"] is True, "Unqualified deposit witness")
                pointer = witness["doi_pointer"]
                record = int(witness["bacdive_id"])
                require(numbered[pointer, doi] == record, "Deposit numbered record mismatch")
                result[o].add(record)
            seen.add(key)
    with gzip.open(traits, "rt", encoding="utf-8") as stream:
        compact = json.load(stream)
    trait_identities = {
        r["ordinal"]: (r["occurrence_id"], r["row_sha256"]) for r in compact["field_originals"]
    }
    for link in compact["field_links"]:
        o, doi = link["ordinal"], link["doi"]
        key = o, doi, "BactoTraits field"
        if key in applicable:
            require(identities[o] == trait_identities[o], "BactoTraits physical identity mismatch")
            record = numbered[link["reference_pointer"] + "/doi~1url", doi]
            result[o].add(record)
            seen.add(key)
    require(seen == applicable, "Missing qualified source observations")
    return result


def put(routes, o, record, label):
    previous, labels = routes.setdefault(o, (record, set()))
    require(previous == record, f"Conflicting native record bindings at ordinal {o}")
    labels.add(label)


def plan_records(needed, outside, routes):
    """Use one compulsory witness per reached record and existing representatives otherwise."""
    covered = {}
    for o in sorted(outside):
        if o in routes:
            record, _ = routes[o]
            if record in needed:
                covered.setdefault(record, o)
    choices = []
    extras = set()
    for record, (fallback, _, _) in sorted(needed.items()):
        if record in covered:
            choices.append((record, "compulsory", covered[record]))
        else:
            require(routes.get(fallback, (None,))[0] == record, "Fallback has no proven record")
            require(fallback not in outside and fallback not in extras, "Reused fallback original")
            choices.append((record, "additional", fallback))
            extras.add(fallback)
    return choices, extras


def run(args, out):
    member = sealed_inputs(args.census, args.handoff_sha256)
    field = json.loads(member("field/inputs.json").read_text())
    db, supplement, ledger, holdings = (
        pinned(args.root, field[k]) for k in ("map", "supplement", "census", "holdings")
    )
    member(str(ledger.resolve().relative_to(args.census.resolve())))
    _, census = census_rows(ledger)
    paths = position_input_paths(args, member, ledger, census)
    roster = [r["doi"] for r in rows(holdings)]
    require(len(set(roster)) == len(roster) and all(roster), "Duplicate or blank roster key")
    expected = {}
    for r in rows(member("field/full/work-witnesses.tsv.gz")):
        if r["scope"] == "all_keys":
            require(r["doi"] not in expected, "Duplicate field summary")
            expected[r["doi"]] = tuple(
                int(r[k]) for k in ("indexed_pairs", "sole_or_all_pairs", "already_enrolled_pairs")
            )
    pairs = list(verified_field_pairs(db, supplement, None))
    counts = summarize(pairs, set(roster), expected, census)
    works, identities = defaultdict(set), dict(census)
    strict = defaultdict(set)
    for o, occurrence, digest, doi, qualified in pairs:
        if qualified:
            works[o].add(doi)
            identities[o] = occurrence, digest
            if o not in census:
                strict[doi].add(o)
    del pairs
    outside = works.keys() - census.keys()
    require(len(outside) == counts["qualifying_distinct_outside"], "Outside population differs")
    if args.only_ordinal is not None:
        require(args.only_ordinal in outside, "Pilot is not an outstanding strict original")
        outside = {args.only_ordinal}

    chosen = {}
    for r in rows(paths["chosen"]):
        doi = r["doi"]
        o, occurrence, digest = identity(r)
        require(
            doi not in chosen and o in strict[doi] and identities[o] == (occurrence, digest),
            "Invalid baseline choice",
        )
        chosen[doi] = (o, occurrence, digest)
    require(
        set(chosen) == {doi for doi, (_, n, inside) in expected.items() if n and not inside},
        "Incomplete outstanding-work baseline",
    )
    baseline = {o: (occ, digest) for o, occ, digest in chosen.values()}
    require(len(baseline) == len(chosen), "Repeated baseline original")
    needed, recorded, records, expected_counts = read_records(
        member("full/records.tsv"), census, baseline
    )
    position_path = member("full/positions.tsv")
    verify_position_sources(position_path, paths)
    numbered, positions, distinct_works = checked_source_positions(
        position_path, records, expected_counts
    )
    verify_baseline_routes(paths["deposits"], paths["other"], chosen, recorded, numbered)
    ranked = ranked_records(paths["other"], strict, identities, numbered)
    for o, occ, digest in needed.values():
        require(
            identities.setdefault(o, (occ, digest)) == (occ, digest), "Fallback identity mismatch"
        )
    bridge = read_bridge(args, identities)
    verify_documented_records(paths["case_records"], census, records, bridge)
    routes = {}
    for label, source in (("native_bridge", bridge), ("baseline", recorded), ("ranked", ranked)):
        for o, record in source.items():
            put(routes, o, record, label)
    old_covered = {routes[o][0] for o in outside if o in routes} & needed.keys()
    extra = extra_field_routes(db, args.root, works, identities, numbered)
    ambiguous = {}
    for o, record_ids in extra.items():
        if len(record_ids) == 1:
            put(routes, o, next(iter(record_ids)), "qualified_numbered_source")
        else:
            require(
                o not in routes or routes[o][0] in record_ids, "Incompatible alternative records"
            )
            ambiguous[o] = sorted(record_ids)
    earlier = {routes[o][0] for o in census if o in routes} & needed.keys()
    require(
        not earlier, "Additional routes give earlier census coverage; reconcile the baseline first"
    )
    native_ids = {record for record, _, _ in records.values()}
    require(
        all(routes[o][0] in native_ids for o in outside if o in routes),
        "A qualifying field points to a record absent from the citation inventory",
    )
    require(
        all(routes.get(o, (None,))[0] == record for record, (o, _, _) in needed.items()),
        "A prospective fallback has no proven record link",
    )
    choices, extras = plan_records(needed, outside, routes)
    require(len(choices) == len(needed), "Incomplete native-record construction")
    header = [
        "ordinal",
        "occurrence_id",
        "row_sha256",
        "strict_dois",
        "bacdive_id",
        "accepted_routes",
        "alternative_record_ids",
    ]
    with (
        (out / "compulsory.tsv.gz").open("xb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as packed,
        io.TextIOWrapper(packed, encoding="utf-8", newline="") as stream,
    ):
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        for o in sorted(outside):
            record, labels = routes.get(o, ("", []))
            writer.writerow(
                (
                    o,
                    *identities[o],
                    "|".join(sorted(works[o])),
                    record,
                    "|".join(sorted(labels)),
                    "|".join(map(str, ambiguous.get(o, []))),
                )
            )
    write_table(
        out / "records.tsv",
        ["bacdive_id", "role", "ordinal", "occurrence_id", "row_sha256"],
        ((r, role, o, *identities[o]) for r, role, o in choices),
    )
    routes_count = Counter(role for _, role, _ in choices)
    result = dict(
        census_originals=len(census),
        only_ordinal=args.only_ordinal,
        native_records=len(records),
        native_positions=positions,
        native_doi_keys=distinct_works,
        missing_native_records=len(needed),
        all_compulsory_originals=counts["qualifying_distinct_outside"],
        selected_compulsory_originals=len(outside),
        records_reached_by_planner_routes=len(old_covered),
        missing_records_with_compulsory_witness=routes_count["compulsory"],
        compulsory_with_extra_source_route_only=sum(
            routes[o][1] == {"qualified_numbered_source"} for o in outside if o in routes
        ),
        extra_originals_for_unreached_records=len(extras),
        constructive_originals=len(outside) + len(extras),
        compulsory_without_unique_record=len(outside - routes.keys()),
        compulsory_with_alternative_source_records=len(outside & ambiguous.keys()),
        census_sha256=args.handoff_sha256,
        bridge_sha256=args.bridge_sha256,
        release_sha256=args.release_sha256,
    )
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "bridge-manifest", "release-manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("handoff-sha256", "bridge-sha256", "release-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--release-member", default="merged-kg_edges.tsv")
    parser.add_argument("--only-ordinal", type=int)
    args = parser.parse_args()
    require(not args.output.exists(), "Output already exists")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        run(args, stage)
        stage.rename(args.output)


if __name__ == "__main__":
    main()
