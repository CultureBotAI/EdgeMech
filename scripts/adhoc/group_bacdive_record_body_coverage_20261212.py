"""Measure the eligible September groups with record-cited resident bodies, 2026-12-12.

Inputs: the frozen content inventory, explicit locator bridge, v10 work-record
index, Task160 census and midnight native holdings on M1 and M5. Output: a
private one-original control or the complete source/predicate group counts.
"""

import argparse
import csv
import gzip
import io
import json
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pyarrow as pa
from bacdive_private_report_20261210 import publish
from index_bacdive_work_occurrences_20261212 import BRIDGE, ELIGIBLE, checked_parquet
from verify_bacdive_med_completeness_20261210 import checked_file, require

INVENTORY = "01a89d9db03cdd37b3e7d3483a16e8a3748fe1c60e1b356bf11d6f7790099a3c"
PINNED = {
    "records": (
        "bacdive-work-occurrence-index-20261212/verified/work-records.tsv.gz",
        "7838f9dee02536ab9b6a80574209e07fb10b909533c3aad1d94ba4a959d69dba",
    ),
    "census": (
        "task160-census-276-20261212/handoff/exact-767.tsv",
        "93834cda8355d650a6bd349b7e5b477bba0d1d5862f5bfd880b36e645aa1f902",
    ),
    "groups": (
        "source-predicate-coverage-767-20261212/full.json",
        "ac3592c56d145fd6786762da13dacfc59990f6f6b6231e71432d762e1c47cbdd",
    ),
    "m1": (
        "library-bacdive-availability-0000-20261212/m1-full.json",
        "9d0911410594a76d958fee1c10dfe6a0250590b8c07fd5bb87318fbe08251230",
    ),
    "m5": (
        "library-bacdive-availability-0000-20261212/m5-full.json",
        "50bdc07336ba684b0d36f1fd3093347befce698b18892ed0eb616b04916cf262",
    ),
}
PILOT = 6633012
DB_PAPER = "10.1099/ijsem.0.004332"


def read(root, key):
    name, digest = PINNED[key]
    return checked_file(root / name, digest)


def bodies(doc):
    return {
        doi
        for row in doc["objects"]
        if row["kind"] in {"pdf", "fulltext"} and row["state"] == "verified_local_bytes"
        for doi in row["matching_dois"]
    }


def citations(root):
    hosts = {name: json.loads(read(root, name)) for name in ("m1", "m5")}
    local, remote = (bodies(hosts[name]) for name in ("m1", "m5"))
    require(
        len(local) == 62 and len(remote) == 35 and remote <= local,
        "Unexpected resident body roster",
    )
    records = defaultdict(int)
    stream = io.StringIO(gzip.decompress(read(root, "records")).decode())
    for row in csv.DictReader(stream, delimiter="\t"):
        doi = row["doi"]
        host_mask = int(doi in local) | (int(doi in remote) << 1)
        records[int(row["bacdive_id"])] |= host_mask
        if doi != DB_PAPER:
            records[int(row["bacdive_id"])] |= host_mask << 2
    require(len(records) == 98450, "Unexpected work-record population")
    return pa.table({"id": list(records), "mask": list(records.values())}), {
        name: doc["finished"] for name, doc in hosts.items()
    }


def content(db, inventory, directory, parts):
    files = [checked_parquet(inventory / part["path"], part["sha256"], directory) for part in parts]
    db.read_parquet(files).create_view("release", replace=True)


def query(db, pilot):
    bounds = "WHERE row_number = ?" if pilot else ""
    db.execute(
        f"""CREATE OR REPLACE TEMP TABLE original AS
        SELECT row_number AS ordinal, min(bacdive_id) AS id, max(bacdive_id) AS last_id
        FROM bridge {bounds} GROUP BY row_number""",
        [PILOT] if pilot else [],
    )
    require(
        not db.execute("SELECT 1 FROM original WHERE id != last_id LIMIT 1").fetchall(),
        "An original has distinct BacDive record IDs",
    )
    db.execute("""CREATE OR REPLACE TEMP VIEW cited AS
        SELECT o.ordinal, o.id, r.primary_knowledge_source AS source, r.predicate,
               c.ordinal IS NOT NULL AS enrolled, w.mask
        FROM original o JOIN release r ON o.ordinal = r.row_number
        LEFT JOIN work w ON w.id = o.id LEFT JOIN census c ON c.ordinal = o.ordinal""")
    if pilot:
        identity = db.execute(
            "SELECT ordinal,id,source,predicate,enrolled,mask FROM cited"
        ).fetchall()
        require(
            len(identity) == 1
            and identity[0] == (PILOT, 2354, "infores:bacdive", "biolink:close_match", True, 5),
            "Pilot identity differs",
        )
    metrics = {
        "explicit_record": "true",
        "record_cites_work": "mask IS NOT NULL",
        "outside_census_citing_work": "mask IS NOT NULL AND NOT enrolled",
        "m1_body": "(mask & 1) > 0",
        "m5_body": "(mask & 2) > 0",
        "either_body": "(mask & 3) > 0",
        "m1_other_body": "(mask & 4) > 0",
        "m5_other_body": "(mask & 8) > 0",
        "either_other_body": "(mask & 12) > 0",
        "outside_census_m1_other_body": "(mask & 4) > 0 AND NOT enrolled",
        "outside_census_m5_other_body": "(mask & 8) > 0 AND NOT enrolled",
        "outside_census_either_other_body": "(mask & 12) > 0 AND NOT enrolled",
    }
    clauses = [
        f"count(*) FILTER (WHERE {condition}) AS {key}" for key, condition in metrics.items()
    ]
    rows = db.execute(
        "SELECT source,predicate,"
        + ",".join(clauses)
        + " FROM cited GROUP BY source,predicate ORDER BY source,predicate"
    ).fetchall()
    return {(r[0], r[1]): dict(zip(metrics, r[2:], strict=True)) for r in rows}


def encoded(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def run(args, directory):
    groups = json.loads(read(args.root, "groups"))
    entries = [line.split("\t") for line in read(args.root, "census").decode().splitlines()]
    inventory = json.loads(checked_file(args.inventory / "manifest.json", INVENTORY))
    bridge_rel, bridge_sha = BRIDGE
    bridge = json.loads(checked_file(args.root / bridge_rel, bridge_sha))
    scope_rel, scope_sha = ELIGIBLE
    scope = json.loads(checked_file(args.root / scope_rel, scope_sha))
    require(
        bridge["inventory_sha256"] == INVENTORY
        and bridge["sha256"] == scope["bridge_sha256"]
        and scope["graph_occurrences"]["excluded"]["any_explicit_locator"] == 0,
        "Explicit bridge and release scope differ",
    )
    parquet = checked_parquet(
        args.root / "bridge-full/locators.parquet", bridge["sha256"], directory
    )
    work, cutoffs = citations(args.root)
    with duckdb.connect(
        config={"threads": 2, "memory_limit": "800MB", "temp_directory": str(directory)}
    ) as db:
        db.read_parquet(parquet).create_view("bridge")
        db.register("work", work)
        db.register(
            "census",
            pa.table(
                {
                    "ordinal": [int(r[0]) for r in entries],
                    "urn": [r[1] for r in entries],
                    "digest": [r[2] for r in entries],
                }
            ),
        )
        part = inventory["partitions"][(PILOT - 1) // 20000]
        private_pilot = directory / "pilot"
        private_pilot.mkdir()
        content(db, args.inventory, private_pilot, [part])
        match = """SELECT count(*) FROM census c JOIN release r
                   ON r.row_number=c.ordinal AND r.occurrence_id=c.urn AND r.row_sha256=c.digest"""
        require(
            db.execute(match + " WHERE c.ordinal=?", [PILOT]).fetchone() == (1,),
            "Pilot census mismatch",
        )
        sample = query(db, True)
        pilot_counts = next(iter(sample.values()))
        control = encoded(
            dict(ordinal=PILOT, bacdive_id=2354, metrics=pilot_counts, holdings_cutoffs=cutoffs)
        )
        if args.pilot:
            publish(args.out / "pilot.json", control, allow_identical=True)
            return
        require(args.verified_pilot.read_bytes() == control, "Reopened pilot differs")
        content(db, args.inventory, directory, inventory["partitions"])
        require(db.execute(match).fetchone() == (len(entries),), "Physical census triple mismatch")
        require(query(db, True) == sample, "Full inventory does not reproduce pilot")
        measured = query(db, False)
    rows = []
    zero = dict.fromkeys(pilot_counts, 0)
    for row in groups["groups"]:
        pair = row["source"], row["predicate"]
        counts = measured.pop(pair, zero)
        require(
            counts["explicit_record"] <= row["eligible"]
            and counts["outside_census_citing_work"] <= row["outside_documented_or_reported"],
            "Record-linked population outside group bounds",
        )
        rows.append(
            dict(
                source=pair[0],
                predicate=pair[1],
                eligible=row["eligible"],
                documented=row["documented_or_reported"],
                authored=row["authored"],
                **counts,
            )
        )
    totals = {
        col: sum(r[col] for r in rows) for col in rows[0] if col not in {"source", "predicate"}
    }
    require(
        not measured
        and len(rows) == 229
        and totals["documented"] == len(entries) == 767
        and totals["eligible"] == 16044752
        and totals["explicit_record"] == 4385823
        and totals["record_cites_work"] == 4346068,
        "Group population mismatch",
    )
    report = dict(
        unit="distinct eligible release originals",
        holdings_cutoffs=cutoffs,
        database_article_excluded_from_other=DB_PAPER,
        totals=totals,
        groups=rows,
        scope="Explicit record-level citation context and exact native DOI holdings. "
        "An available body supplies no field-level attribution or assessor reading.",
    )
    publish(args.out / "groups.json", encoded(report), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "inventory", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out) as directory:
        run(args, Path(directory))
