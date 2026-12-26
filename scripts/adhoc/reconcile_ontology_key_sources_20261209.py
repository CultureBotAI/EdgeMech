"""Explain the M1/M5 scope-count discrepancy for the post-PR299 audit (2026-12-09).

Compare loose M1 transform TSVs to the pinned M5 key table. Join only the
symmetric difference to the frozen release census; write one private aggregate.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import duckdb
from audit_census_ontology_scope_20261209 import (
    CANDIDATES,
    CENSUS,
    FIELDS_SQL,
    KEY_COLUMNS,
    ONTOLOGY_KEYS,
    check,
    digest,
    transform_keys,
    validate_keys,
    verify,
)


def reconcile(args):
    manifest_path = args.census / "census-manifest.json"
    verify(manifest_path, CENSUS)
    verify(args.keys, ONTOLOGY_KEYS)
    verify(args.candidates, CANDIDATES)
    files = sorted(path for folder in ("ontologies", "ontologies_stubs")
                   for path in (args.transforms / folder).glob("*_edges.tsv"))
    check(len(files) == 18, "Expected eighteen historical transform files")
    binding = dict(census_manifest_sha256=CENSUS, m5_keys_sha256=ONTOLOGY_KEYS,
                   audit_sha256=digest(Path(__file__).with_name("audit_census_ontology_scope_20261209.py")),
                   candidates_sha256=CANDIDATES, helper_sha256=digest(Path(__file__)),
                   m1_transform_sha256={str(path.relative_to(args.transforms)): digest(path)
                                        for path in files})
    manifest = json.loads(manifest_path.read_bytes())
    parts = manifest["partitions"]
    if args.canary:
        prior = json.loads(args.canary.read_bytes())
        check(prior["mode"] == "canary" and prior["inputs"] == binding
              and prior["scanned_occurrences"] == parts[0]["rows"],
              "Canary and current input bindings differ")
    else:
        parts = parts[:1]
    check(not args.output.exists(), "A new output path is required")
    columns = ", ".join(KEY_COLUMNS)
    header = manifest["source"]["header"]
    fields = ", ".join(f"f[{header.index(key) + 1}] AS {key}" for key in KEY_COLUMNS)
    ledger_ids = json.loads(args.candidates.read_bytes())["candidate_union_ids"]
    check(all(isinstance(i, str) and i for i in ledger_ids) and
          len(ledger_ids) == len(set(ledger_ids)), "Invalid historical candidate IDs")
    populations = Counter()
    histories = Counter()
    with duckdb.connect(config={"threads": 2, "memory_limit": "1500MB",
                                "max_temp_directory_size": "0B"}) as db:
        transform_keys(db, files, "m1")
        db.execute(f"CREATE TEMP TABLE m5 AS SELECT {columns} FROM read_parquet(?)", [str(args.keys)])
        validate_keys(db, "m1")
        validate_keys(db, "m5")
        db.execute(f"CREATE TEMP TABLE differences AS SELECT {columns}, "
                   "CASE WHEN m1.subject IS NULL THEN 'm5_only' ELSE 'm1_only' END AS key_source "
                   f"FROM m1 FULL OUTER JOIN m5 USING ({columns}) "
                   "WHERE m1.subject IS NULL OR m5.subject IS NULL")
        key_counts = dict(db.execute("SELECT key_source, count(*) FROM differences GROUP BY 1").fetchall())
        db.execute("CREATE TEMP TABLE historical AS SELECT unnest(?::VARCHAR[]) AS id", [ledger_ids])
        for offset in range(0, len(parts), 16):
            paths = []
            for part in parts[offset:offset + 16]:
                path = args.census / part["path"]
                verify(path, part["sha256"])
                paths.append(str(path))
            # Check every row, including those that will not match either key set.
            total, malformed = db.execute(
                f"SELECT count(*), count(*) FILTER (WHERE len({FIELDS_SQL}) IS DISTINCT FROM ?) "
                "FROM read_parquet(?)", [len(header), paths],
            ).fetchone()
            check(not malformed and total == sum(p["rows"] for p in parts[offset:offset + 16]),
                  "Malformed census rows or partition count mismatch")
            rows = db.execute(
                f"WITH parsed AS (SELECT {fields}, occurrence_id FROM "
                f"(SELECT {FIELDS_SQL} AS f, occurrence_id "
                "FROM read_parquet(?))) SELECT primary_knowledge_source, predicate, key_source, "
                "count(*), count(id) FROM parsed "
                f"JOIN differences USING ({columns}) LEFT JOIN historical ON id=occurrence_id GROUP BY ALL",
                [paths],
            ).fetchall()
            for source, predicate, side, occurrences, historical in rows:
                key = source, predicate, side
                populations[key] += occurrences
                histories[key] += historical
    groups = [dict(source=name, predicate=predicate, key_source=side, occurrences=total,
                   historical_candidate_occurrences=histories[name, predicate, side])
              for (name, predicate, side), total in sorted(populations.items())]
    result = dict(mode="full" if args.canary else "canary", inputs=binding,
                  partitions=len(parts), scanned_occurrences=sum(part["rows"] for part in parts),
                  distinct_transform_keys_in_symmetric_difference=key_counts,
                  release_occurrences_matching_difference=groups,
                  generating_transform_version_established=False, review_credit=0)
    if args.canary:
        result["canary_sha256"] = digest(args.canary)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    check(json.loads(args.output.read_bytes()) == result, "Report readback failed")
    print(args.output, digest(args.output), result["scanned_occurrences"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "keys", "candidates", "transforms", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--canary", type=Path)
    reconcile(parser.parse_args())
