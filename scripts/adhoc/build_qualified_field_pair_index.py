"""Build the M1 1,114-case physical BacDive citation index from pinned source tables.

Inputs are the September release, dated comparison operands, ordinal index and DOI
roster. Output is an independently reconciled SQLite file. EdgeMech, 2026-12-14.
"""

import argparse
import csv
import gzip
import hashlib
import io
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_oxygen_citation_paths import FIELD_MAP, PINS, RELEASE, verified_database
from bacdive_product_citation_coverage_20261213 import checked_bytes
from bacdive_product_citation_paths import MANIFEST_SHA
from compare_bacdive_aerobe_pairs_1111_20261213 import (
    PREVIOUS_AEROBE,
    PREVIOUS_AEROBE_SHA,
    PREVIOUS_ANAEROBE,
    PREVIOUS_ANAEROBE_SHA,
    STRUCTURED,
    STRUCTURED_SHA,
    staged_output,
)
from compare_structured_product_pairs_1111_20261213 import preceding_layers
from kg_microbe_curation.identity import occurrence_id

TOLERANCE = "bacdive-aerotolerant-citation-coverage-1114-20261214"
ROSTER = (
    f"{TOLERANCE}/downloads/publisher-inclusive/by-doi.tsv.gz",
    "329fe4cf340953af09a6271f88ea937ce3b5e166e236d9d38257f42e8e380ef8",
)
ALIASES = (
    "public-m5-witness-held-body-1109-20261213/four-verified-aliases.tsv",
    "962d0db456a8d6f6113c83a582d597f60c3e4a3381cb398e7074b1164b4933da",
)
STATUS = (
    "non-subclass-ordinal-coverage-1114-20261214/coverage.bin",
    "108290705e4c248666e90b0d1daebb02b15d38cd244a36c3876558b27d7f2f2b",
)
OXYGEN = (
    ("aerobe", PREVIOUS_AEROBE, PREVIOUS_AEROBE_SHA),
    ("anaerobe", PREVIOUS_ANAEROBE, PREVIOUS_ANAEROBE_SHA),
    (
        "facultative_aerobe",
        "bacdive-facultative-aerobe-citation-coverage-1113-20261214/full-overlap/candidate-pairs.tsv",
        "d9934f9421d444158d8f55c14c04f93918835f1f402200ca9d4a5457b33c5d49",
    ),
    (
        "aerotolerant",
        f"{TOLERANCE}/aerotolerant/full-overlap/candidate-pairs.tsv",
        "2d68b1e767bf1e7c7554a33e4241cdb95437df8c7651a416e45ba6e61df98826",
    ),
    (
        "microaerotolerant",
        f"{TOLERANCE}/microaerotolerant/full-overlap/candidate-pairs.tsv",
        "d1c457b8ac0c9018fd5cd769fa22082bae283944cfee6925fdf52f7e744f3cc5",
    ),
)
GROUPS = ("eligible", "mixed", "public_m5", "registered_m5")


def rows(data):
    return csv.DictReader(io.StringIO(data.decode()), delimiter="\t")


def load_roster(root, wanted):
    if wanted is not None and not wanted.strip():
        raise ValueError("A work selector must contain a DOI")
    aliases = {
        r["literal_key"]: r["acquisition_work"]
        for r in rows(checked_bytes(root / ALIASES[0], ALIASES[1]))
    }
    data = checked_bytes(root / ROSTER[0], ROSTER[1])
    records = {}
    with gzip.open(io.BytesIO(data), "rt", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            doi = r["doi"]
            work = aliases.get(doi, doi)
            if wanted and wanted != work:
                continue
            if doi in records:
                raise ValueError(f"Duplicate roster key {doi}")
            counts = tuple(int(r[f"microaerotolerant_signed_union_{g}"]) for g in GROUPS)
            records[doi] = work, counts
    if not records:
        raise ValueError("Work absent from the dated roster")
    return records


def qualified(root, roster, status, work):
    result = defaultdict(set)
    occurrences = {}

    def add(n, occurrence, sha, doi, source):
        if doi not in roster:
            if work is None:
                raise ValueError(f"Source DOI missing from full roster: {doi}")
            return
        if occurrences.setdefault(n, occurrence) != occurrence:
            raise ValueError(f"Conflicting source occurrence IDs for {n}")
        result[n, sha, doi].add(source)

    with verified_database(root / FIELD_MAP, PINS[FIELD_MAP]) as db:
        witnesses = db.execute("""SELECT ordinal,occurrence_id,row_sha256,doi,family,qualification
                                FROM lookup WHERE sole_or_all=1""")
        for n, occurrence, sha, doi, family, qualification in witnesses:
            if not 1 <= n <= len(status):
                raise ValueError(f"Source ordinal outside September release: {n}")
            if status[n - 1] & 3 == 3:
                add(n, occurrence, sha, doi, f"{family}: {qualification}")
    layers, _ = preceding_layers(root)
    for (n, occurrence, sha, doi), roles in layers.items():
        for role in roles:
            add(n, occurrence, sha, doi, role)
    for r in rows(checked_bytes(root / STRUCTURED, STRUCTURED_SHA)):
        add(
            int(r["ordinal"]),
            r["occurrence_id"],
            r["row_sha256"],
            r["doi"],
            "all_structured_products",
        )
    for role, filename, sha in OXYGEN:
        for r in rows(checked_bytes(root / filename, sha)):
            if r["reference_status"] == "same_doi_on_all_references":
                add(
                    int(r["ordinal"]),
                    r["occurrence_id"],
                    r["row_sha256"],
                    r["doi"],
                    role + ":" + r["route"],
                )
    return result, occurrences


def verify_originals(release, pairs, occurrences, status):
    by_ordinal = {}
    for n, sha, doi in pairs:
        if by_ordinal.setdefault(n, sha) != sha:
            raise ValueError(f"Conflicting row hashes at {n}")
    full_hash = hashlib.sha256()
    found = 0
    with release.open("rb") as f:
        full_hash.update(next(f))
        for n, raw in enumerate(f, 1):
            full_hash.update(raw)
            if n not in by_ordinal:
                continue
            sha = hashlib.sha256(raw).hexdigest()
            if sha != by_ordinal[n] or status[n - 1] & 3 != 3:
                raise ValueError(f"Physical identity or eligibility mismatch at {n}")
            found += 1
            occurrence = occurrence_id(
                manifest_sha256=MANIFEST_SHA,
                member=Path(RELEASE).name,
                member_sha256=PINS[RELEASE],
                row_number=n,
                row_sha256=sha,
            )
            if occurrence != occurrences[n]:
                raise ValueError(f"Occurrence ID disagrees with the September release at {n}")
            yield n, sha, occurrence, status[n - 1]
    if full_hash.hexdigest() != PINS[RELEASE] or found != len(by_ordinal) or n != len(status):
        raise ValueError("September release, ordinal map or source identity failed verification")


def build(root, release, path, work):
    roster = load_roster(root, work)
    status = checked_bytes(root / STATUS[0], STATUS[1])
    pairs, occurrences = qualified(root, roster, status, work)
    with staged_output(path) as staged, closing(sqlite3.connect(staged)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE works(doi TEXT PRIMARY KEY, indexed_work TEXT NOT NULL) WITHOUT ROWID;
            CREATE INDEX work_aliases ON works(indexed_work);
            CREATE TABLE originals(ordinal INTEGER PRIMARY KEY, row_sha256 TEXT NOT NULL,
                occurrence_id TEXT UNIQUE NOT NULL, status INTEGER NOT NULL);
            CREATE TABLE pairs(ordinal INTEGER REFERENCES originals, doi TEXT REFERENCES works,
                PRIMARY KEY(ordinal,doi)) WITHOUT ROWID;
            CREATE INDEX by_doi ON pairs(doi,ordinal);
            CREATE TABLE sources(ordinal INTEGER, doi TEXT, source_role TEXT,
                PRIMARY KEY (ordinal,doi,source_role), FOREIGN KEY(ordinal,doi) REFERENCES pairs) WITHOUT ROWID;
            CREATE TABLE snapshot(property TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
            CREATE VIEW citation_coverage AS
                SELECT ordinal, occurrence_id, row_sha256, doi, indexed_work,
                       (status & 4)!=0 AS combined_documented, (status & 8)!=0 AS combined_authored,
                       (status & 16)!=0 AS public_m5_documented, (status & 32)!=0 AS public_m5_authored,
                       (status & 64)!=0 AS registered_m5_documented, (status & 128)!=0 AS registered_m5_authored
                  FROM pairs JOIN originals USING(ordinal) JOIN works USING(doi);
        """)
        db.executemany(
            "INSERT INTO snapshot VALUES (?,?)",
            (
                ("census_cutoff", "1114"),
                ("selected_work", work or "all"),
                ("doi_roster_sha256", ROSTER[1]),
                ("ordinal_status_sha256", STATUS[1]),
                ("september_release_sha256", PINS[RELEASE]),
                ("manifest_sha256", MANIFEST_SHA),
            ),
        )
        db.executemany("INSERT INTO works VALUES (?,?)", ((k, v[0]) for k, v in roster.items()))
        db.executemany(
            "INSERT INTO originals VALUES (?,?,?,?)",
            verify_originals(release, pairs, occurrences, status),
        )
        db.executemany("INSERT INTO pairs VALUES (?,?)", ((n, d) for n, _, d in pairs))
        db.executemany(
            "INSERT INTO sources VALUES (?,?,?)",
            ((n, d, s) for (n, _, d), roles in pairs.items() for s in sorted(roles)),
        )
        actual = db.execute("""SELECT doi,count(*),sum((status & 4)!=0),sum((status & 16)!=0),
                               sum((status & 64)!=0) FROM pairs JOIN originals USING(ordinal) GROUP BY doi""")
        counts = {r[0]: r[1:] for r in actual}
        for key, (_, expected) in roster.items():
            if counts.get(key, (0, 0, 0, 0)) != expected:
                raise ValueError(
                    f"{key} physical counts {counts.get(key)} differ from roster {expected}"
                )
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Output failed SQLite integrity check")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work", help="Build one indexed work, including all literal aliases")
    args = parser.parse_args()
    build(args.evidence, args.release, args.out, args.work)
