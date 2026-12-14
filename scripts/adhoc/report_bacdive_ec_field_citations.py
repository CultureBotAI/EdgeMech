"""Summarize the September BacDive EC release rows and signed field citations, 2026-12-14.

Inputs: the authenticated 495,501-row ordinal projection, a complete signed citation
lookup, and its own cohort SQLite. Outputs: aggregate, EC, indexed-work and EC/work TSVs.
"""

import argparse
import csv
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output

PROJECTION_SHA = "9b08aa1344545a28de3c8653226bd53e9ad17fae5b6bc792698ba35862ddc7da"
POSITIVE = "METPO:2000302"
NEGATIVE = "METPO:2000303"
SEPTEMBER_DOMAIN = (17637435, 17637435, 1, 17637435, 14036783)


def checked_copy(source, destination, expected):
    shutil.copyfile(source, destination)
    with destination.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Source digest mismatch for {source.name}")


def validate_population(db, cohort, cutoff, domain=SEPTEMBER_DOMAIN):
    total, distinct = cohort.execute("SELECT count(*),count(DISTINCT o) FROM ph").fetchone()
    if (total, distinct) != (cutoff, cutoff):
        raise ValueError("Review cutoff differs from the physical case population")
    actual = db.execute("""
        SELECT count(*),count(DISTINCT ordinal),min(ordinal),max(ordinal),
               count(*) FILTER (WHERE (status & 3)=3) FROM ordinal_status
    """).fetchone()
    if actual != domain:
        raise ValueError("Incomplete September physical ordinal or eligibility domain")


def import_cohort(db, cohort):
    for child, parent in (("pub", "ph"), ("reg", "pub")):
        if cohort.execute(
            f"SELECT o,occ,h,role FROM {child} EXCEPT SELECT o,occ,h,role FROM {parent} LIMIT 1"
        ).fetchone():
            raise ValueError("Cohort identities or roles violate nested membership")
    db.execute(
        "CREATE TEMP TABLE cases(o BIGINT, occ VARCHAR, h VARCHAR, role VARCHAR,"
        " pred VARCHAR, src VARCHAR, expected_flags INTEGER)"
    )
    db.execute(
        "CREATE TEMP TABLE strict_pairs(o BIGINT, doi VARCHAR, work VARCHAR,"
        " occ VARCHAR, h VARCHAR)"
    )
    db.executemany(
        "INSERT INTO cases VALUES (?,?,?,?,?,?,?)",
        cohort.execute("""
            SELECT ph.o,ph.occ,ph.h,ph.role,ph.pred,ph.src,
              (4 + 16*(pub.o IS NOT NULL) + 64*(reg.o IS NOT NULL)) *
              CASE WHEN ph.role IN ('authored','authored_and_historical','m1_only_six_axis')
                   THEN 3 ELSE 1 END
            FROM ph LEFT JOIN pub USING(o,occ,h) LEFT JOIN reg USING(o,occ,h)
        """).fetchall(),
    )
    strict = cohort.execute("SELECT o,doi,work,occ,h FROM dc WHERE flag=1").fetchall()
    if strict:
        db.executemany("INSERT INTO strict_pairs VALUES (?,?,?,?,?)", strict)


def join_rows(db, ordinal):
    db.execute(
        """
        CREATE TEMP TABLE joined AS
        SELECT e.*, s.status, (s.status & 3)=3 AS eligible,
               c.role='m1_only_six_axis' AS m1, f.literal_doi, f.indexed_work,
               d.o IS NOT NULL AS strict, d.work AS reviewed_work, d.h AS reviewed_sha,
               d.occ AS reviewed_occ, c.o AS case_ordinal, c.pred AS case_predicate,
               c.src AS case_source, c.occ AS case_occ, c.h AS case_sha, c.expected_flags,
               f.ordinal AS field_ordinal, f.occurrence_id AS field_occ, f.row_sha256 AS field_sha
        FROM ec_rows e LEFT JOIN ordinal_status s USING (ordinal)
        LEFT JOIN cases c ON e.ordinal=c.o
        LEFT JOIN field_citations f ON e.ordinal=f.ordinal
        LEFT JOIN strict_pairs d ON f.ordinal=d.o AND f.literal_doi=d.doi
        WHERE ? IS NULL OR e.ordinal=?
    """,
        [ordinal, ordinal],
    )
    if not db.execute("SELECT count(*) FROM joined").fetchone()[0]:
        raise ValueError("No selected EC original")
    invalid = db.execute("""
        SELECT count(*) FROM joined WHERE status IS NULL
          OR (status & 252) != CASE WHEN eligible THEN coalesce(expected_flags,0) ELSE 0 END
          OR (case_ordinal IS NOT NULL AND (case_predicate IS DISTINCT FROM predicate
              OR case_source IS DISTINCT FROM 'infores:bacdive'))
          OR (field_ordinal IS NOT NULL AND (NOT eligible OR
              nullif(trim(literal_doi),'') IS NULL OR nullif(trim(indexed_work),'') IS NULL OR
              nullif(trim(field_sha),'') IS NULL OR nullif(trim(field_occ),'') IS NULL))
          OR (case_ordinal IS NOT NULL AND literal_doi IS NOT NULL AND
              (case_sha IS DISTINCT FROM field_sha OR case_occ IS DISTINCT FROM field_occ))
          OR (strict AND (case_ordinal IS NULL OR reviewed_work IS DISTINCT FROM indexed_work
              OR reviewed_sha IS DISTINCT FROM field_sha OR reviewed_occ IS DISTINCT FROM field_occ))
    """).fetchone()[0]
    duplicates = db.execute("""
        SELECT count(*) FROM (SELECT ordinal,literal_doi FROM joined
                              GROUP BY ALL HAVING count(*)!=1)
    """).fetchone()[0]
    conflicts = db.execute("""
        SELECT count(*) FROM (SELECT ordinal FROM joined WHERE field_ordinal IS NOT NULL
                              GROUP BY ordinal HAVING count(DISTINCT (field_occ,field_sha))!=1)
    """).fetchone()[0]
    if invalid or duplicates or conflicts:
        raise ValueError("Invalid or duplicate physical, case or literal citation identity")


def write_counts(db, path, keys):
    fields = list(keys)
    fields += [
        "count(DISTINCT ordinal) AS physical_originals",
        "count(DISTINCT ordinal) FILTER (WHERE eligible) AS eligible_originals",
        f"count(DISTINCT ordinal) FILTER (WHERE eligible AND predicate='{POSITIVE}') AS positive",
        f"count(DISTINCT ordinal) FILTER (WHERE eligible AND predicate='{NEGATIVE}') AS negative",
        "count(DISTINCT ordinal) FILTER (WHERE literal_doi IS NOT NULL) AS cited_originals",
        "count(literal_doi) AS literal_pairs",
        f"count(literal_doi) FILTER (WHERE predicate='{POSITIVE}') AS positive_pairs",
        f"count(literal_doi) FILTER (WHERE predicate='{NEGATIVE}') AS negative_pairs",
        "count(DISTINCT literal_doi) AS literal_keys",
        "count(DISTINCT indexed_work) AS indexed_works",
        "count(DISTINCT (ordinal,indexed_work)) FILTER (WHERE indexed_work IS NOT NULL)"
        " AS indexed_pairs",
    ]
    if "indexed_work" in keys:
        fields.append("string_agg(DISTINCT literal_doi,'|' ORDER BY literal_doi) AS literal_dois")
    for name, condition in (
        ("mixed", "(status & 4)!=0"),
        ("m1_six_axis", "eligible AND m1"),
        ("public_m5", "(status & 16)!=0"),
        ("registered_m5", "(status & 64)!=0"),
    ):
        for expression, label in (
            ("count(DISTINCT ordinal)", "originals"),
            ("count(literal_doi)", "literal_pairs"),
            ("count(DISTINCT indexed_work)", "indexed_works"),
        ):
            fields.append(f"{expression} FILTER (WHERE {condition}) AS {name}_{label}")
        fields.append(
            f"count(literal_doi) FILTER (WHERE strict AND {condition}) AS {name}_strict_pairs"
        )
    query = "SELECT " + ", ".join(fields) + " FROM joined"
    if "indexed_work" in keys:
        query += " WHERE indexed_work IS NOT NULL"
    if keys:
        group = ",".join(keys)
        query += f" GROUP BY {group} ORDER BY {group}"
    result = db.execute(query)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(col[0] for col in result.description)
        writer.writerows(result.fetchall())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("projection", "database", "cohort", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--database-sha256", required=True)
    parser.add_argument("--ordinal", type=int, help="One real original through the same join")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        local = Path(tmp)
        checked_copy(args.projection, local / "ec.tsv", PROJECTION_SHA)
        checked_copy(args.database, local / "lookup", args.database_sha256)
        with duckdb.connect(str(local / "lookup"), read_only=True) as db:
            [(cutoff, pilot)] = db.execute(
                "SELECT review_cutoff,pilot_ordinal FROM build_info"
            ).fetchall()
            if pilot is not None:
                raise ValueError("A complete physical lookup is required")
            [(cohort_sha,)] = db.execute(
                "SELECT sha256 FROM input_digests WHERE source='cohort'"
            ).fetchall()
            checked_copy(args.cohort, local / "cohort", cohort_sha)
            with sqlite3.connect(
                (local / "cohort").as_uri() + "?mode=ro&immutable=1", uri=True
            ) as cohort:
                validate_population(db, cohort, cutoff)
                import_cohort(db, cohort)
            db.execute(
                """
                CREATE TEMP TABLE ec_rows AS SELECT * FROM read_csv(?, delim='\t', header=true,
                    columns={'ordinal':'BIGINT','object':'VARCHAR','predicate':'VARCHAR'})
            """,
                [str(local / "ec.tsv")],
            )
            join_rows(db, args.ordinal)
            with staged_output(args.out, directory=True) as stage:
                for filename, keys in (
                    ("totals", ()),
                    ("by-ec", ("object",)),
                    ("by-work", ("indexed_work",)),
                    ("by-ec-work", ("object", "indexed_work")),
                ):
                    write_counts(db, stage / (filename + ".tsv"), keys)
                metadata = dict(
                    cutoff=cutoff,
                    ordinal=args.ordinal,
                    projection_sha256=PROJECTION_SHA,
                    database_sha256=args.database_sha256,
                    cohort_sha256=cohort_sha,
                )
                (stage / "inputs.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
