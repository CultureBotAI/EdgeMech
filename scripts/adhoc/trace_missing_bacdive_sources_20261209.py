"""Trace source/predicate counts for 769 unmatched BacDive IDs (EdgeMech, 2026-12-09).

Inputs are the joined catalogue summary, release inventory and locator Parquet.
Save a private aggregate receipt. Omit --canary to trace all 1,171 occurrences.
"""

import argparse
import hashlib
import json
from contextlib import closing
from pathlib import Path

import duckdb
import pyarrow as pa
from bridge_release_bacdive_locators_20261209 import PIN, digest
from prepare_bacdive_citation_20261208 import save_once


def trace(manifest, bridge, summary, output, canary):
    inventory = json.loads(manifest.read_bytes())
    recap = json.loads(summary.read_bytes())
    if digest(manifest) != PIN or digest(bridge) != recap["locator_sha256"]:
        raise ValueError("Input digest mismatch")
    selected = [x for x in recap["unresolved_strains"] if not canary or x["bacdive_id"] == 176393]
    expected = sum(x["graph_occurrences"] for x in selected)
    if (len(selected), expected) != ((1, 1) if canary else (769, 1171)):
        raise ValueError("Unexpected unresolved strain or release occurrence count")
    paths = [str(manifest.parent / p["path"]) for p in inventory["partitions"]]
    with closing(duckdb.connect()) as db:
        db.execute("SET threads=2")
        db.register("missing", pa.table({"strain": [x["bacdive_id"] for x in selected]}))
        result = db.execute("""
            WITH locators AS (
                SELECT DISTINCT b.row_number, b.occurrence_id, b.bacdive_id
                FROM read_parquet(?) b JOIN missing m ON b.bacdive_id=m.strain
            )
            SELECT i.primary_knowledge_source, i.predicate, count(*) AS occurrences,
                   count(DISTINCT l.bacdive_id) AS distinct_strains
            FROM read_parquet(?) i JOIN locators l USING (row_number, occurrence_id)
            GROUP BY i.primary_knowledge_source, i.predicate
            ORDER BY occurrences DESC, i.primary_knowledge_source, i.predicate
        """, [str(bridge), paths])
        columns = [col[0] for col in result.description]
        groups = [dict(zip(columns, row, strict=True)) for row in result.fetchall()]
    if sum(group["occurrences"] for group in groups) != expected:
        raise ValueError("Unaccounted release occurrences")
    report = {"selected_strains": len(selected), "occurrences": expected, "groups": groups,
              "inventory_sha256": PIN, "join_summary_sha256": hashlib.sha256(summary.read_bytes()).hexdigest()}
    save_once(output, (json.dumps(report, sort_keys=True) + "\n").encode())
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "bridge", "summary", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--canary", action="store_true")
    print(json.dumps(trace(**vars(parser.parse_args())), sort_keys=True))
