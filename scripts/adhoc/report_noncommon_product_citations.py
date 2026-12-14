"""Compare non-common structured-product bibliography candidates for one frozen release.

Inputs are SHA-256-pinned paths to the full source JSON, independently compiled
native SQLite, enrolled cohort SQLite and the two complete signed roster TSVs.
An optional pilot selects one physical ordinal. Output includes all field alternatives,
one row per non-common original/work pair, and separate zero-inclusive DOI counts.
Run against the December 2026 product/census schemas. EdgeMech, 2026-12-14.
"""

import argparse
import csv
import gzip
import json
import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from run_signed_field_doi_sql import checked_paths

INPUTS = {"source", "native", "cohort", "registered", "publisher_inclusive"}
MEMBERS = ("combined", "public_origin", "registered")
COUNTS = (
    "candidate_pairs",
    "single_candidate_work_pairs",
    "multiple_candidate_work_pairs",
    "on_common_bearing_original",
    "mixed_pairs",
    "public_m5_pairs",
    "registered_m5_pairs",
    "mixed_exact_strict_pairs",
    "public_m5_exact_strict_pairs",
    "registered_m5_exact_strict_pairs",
)
ROUTE_HEAD = (
    "ordinal",
    "occurrence_id",
    "row_sha256",
    "bacdive_id",
    "raw_index",
    "field_pointer",
    "numbered_reference_id",
    "numbered_item_pointer",
    "raw_doi_or_url",
    "typed_doi",
    "role",
    "native_bibliographic_fields",
)
PAIR_HEAD = (
    "ordinal",
    "occurrence_id",
    "row_sha256",
    "bacdive_id",
    "candidate_doi",
    "matching_fields",
    "supporting_fields",
    "fields_with_other_typed_doi",
    "fields_without_typed_doi",
    "candidate_works_on_original",
    "common_works_on_original",
    *COUNTS[4:],
)


def tsv(path, rows, header):
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def immutable(path):
    return closing(sqlite3.connect(Path(path).as_uri() + "?mode=ro&immutable=1", uri=True))


def reader(path):
    opener = gzip.open if Path(path).suffix == ".gz" else open
    return opener(path, "rt", encoding="utf-8", newline="")


def source_routes(row):
    """Derive field-level union and alternative intersection from the full source lookup."""
    locations = set()
    fields = []
    for record in row["raw_records"]:
        if not record["positions"]:
            fields.append(set())
        for position in record["positions"]:
            same_field = set()
            field = (record["index"], position["pointer"])
            if not position["references"]:
                locations.add((*field, "", "", ""))
            for ref in position["references"]:
                alternatives = []
                owner = "" if ref["native_ref"] is None else str(ref["native_ref"])
                if not ref["numbered_items"]:
                    locations.add((*field, owner, "", ""))
                for entry in ref["numbered_items"]:
                    works = set(entry["typed_dois"])
                    alternatives.append(works)
                    for key in works or {""}:
                        loc = (
                            record["index"],
                            position["pointer"],
                            owner,
                            entry["pointer"],
                            key,
                        )
                        if loc in locations:
                            raise ValueError("Repeated source location and DOI")
                        locations.add(loc)
                if alternatives:
                    same_field.update(set.intersection(*alternatives))
            fields.append(same_field)
    candidates = {location[-1] for location in locations if location[-1]}
    common = set.intersection(*fields) if fields else set()
    if candidates != set(row["candidate_dois"]) or common != set(row["conservative_dois"]):
        raise ValueError("Source field alternatives differ from reported DOI sets")
    return locations, candidates, common


def project(source, native, cohort, pilot):
    rows = {}
    for row in source["rows"]:
        n = row["ordinal"]
        if pilot is not None and n != pilot:
            continue
        if n in rows:
            raise ValueError("Repeated source original")
        rows[n] = row
    if not rows:
        raise ValueError("Selection has no source original")
    predicate = " WHERE o=?" if pilot is not None else ""
    args = (pilot,) if pilot is not None else ()
    candidate = set(native.execute("SELECT o,doi FROM candidates" + predicate, args))
    common = set(native.execute("SELECT o,doi FROM conservative" + predicate, args))
    src_candidate = {(n, doi) for n, row in rows.items() for doi in row["candidate_dois"]}
    src_common = {(n, doi) for n, row in rows.items() for doi in row["conservative_dois"]}
    if candidate != src_candidate or common != src_common or not common <= candidate:
        raise ValueError("Full source and independent candidate or common pairs disagree")
    remaining = candidate - common
    wanted = {n for n, _ in remaining}
    if pilot is not None and not wanted:
        raise ValueError("Pilot has no non-common bibliography candidate")

    members = defaultdict(set)
    for co, n, occ, digest in cohort.execute(
        "SELECT co,o,occ,h FROM cohort WHERE pred!='biolink:subclass_of'"
    ):
        members[n, occ, digest].add(co)
    enrolled = {n: (occ, digest) for n, occ, digest in members}
    if len(enrolled) != len(members):
        raise ValueError("Conflicting cohort identities on one ordinal")
    direct = set(cohort.execute("SELECT o,occ,h,doi FROM dc WHERE flag=1"))
    routes, pairs = [], []
    for n in sorted(wanted):
        row = rows[n]
        occ, digest = row["occurrence_id"], row["row_sha256"]
        native_identity = native.execute(
            "SELECT phys.occ,phys.h,selected.rec FROM phys JOIN selected USING(o) WHERE o=?", (n,)
        ).fetchone()
        if not native_identity or native_identity[:2] != (occ, digest):
            raise ValueError("Conflicting physical original identity")
        if n in enrolled and enrolled[n] != (occ, digest):
            raise ValueError("Cohort ordinal disagrees with the selected original")
        prefix = (n, occ, digest, native_identity[2])
        locs, possible, shared = source_routes(row)
        native_rows = list(
            native.execute(
                "SELECT f.ix,f.ptr,coalesce(u.owner,''),coalesce(r.rptr,''),"
                "coalesce(t.doi,''),coalesce(r.literal,'') "
                "FROM matching f LEFT JOIN owners u USING(o,ix,ptr) "
                "LEFT JOIN matchedrefs r USING(o,ix,ptr,owner) "
                "LEFT JOIN typed t USING(o,ix,ptr,owner,rptr) "
                "WHERE f.o=? ORDER BY f.ix,f.ptr,u.owner,r.rptr,t.doi",
                (n,),
            )
        )
        if len(native_rows) != len(locs) or {r[:5] for r in native_rows} != locs:
            raise ValueError("Independent numbered positions differ from the source lookup")
        by_field = defaultdict(set)
        reference_entries = {}
        for ix, ptr, owner, item, doi, raw in native_rows:
            keys = by_field[ix, ptr]
            if not item:
                role = "unresolved_numbered_owner" if owner else "field_without_numbered_owner"
                routes.append((*prefix, ix, ptr, owner, "", "", "", role, ""))
                continue
            if doi:
                keys.add(doi)
            role = (
                ("common_work" if doi in shared else "candidate_work")
                if doi
                else (
                    "url_without_typed_doi"
                    if raw.lower().startswith(("https://", "http://"))
                    else "other_without_typed_doi"
                    if raw
                    else "empty_doi_or_url"
                )
            )
            if ix not in reference_entries:
                (raw_refs,) = native.execute("SELECT rr FROM natives WHERE ix=?", (ix,)).fetchone()
                reference_entries[ix] = json.loads(raw_refs)
            entries = reference_entries[ix]
            if isinstance(entries, list):
                numbered = entries[int(item.rsplit("/", 1)[1])]
            else:
                numbered = entries
            if str(numbered["@id"]) != owner or (numbered.get("doi/url") or "") != raw:
                raise ValueError("Raw numbered entry disagrees with the independent position")
            metadata = ",".join(
                sorted(k for k, v in numbered.items() if k not in {"@id", "doi/url"} and v)
            )
            routes.append((*prefix, ix, ptr, owner, item, raw, doi, role, metadata))
        if len(by_field) != row["matching_fields"]:
            raise ValueError("Numbered route coverage is incomplete for the selected original")
        flags = tuple(int(co in members[n, occ, digest]) for co in MEMBERS)
        for doi in sorted(possible - shared):
            strict = (n, occ, digest, doi) in direct
            support = sum(doi in keys for keys in by_field.values())
            other = sum(bool(keys - {doi}) for keys in by_field.values())
            missing = sum(not keys for keys in by_field.values())
            pairs.append(
                (
                    *prefix,
                    doi,
                    len(by_field),
                    support,
                    other,
                    missing,
                    len(possible),
                    len(shared),
                    *flags,
                    *(int(strict and member) for member in flags),
                )
            )
    if {(r[0], r[4]) for r in pairs} != remaining or len(pairs) != len(remaining):
        raise ValueError("Non-common pair projection did not reconcile")
    return pairs, routes, len(candidate), len(common)


def per_key(pairs):
    counts = defaultdict(Counter)
    for row in pairs:
        doi, works, common = row[4], row[9], row[10]
        values = (1, int(works == 1), int(works > 1), int(common > 0), *row[11:])
        counts[doi].update(dict(zip(COUNTS, values, strict=True)))
    return counts


def write_roster(path, target, counts, pilot):
    qualified_by_key = {}
    with reader(path) as source, target.open("x", encoding="utf-8", newline="") as out:
        report = csv.DictReader(source, delimiter="\t")
        label = "signed_union_with_all_structured_products_eligible"
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(("doi", label, *COUNTS))
        for row in report:
            key = row["doi"]
            if not key or key in qualified_by_key:
                raise ValueError("Repeated or blank complete roster key")
            qualified = int(row[label])
            if qualified < 0:
                raise ValueError("Negative qualified pair count")
            qualified_by_key[key] = qualified
            if pilot is None or key in counts:
                writer.writerow((key, qualified, *(counts.get(key, {}).get(k, 0) for k in COUNTS)))
    if set(counts) - qualified_by_key.keys():
        raise ValueError("Candidate DOI is outside the supplied complete roster")
    return qualified_by_key


def run(manifest, output, pilot=None):
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as stage:
        paths = checked_paths(manifest, INPUTS, Path(stage) / "inputs")
        result = Path(stage) / "result"
        result.mkdir()
        with immutable(paths["native"]) as native, immutable(paths["cohort"]) as cohort:
            rows, routes, candidate_n, common_n = project(
                json.loads(Path(paths["source"]).read_text(encoding="utf-8")), native, cohort, pilot
            )
        tsv(result / "candidate-pairs.tsv", rows, PAIR_HEAD)
        tsv(result / "numbered-alternatives.tsv", routes, ROUTE_HEAD)
        counts = per_key(rows)
        keys = {
            name: write_roster(paths[name], result / (name + ".tsv"), counts, pilot)
            for name in ("registered", "publisher_inclusive")
        }
        if not keys["registered"].items() <= keys["publisher_inclusive"].items():
            raise ValueError(
                "Registered DOI keys or per-key qualification differ in the inclusive roster"
            )
        rosters = [(name, len(values), sum(values.values())) for name, values in keys.items()]
        if rosters[0][2] != rosters[1][2]:
            raise ValueError("Qualified signed pair totals differ across rosters")
        tsv(result / "rosters.tsv", rosters, ("roster", "keys", "qualified_pairs"))
        tsv(
            result / "totals.tsv",
            [
                (
                    candidate_n,
                    common_n,
                    len(rows),
                    len(counts),
                    len({r[0] for r in rows}),
                    len({r[0] for r in rows if r[10]}),
                    *(sum(r[j] for r in rows) for j in range(11, 17)),
                )
            ],
            (
                "candidate_pairs",
                "common_pairs",
                "noncommon_pairs",
                "noncommon_keys",
                "noncommon_originals",
                "also_common_bearing_originals",
                *COUNTS[4:],
            ),
        )
        os.rename(result, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot-ordinal", type=int)
    args = parser.parse_args()
    run(args.manifest, args.out, args.pilot_ordinal)


if __name__ == "__main__":
    main()
