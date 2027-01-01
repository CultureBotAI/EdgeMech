"""Check candidate occurrence triples against frozen release rows and the BacDive bridge.

Reads the candidate TSV, authenticated eligibility report, bridge Parquet and release
partitions for EdgeMech #321 (2026-12-12). Prints a JSON audit; no source is modified.
"""

import argparse
import hashlib
import json
from pathlib import Path

import duckdb


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(a):
    if digest(a.eligibility) != a.eligibility_sha256 or digest(a.release) != a.release_sha256:
        raise ValueError("Release or eligibility manifest digest mismatch")
    eligible = json.loads(a.eligibility.read_text())
    release = json.loads(a.release.read_text())
    if (
        eligible["graph_occurrences"]["excluded"]["any_explicit_locator"] != 0
        or eligible["release_manifest_sha256"] != a.release_sha256
        or eligible["edge_member_sha256"] != release["members"]["merged-kg_edges.tsv"]["sha256"]
        or digest(a.bridge) != eligible["bridge_sha256"]
    ):
        raise ValueError("Bridge or eligibility belongs to another scope")
    with duckdb.connect() as db:
        db.execute(
            """CREATE TEMP TABLE candidate AS
            SELECT record::BIGINT AS record,ordinal::BIGINT AS ordinal,occurrence_id,row_sha256
            FROM read_csv(?,header=true,delim='\t',quote='',escape='',all_varchar=true)""",
            [str(a.candidates)],
        )
        n, unique_pairs, ordinals, triples = db.execute(
            """SELECT count(*), count(DISTINCT (record,ordinal)), count(DISTINCT ordinal),
                      count(DISTINCT (ordinal,occurrence_id,row_sha256)) FROM candidate"""
        ).fetchone()
        missing = db.execute(
            """SELECT count(*) FROM candidate c ANTI JOIN read_parquet(?) b
            ON (c.record,c.ordinal,c.occurrence_id)=(b.bacdive_id,b.row_number,b.occurrence_id)""",
            [str(a.bridge)],
        ).fetchone()[0]
        if not n or n != unique_pairs or ordinals != triples or missing:
            raise ValueError("Duplicate, empty or physically unbridged candidate")
        db.execute(
            """SELECT p.row_number,p.row_sha256,p.source_row FROM
            (SELECT DISTINCT ordinal,occurrence_id,row_sha256 FROM candidate) c
            JOIN read_parquet(?) p
            ON (c.ordinal,c.occurrence_id,c.row_sha256)=(p.row_number,p.occurrence_id,p.row_sha256)""",
            [a.partitions],
        )
        seen = set()
        while batch := db.fetchmany(2048):
            for ordinal, expected, raw in batch:
                if ordinal in seen or hashlib.sha256(raw).hexdigest() != expected:
                    raise ValueError("Duplicate or inconsistent frozen row")
                seen.add(ordinal)
        if len(seen) != ordinals:
            raise ValueError("Missing physical original")
        return {
            "candidate_record_ordinal_pairs": n,
            "physical_originals": ordinals,
            "unbridged": missing,
            "release_manifest_sha256": a.release_sha256,
            "eligibility_sha256": a.eligibility_sha256,
            "bridge_sha256": eligible["bridge_sha256"],
            "candidates_sha256": digest(a.candidates),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["candidates", "eligibility", "release", "bridge"]:
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ["partitions", "eligibility-sha256", "release-sha256"]:
        parser.add_argument("--" + key, required=True)
    print(json.dumps(verify(parser.parse_args()), indent=2, sort_keys=True))
