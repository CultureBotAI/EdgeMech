"""Compare BacDive relation columns in the September and October releases for KG #431.

2026-12-10. Read the pinned graphs and September eligibility masks. Keep signed
predicates and exact, source-specific ordered triples. Write an aggregate JSON
plus a physical witness. Temporary counts use SQLite to bound resident memory.
"""

import argparse
import hashlib
import json
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from compare_gtdb_assembly_relations_20261210 import (
    ARCHIVE,
    MEMBER,
    OCT,
    OCT_EDGE,
    SEPT,
    SEPT_EDGE,
    october,
)
from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY, checked, eligibility
from prepare_bacdive_citation_20261208 import encoded, save_once

PILOT = 4_407_354
PILOT_SHA = "a10c072d613b10ec7f82b1f1fc820ec8d64d5aefa67f7ec29709f821c7b4fb1c"
SOURCE = b"infores:bacdive"
HEADER = [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"]


def scan_native(stream, visit):
    """Verify the entire physical member while visiting only native BacDive assertions."""
    header = stream.readline()
    if header.split(b"\t", 5)[:5] != HEADER:
        raise ValueError("Unexpected graph header")
    digest = hashlib.sha256(header)
    size, ordinal = len(header), 0
    for ordinal, line in enumerate(stream, 1):
        digest.update(line)
        size += len(line)
        if b"\tinfores:bacdive\t" not in line:
            continue
        subject, predicate, obj, relation, source, _ = line.split(b"\t", 5)
        if source == SOURCE and predicate.startswith((b"METPO:", b"MICRO:")):
            visit(ordinal, line, subject, predicate, obj, relation)
    return {"bytes": size, "rows": ordinal, "sha256": digest.hexdigest()}


def physical_row(ordinal, line, subject, predicate, obj, relation):
    return {
        "ordinal": ordinal,
        "row_sha256": hashlib.sha256(line).hexdigest(),
        "subject": subject.decode(),
        "predicate": predicate.decode(),
        "object": obj.decode(),
        "relation": relation.decode(),
        "source": SOURCE.decode(),
    }


class Comparison:
    def __init__(self, db, mask, full, pilot=PILOT):
        self.db, self.mask, self.full, self.pilot = db, mask, full, pilot
        self.pilot_key = None
        self.witness = {"september": None, "october": []}
        self.profiles = Counter()
        db.execute(
            "CREATE TABLE counts (spo BLOB PRIMARY KEY, predicate TEXT, "
            "sept INTEGER, sept_other INTEGER, oct INTEGER, oct_other INTEGER) WITHOUT ROWID"
        )

    def september(self, ordinal, line, subject, predicate, obj, relation):
        if not self.full and ordinal != self.pilot:
            return
        eligible = bool(self.mask[ordinal - 1])
        self.profiles[
            "september_eligible" if eligible else "september_excluded", predicate, relation
        ] += 1
        if not eligible:
            return
        key = b"\t".join((subject, predicate, obj))
        if ordinal == self.pilot:
            self.pilot_key = key
            self.witness["september"] = physical_row(
                ordinal, line, subject, predicate, obj, relation
            )
        self.db.execute(
            "INSERT INTO counts VALUES (?, ?, 1, ?, 0, 0) ON CONFLICT(spo) DO UPDATE SET "
            "sept = sept + 1, sept_other = sept_other + excluded.sept_other",
            (key, predicate.decode(), relation != predicate),
        )

    def october(self, ordinal, line, subject, predicate, obj, relation):
        key = b"\t".join((subject, predicate, obj))
        if not self.full and key != self.pilot_key:
            return
        self.profiles["october", predicate, relation] += 1
        if key == self.pilot_key:
            self.witness["october"].append(
                physical_row(ordinal, line, subject, predicate, obj, relation)
            )
        self.db.execute(
            "UPDATE counts SET oct = oct + 1, oct_other = oct_other + ? WHERE spo = ?",
            (relation != predicate, key),
        )

    def report(self):
        # Each group retains September multiplicity; October counts belong to
        # distinct triples, so duplicate September rows cannot multiply them.
        query = """
            SELECT predicate,
                CASE WHEN oct = 0 THEN 'absent'
                     WHEN oct_other = 0 THEN 'all_self'
                     WHEN oct_other = oct THEN 'none_self'
                     ELSE 'mixed' END AS outcome,
                COUNT(*) AS triples, SUM(sept) AS september_occurrences,
                SUM(sept_other) AS september_nonself_occurrences,
                SUM(oct) AS october_occurrences, SUM(oct_other) AS october_nonself_occurrences,
                SUM(CASE WHEN sept = 1 AND oct = 1 THEN 1 ELSE 0 END) AS one_to_one_triples
            FROM counts GROUP BY predicate, outcome ORDER BY predicate, outcome
        """
        cursor = self.db.execute(query)
        names = [c[0] for c in cursor.description]
        return {
            "cohort_by_predicate_and_october_relation": [
                dict(zip(names, row, strict=True)) for row in cursor
            ],
            "relation_profiles": [
                {
                    "population": pop,
                    "predicate": pred.decode(),
                    "relation": rel.decode(),
                    "occurrences": n,
                }
                for (pop, pred, rel), n in sorted(self.profiles.items())
            ],
            "witness": self.witness,
        }


def run(args):
    manifest = json.loads(checked(args.release / "manifest.json", SEPT))
    mask, first, last, scope = eligibility(args.scope, None)
    if (first, last, scope["release_manifest_sha256"], scope["edge_member_sha256"]) != (
        1,
        17_637_435,
        SEPT,
        SEPT_EDGE,
    ):
        raise ValueError("Different release or selection")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as scratch:
        db = sqlite3.connect(Path(scratch) / "cohort.sqlite")
        try:
            comparison = Comparison(db, mask, args.full)
            with (args.release / MEMBER).open("rb") as stream:
                actual = scan_native(stream, comparison.september)
            if actual != manifest["members"][MEMBER] or actual["sha256"] != SEPT_EDGE:
                raise ValueError("Different September member")
            if (
                comparison.witness["september"] is None
                or comparison.witness["september"]["row_sha256"] != PILOT_SHA
            ):
                raise ValueError("Different H-12 witness")
            october(args.october, comparison.october, scanner=scan_native)
            report = comparison.report()
        finally:
            db.close()
    return {
        "format": "edgemech-bacdive-native-relation-comparison/v1",
        "mode": "full" if args.full else "canary",
        "september_manifest_sha256": SEPT,
        "september_edge_sha256": SEPT_EDGE,
        "scope_manifest_sha256": SCOPE,
        "scope_replay_sha256": SCOPE_REPLAY,
        "october_archive_sha256": ARCHIVE,
        "october_manifest_sha256": OCT,
        "october_edge_sha256": OCT_EDGE,
        "review_credit": {"individual": 0, "calibration": 0, "production": 0},
        **report,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("release", "scope", "october", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--canary", action="store_true")
    mode.add_argument("--full", action="store_true")
    args = parser.parse_args()
    data = encoded(run(args))
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Persisted comparison differs")
    print(hashlib.sha256(data).hexdigest(), args.out)
