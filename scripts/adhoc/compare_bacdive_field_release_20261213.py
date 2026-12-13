"""Compare field, release and reviewed DOI evidence against a frozen record index.

EdgeMech non-subclass citation coverage, 2026-12-13. Inputs are sealed local
exports. Outputs are a per-literal-key TSV and a JSON summary. A pilot ordinal
restricts the edge evidence; its record-context counts still describe the full
index. No provider, review scheduler or shared catalogue is accessed.
"""

import argparse
import csv
import gzip
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def tsv(path, header=False):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        if header:
            names = next(reader)
            for row in reader:
                yield dict(zip(names, row, strict=True))
        else:
            yield from reader


def validate(db, sql, message):
    example = db.execute(sql).fetchone()
    if example:
        raise ValueError(f"{message}: {example!r}")


CATALOGUE_ROLES = {
    "unique_source_field": "field",
    "alternative_fields_different_numbered_sources": "candidate",
}

# Qualification vocabulary used by the seven-source field-map producer and its catalogue overlay.
QUALIFICATION_FLAGS = {
    "all_matching_bactotraits_fields": 1,
    "all_matching_fields": 1,
    "common_to_all_matching_fields": 1,
    "matched_all_alternative_positions": 1,
    "matched_unique_position": 1,
    "own_name_reference": 1,
    "qualified_owner": 1,
    "reconstructed_single_generating_field": 1,
    "single_matching_bactotraits_field": 1,
    "single_matching_field": 1,
    "unique_source_field": 1,
    "alternative_fields_different_numbered_sources": 0,
    "matched_some_alternative_positions": 0,
    "outside_physically_mapped_population": 0,
    "possible_owner_only": 0,
    "some_matching_bactotraits_fields": 0,
    "some_matching_fields": 0,
    "some_matching_fields_only": 0,
    "unresolved_source_position": 0,
}


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def reviewed_rows(path, single):
    for ordinal, doi, _work, occurrence, sha, _family, qualification, strict in tsv(path):
        ordinal = int(ordinal)
        if single is not None and ordinal != single:
            continue
        if strict not in {"0", "1"}:
            raise ValueError(f"Invalid direct strict marker at {ordinal}, {doi}: {strict!r}")
        if ordinal < 1 or not nonblank(occurrence) or not nonblank(sha):
            raise ValueError(f"Incomplete direct physical identity at {ordinal}, {doi}")
        if QUALIFICATION_FLAGS.get(qualification) != int(strict):
            raise ValueError(f"Invalid direct qualification and strict flag at {ordinal}, {doi}")
        if strict == "1":
            yield ordinal, occurrence, sha, doi, "reviewed"


def load_inputs(db, args):
    db.execute("ATTACH ? AS fieldmap", (args.field_db.resolve().as_uri() + "?mode=ro",))
    db.execute("ATTACH ? AS released", (args.release_db.resolve().as_uri() + "?mode=ro",))
    db.create_function("nonblank", 1, nonblank, deterministic=True)
    db.executescript("""
        CREATE TABLE roster(doi TEXT PRIMARY KEY, records INTEGER, originals INTEGER);
        CREATE TABLE census(n INTEGER PRIMARY KEY, occurrence TEXT UNIQUE, sha TEXT);
        CREATE TABLE excluded(n INTEGER PRIMARY KEY);
        CREATE TABLE evidence(n INTEGER, occurrence TEXT, sha TEXT, doi TEXT, role TEXT);
    """)
    db.executemany("INSERT INTO roster VALUES (?,?,?)", (
        (r["doi"], int(r["retained_records"]), int(r["retained_originals"]))
        for r in tsv(args.context, header=True)
    ))
    db.executemany("INSERT INTO census VALUES (?,?,?)", (
        (int(n), occ, sha) for n, occ, sha, _ in tsv(args.census)
    ))
    single = args.ordinal
    if single is None:
        db.executemany("INSERT INTO excluded VALUES (?)", tsv(args.subclasses))
    else:
        if any(int(row[0]) == single for row in tsv(args.subclasses)):
            db.execute("INSERT INTO excluded VALUES (?)", (single,))

    where = "" if single is None else " WHERE ordinal=?"
    params = () if single is None else (single,)
    for label, flag in db.execute(
        "SELECT DISTINCT qualification, sole_or_all FROM fieldmap.lookup" + where, params
    ):
        if label not in QUALIFICATION_FLAGS or QUALIFICATION_FLAGS[label] != flag:
            raise ValueError(f"Invalid field qualification and sole_or_all flag: {label!r}, {flag!r}")
    db.execute("""
        INSERT INTO evidence SELECT ordinal, occurrence_id, row_sha256, doi,
        CASE sole_or_all WHEN 1 THEN 'field' ELSE 'candidate' END FROM fieldmap.lookup
    """ + where, params)
    db.execute("""
        INSERT INTO evidence SELECT ordinal, occurrence_id, row_sha256, doi,
        'release' FROM released.originals
    """ + where, params)
    db.executemany("INSERT INTO evidence VALUES (?,?,?,?,?)", (
        (int(r["ordinal"]), r["occurrence_id"], r["row_sha256"], r["doi"],
         CATALOGUE_ROLES[r["attribution"]])
        for r in tsv(args.catalogue, header=True) if single is None or int(r["ordinal"]) == single
    ))
    db.executemany("INSERT INTO evidence VALUES (?,?,?,?,?)", reviewed_rows(args.direct, single))
    validate(db, """
        SELECT n FROM (
            SELECT n, occurrence, sha FROM evidence UNION ALL SELECT n, occurrence, sha FROM census
        ) WHERE typeof(n) != 'integer' OR n < 1 OR NOT nonblank(occurrence) OR NOT nonblank(sha)
        LIMIT 1
    """, "incomplete physical identity")
    db.execute("CREATE INDEX by_original ON evidence(n)")
    validate(db, """
        SELECT n FROM evidence GROUP BY n
        HAVING min(occurrence) != max(occurrence) OR min(sha) != max(sha) LIMIT 1
    """, "sources disagree on the physical original")
    validate(db, """
        SELECT e.n FROM evidence e JOIN census c ON e.n=c.n
        WHERE e.occurrence!=c.occurrence OR e.sha!=c.sha LIMIT 1
    """, "census identity mismatch")
    validate(db, """
        SELECT occurrence FROM (
            SELECT occurrence,n FROM evidence UNION ALL SELECT occurrence,n FROM census
        ) GROUP BY occurrence HAVING min(n)!=max(n) LIMIT 1
    """, "same occurrence assigned to different ordinals")
    validate(db, """
        SELECT DISTINCT e.n FROM evidence e LEFT JOIN census c ON e.n=c.n
        WHERE e.role='reviewed' AND c.n IS NULL LIMIT 1
    """, "reviewed pair outside census")
    validate(db, """
        SELECT DISTINCT e.doi FROM evidence e LEFT JOIN roster r ON r.doi=e.doi
        WHERE r.doi IS NULL AND e.role!='reviewed' LIMIT 1
    """, "mapped or released key missing from citation roster")
    db.executescript("""
        CREATE TEMP TABLE pairs AS
        SELECT e.n, e.doi, c.n IS NOT NULL AS enrolled,
               max(e.role='field') AS field, max(e.role='candidate') AS candidate,
               max(e.role='release') AS released, max(e.role='reviewed') AS reviewed
        FROM evidence e LEFT JOIN census c ON e.n=c.n
        WHERE NOT EXISTS (SELECT 1 FROM excluded x WHERE x.n=e.n)
        GROUP BY e.n, e.doi;
        CREATE INDEX pairs_by_key ON pairs(doi);
    """)


MEASURES = {
    "qualified_field": "field",
    "release_cell": "released",
    "same_field_and_release": "field AND released",
    "field_without_same_release": "field AND NOT released",
    "release_without_same_qualified_field": "released AND NOT field",
    "candidate_without_qualified_field": "candidate AND NOT field",
    "qualified_field_in_census": "field AND enrolled",
    "qualified_field_outside_census": "field AND NOT enrolled",
    "strict_reviewed_pair": "reviewed",
    "qualified_field_with_reviewed_pair": "field AND reviewed",
}


def export(db, args, directory):
    keys = "SELECT doi FROM roster" if args.ordinal is None else "SELECT doi FROM pairs"
    # Include case-local attestations outside the BacDive roster under an explicit flag.
    fields = ", ".join(f"sum({expr}) AS {name}" for name, expr in MEASURES.items())
    counts = ", ".join(f"coalesce(g.{name},0) AS {name}" for name in MEASURES)
    query = f"""
        WITH keys AS ({keys} UNION SELECT doi FROM pairs), g AS (
            SELECT doi, {fields} FROM pairs GROUP BY doi
        )
        SELECT k.doi, r.doi IS NOT NULL AS in_roster,
               r.records AS context_records, r.originals AS context_originals, {counts}
        FROM keys k LEFT JOIN roster r USING(doi) LEFT JOIN g USING(doi) ORDER BY k.doi
    """
    rows = db.execute(query)
    with (directory / "by-doi.tsv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow([col[0] for col in rows.description])
        written = 0
        for row in rows:
            writer.writerow(row)
            written += 1
    if not written:
        raise ValueError("no retained DOI evidence in requested scope")
    result = {
        "ordinal": args.ordinal,
        "census_size": db.execute("SELECT count(*) FROM census").fetchone()[0],
        "roster_size": db.execute("SELECT count(*) FROM roster").fetchone()[0],
        "exported_keys": written,
        "predicate_exclusion": "biolink:subclass_of",
        "measures": {},
    }
    if args.ordinal is None:
        context_counts = db.execute("""
            WITH mapped AS (SELECT DISTINCT doi FROM pairs WHERE field)
            SELECT count(*), count(*) - count(m.doi), coalesce(sum(r.originals),0)
            FROM roster r LEFT JOIN mapped m USING(doi) WHERE r.originals>0
        """).fetchone()
        result["record_context"] = {
            "keys_with_retained_originals": context_counts[0],
            "keys_without_any_qualified_field_in_frozen_maps": context_counts[1],
            "distinct_doi_original_pairs": context_counts[2],
        }
    for name, expr in MEASURES.items():
        n, originals, keys = db.execute(
            f"SELECT count(*),count(DISTINCT n),count(DISTINCT doi) FROM pairs WHERE {expr}"
        ).fetchone()
        result["measures"][name] = {"pairs": n, "originals": originals, "keys": keys}
    (directory / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("field-db", "release-db", "catalogue", "context", "census",
                 "direct", "subclasses", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists")
    with closing(sqlite3.connect(":memory:", uri=True)) as db:
        load_inputs(db, args)
        with TemporaryDirectory(dir=args.output.parent) as staging:
            export(db, args, Path(staging))
            Path(staging).rename(args.output)


if __name__ == "__main__":
    main()
