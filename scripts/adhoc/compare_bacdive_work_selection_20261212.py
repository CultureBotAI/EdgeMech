"""Join selected BacDive DOI keys to physical originals for EdgeMech #321 (2026-12-12).

Inputs are a headerless work-key list, the released-DOI and nonliteral field SQLite
indexes, a citation census JSON, its full source/predicate coverage
JSON and a verified MED abstract TSV. Emit one TSV row per original and selected DOI
to stdout. Record-level bibliography alone does not qualify an original for this join.
"""

import argparse
import csv
import hashlib
import json
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from pathlib import Path

RELEASED = """
    SELECT o.doi, o.ordinal, o.occurrence_id, o.row_sha256, o.predicate,
           o.doi, o.map_status, o.later_raw_owner
    FROM originals o JOIN selected USING(doi) ORDER BY o.doi, o.ordinal
"""
FIELD = """
    SELECT w.doi, o.ordinal, o.occurrence_id, o.row_sha256, o.predicate,
           o.release_doi, w.support, json_extract(w.witnesses, '$.position_extent')
    FROM selected JOIN works w USING(doi) JOIN originals o USING(ordinal)
    ORDER BY w.doi, o.ordinal
"""
EXTENT = {
    "matched_unique_position": "sole_or_all",
    "matched_all_alternative_positions": "sole_or_all",
    "matched_some_alternative_positions": "some",
    "single_matching_field": "sole_or_all",
    "all_matching_fields": "sole_or_all",
    "some_matching_fields": "some",
    "outside_physically_mapped_population": "outside_original_map",
    "unresolved_source_position": "unresolved",
}
HEADER = (
    "doi", "ordinal", "occurrence_id", "row_sha256", "predicate", "release_doi", "route",
    "native_status", "position_extent", "census_role", "group_authored",
    "group_documented_or_reported", "archived_med_abstract_pmids",
)


def select_rows(path, query, keys):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("CREATE TEMP TABLE selected(doi TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO selected VALUES (?)", ((key,) for key in keys))
        yield from db.execute(query)


def census_at_cutoff(path, coverage):
    data = path.read_bytes()
    if coverage["phase"] != "full" or hashlib.sha256(data).hexdigest() != coverage["census_sha256"]:
        raise ValueError("Group coverage must identify the full, exact citation census")
    census = {}
    for row in json.loads(data)["originals"]:
        n = row["ordinal"]
        if type(n) is not int or n < 1 or n in census or not row["census_role"]:
            raise ValueError(f"Invalid census identity or role at {n}")
        census[n] = row["occurrence_id"], row["row_sha256"], row["census_role"]
    if len(census) != coverage["totals"]["documented_or_reported"]:
        raise ValueError("Census and group coverage totals differ")
    return census


def cohort(args):
    keys = args.keys.read_text().splitlines()
    if not keys or len(keys) != len(set(keys)) or any(not k or k != k.strip().lower() for k in keys):
        raise ValueError("Expected distinct, normalized, nonempty DOI keys")

    coverage = json.loads(args.groups.read_bytes())
    census = census_at_cutoff(args.census, coverage)
    groups = {}
    for row in coverage["groups"]:
        if row["source"] == "infores:bacdive":
            predicate = row["predicate"]
            if predicate in groups:
                raise ValueError(f"Repeated BacDive group {predicate}")
            groups[predicate] = row["authored"], row["documented_or_reported"]
    abstracts = defaultdict(set)
    with args.med.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["status"] == "EXACT_ABSTRACT":
                if not row["pmid"].isdigit() or not row["raw_abstract_sha256"]:
                    raise ValueError("Verified MED row lacks a PMID or an abstract hash")
                abstracts[row["doi"]].add(row["pmid"])

    identities = {}
    result = {}
    for route, path, query in (("released", args.released, RELEASED), ("field", args.field, FIELD)):
        for doi, n, occurrence, digest, pred, release_doi, status, detail in select_rows(path, query, keys):
            identity = occurrence, digest, pred, release_doi
            if identities.setdefault(n, identity) != identity or (doi, n) in result:
                raise ValueError(f"Conflicting original or duplicate DOI pair at {n}")
            if route == "field" and doi == release_doi:
                raise ValueError(f"Field complement contains its own release DOI at {n}")
            extent = EXTENT[detail if status == "direct_field" else status]
            if extent == "outside_original_map" and detail:
                extent = "later_raw_diagnostic"
            role = ""
            if n in census:
                old_occurrence, old_digest, role = census[n]
                if (occurrence, digest) != (old_occurrence, old_digest):
                    raise ValueError(f"Conflicting census identity at {n}")
            result[doi, n] = (
                doi, n, occurrence, digest, pred, release_doi, route, status, extent, role,
                *groups[pred], "|".join(sorted(abstracts[doi])),
            )
    return [result[key] for key in sorted(result)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("keys", "released", "field", "census", "groups", "med"):
        parser.add_argument("--" + name, type=Path, required=True)
    rows = cohort(parser.parse_args())
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)


if __name__ == "__main__":
    main()
