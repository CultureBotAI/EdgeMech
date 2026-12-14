"""Report eligible edge coverage for unresolved BacDive PMID items, 2026-12-14.

Reads a full ordinal citation database and the pinned September same-item archive.
Writes one TSV row per PMID, preserving other native DOI witnesses as comparisons.
"""

import argparse
import csv
import gzip
import hashlib
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

SAME_ITEM_SHA = "0e13166253b85171738b24e78bb1b0d1ac8dbb1ab924ed102dc24b616830d51b"
SOURCE_PINS = {
    "positions": "92b6fe47769846ac7a142b1eb84b39192fbf44a93cdb93231da9b5bae3967a57",
    "bridge": "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b",
    "status": "ffe0e31070c666369483412ddafd2f4e7738e49817b9cd4c9e930dabc64266a7",
}

QUERY = """
WITH positions AS (
    SELECT pmid, data_line, bacdive_id, pointer, native_role
    FROM native_positions WHERE doi IS NULL AND (? IS NULL OR pmid=?)
), items AS (
    SELECT pmid, count(*) AS unresolved_positions, count(DISTINCT bacdive_id) AS citing_records,
           min(data_line) AS first_native_line, arg_min(pointer,data_line) AS first_native_pointer,
           count(*) FILTER (WHERE native_role='reference') AS numbered_positions
    FROM positions GROUP BY pmid
), eligible_links AS (
    SELECT p.pmid,p.data_line,l.ordinal,s.status
    FROM positions p JOIN record_locators l USING (bacdive_id)
    JOIN ordinal_status s USING (ordinal) WHERE (s.status & 3)=3
), reach AS (
    SELECT pmid, count(DISTINCT (data_line,ordinal)) AS original_position_pairs,
           count(DISTINCT ordinal) AS eligible_originals,
           count(DISTINCT ordinal) FILTER (WHERE (status & 4)!=0) AS documented,
           count(DISTINCT ordinal) FILTER (WHERE (status & 8)!=0) AS authored,
           count(DISTINCT ordinal) FILTER (WHERE (status & 16)!=0) AS public_m5,
           count(DISTINCT ordinal) FILTER (WHERE (status & 64)!=0) AS registered_m5,
           min(ordinal) FILTER (WHERE (status & 4)=0) AS first_outside_documented,
           min(ordinal) FILTER (WHERE (status & 4)!=0) AS first_documented
    FROM eligible_links GROUP BY pmid
), assigned AS (
    SELECT p.pmid, string_agg(DISTINCT p.doi,'|' ORDER BY p.doi) AS assigned_item_keys
    FROM native_positions p JOIN items USING (pmid)
    WHERE p.doi IS NOT NULL AND p.series IN ('pmid_item','title_item') GROUP BY p.pmid
)
SELECT pmid, unresolved_positions, numbered_positions, citing_records, first_native_line,
       first_native_pointer, coalesce(original_position_pairs,0) AS original_position_pairs,
       coalesce(eligible_originals,0) AS eligible_originals, coalesce(documented,0) AS documented,
       coalesce(authored,0) AS authored, coalesce(public_m5,0) AS public_m5,
       coalesce(registered_m5,0) AS registered_m5,
       coalesce(eligible_originals,0)-coalesce(documented,0) AS outside_documented,
       first_outside_documented, first_documented, assigned_item_keys
FROM items LEFT JOIN reach USING (pmid) LEFT JOIN assigned USING (pmid)
ORDER BY outside_documented DESC, pmid::BIGINT
"""


def validate_september_lookup(db):
    builds = db.execute("SELECT review_cutoff, pilot_ordinal FROM build_info").fetchall()
    if len(builds) != 1 or builds[0][1] is not None:
        raise ValueError("A complete physical release lookup is required")
    if db.execute("""
        SELECT count(*), count(DISTINCT ordinal), min(ordinal), max(ordinal),
               count(*) FILTER (WHERE (status & 3)=3) FROM ordinal_status
    """).fetchone() != (17637435, 17637435, 1, 17637435, 14036783):
        raise ValueError("Incomplete September physical ordinal or eligibility domain")
    if db.execute("""
        SELECT count(*), count(DISTINCT data_line), min(data_line), max(data_line)
        FROM native_positions
    """).fetchone() != (233185, 233185, 1, 233185):
        raise ValueError("Incomplete September native citation domain")
    if db.execute("""
        SELECT count(*), count(DISTINCT (ordinal,bacdive_id)) FROM record_locators
    """).fetchone() != (4205221, 4205221):
        raise ValueError("Incomplete September original/record locator domain")
    sources = db.execute("""
        SELECT source,sha256 FROM input_digests WHERE source IN ('positions','bridge','status')
    """).fetchall()
    if sorted(sources) != sorted(SOURCE_PINS.items()):
        raise ValueError("September position, locator or baseline eligibility source pin differs")
    return builds[0][0]


def validate_unresolved_identifiers(db):
    if db.execute(
        "SELECT count(*) FROM native_positions WHERE doi IS NULL AND "
        "(pmid IS NULL OR NOT regexp_full_match(pmid,'[1-9][0-9]*') "
        "OR native_role NOT IN ('reference','bibliography') OR native_role IS NULL)"
    ).fetchone()[0]:
        raise ValueError("Invalid PMID or source role on unresolved position")


def write_report(db, archive, pmid, stream, cutoff):
    validate_unresolved_identifiers(db)
    query = db.execute(QUERY, [pmid, pmid])
    columns = [col[0] for col in query.description]
    rows = query.fetchall()
    if pmid is not None and not rows:
        raise ValueError(f"PMID {pmid} has no unresolved item in this snapshot")
    selected = {row[0] for row in rows}
    witnesses = defaultdict(list)
    for doi, info in archive["doi_keys"].items():
        for article, roles in info["same_item_pmids"].items():
            if article in selected:
                witnesses[article].extend(
                    {"doi": doi, "role": role, **position} for role, position in roles.items()
                )
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(["review_cutoff", *columns, "same_item_literal_witnesses_json"])
    for row in rows:
        matches = sorted(witnesses[row[0]], key=lambda x: (x["doi"], x["role"], x["doi_pointer"]))
        writer.writerow([cutoff, *row, json.dumps(matches, sort_keys=True, separators=(",", ":"))])


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("database", type=Path)
    args.add_argument("--database-sha256", required=True)
    args.add_argument("--same-item", type=Path, required=True)
    args.add_argument("--pmid", help="Report one unresolved PMID using the same counting path")
    options = args.parse_args()
    source = options.same_item.read_bytes()
    if hashlib.sha256(source).hexdigest() != SAME_ITEM_SHA:
        args.error("September same-item archive SHA-256 mismatch")
    archive = json.loads(gzip.decompress(source))
    with TemporaryDirectory() as scratch:
        copy = Path(scratch) / "citations.duckdb"
        shutil.copyfile(options.database, copy)
        with copy.open("rb") as raw:
            if hashlib.file_digest(raw, "sha256").hexdigest() != options.database_sha256:
                args.error("Physical citation database SHA-256 mismatch")
        with duckdb.connect(str(copy), read_only=True) as db:
            cutoff = validate_september_lookup(db)
            write_report(db, archive, options.pmid, sys.stdout, cutoff)


if __name__ == "__main__":
    main()
