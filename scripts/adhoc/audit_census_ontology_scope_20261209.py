"""Audit release occurrences against ontology keys and historical candidate IDs (2026-12-09).

For the EdgeMech full-review continuation after PR 299. Inputs are frozen M5
census partitions, release member, ontology keys and the historical candidate
ledger. The exclusive JSON output contains counts and provenance only.
"""

import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import duckdb

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
ONTOLOGY_KEYS = "c5fc7f5fd88f85b4fe70fb87c690884125b348b72d084cdb1a5b398fa031ebc0"
CANDIDATES = "32522e9a12210217a15cbf17e6ef1be75234140480d010701a5abf7229cd56be"
KEY_COLUMNS = ("subject", "predicate", "object", "primary_knowledge_source")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify(path, expected):
    check(digest(path) == expected, f"SHA-256 mismatch for {path}")


def counts(connection, paths, header):
    # Decode only the four frozen key fields. A row from another transform
    # can share an ontology tuple, so the label deliberately describes a match.
    projections = ", ".join(
        f"fields[{header.index(column) + 1}] AS {column}" for column in KEY_COLUMNS
    )
    query = f"""
        WITH fields AS (
            SELECT occurrence_id, string_split(decode(source_row), chr(9)) AS fields
            FROM read_parquet(?)
        ), source AS (
            SELECT occurrence_id, {projections}, len(fields) AS width FROM fields
        )
        SELECT source.predicate, k.subject IS NOT NULL AS ontology_tuple_match,
               p.primary_knowledge_source IS NOT NULL AS ontology_source_name_match,
               source.primary_knowledge_source = '' AS empty_source_name,
               count(*) AS occurrences,
               count(*) FILTER (WHERE width != ? OR source.subject = ''
                   OR source.predicate = '' OR source.object = '') AS malformed,
               list(c.id) FILTER (WHERE c.id IS NOT NULL) AS candidates
        FROM source
        LEFT JOIN ontology_keys k USING (subject, predicate, object, primary_knowledge_source)
        LEFT JOIN ontology_sources p USING (primary_knowledge_source)
        LEFT JOIN candidates c ON source.occurrence_id = c.id
        GROUP BY ALL ORDER BY 1, 2, 3, 4
    """
    populations = Counter()
    prior_candidates = Counter()
    matched = set()
    # Keep file handles bounded even under macOS's stock soft descriptor limit.
    # Joins run over immutable, verified keys. Only the counters accumulate.
    for offset in range(0, len(paths), 16):
        rows = connection.execute(query, [paths[offset:offset + 16], len(header)]).fetchall()
        for predicate, exact, by_name, empty, total, malformed, ids in rows:
            check(not malformed, "Malformed source row")
            ids = ids or []
            check(len(ids) == len(set(ids)) and not matched.intersection(ids),
                  "A prior candidate occurrence identity appears more than once")
            matched.update(ids)
            key = predicate, exact, by_name, empty
            populations[key] += total
            prior_candidates[key] += len(ids)
    bins = []
    for key, total in sorted(populations.items()):
        predicate, exact, by_name, empty = key
        bins.append(dict(predicate=predicate, ontology_tuple_match=exact,
                         ontology_source_name_match=by_name, missing_source_name=empty,
                         occurrences=total, candidate_ids_seen=prior_candidates[key]))
    return bins, matched


def run(args):
    manifest_path = args.census / "census-manifest.json"
    verify(manifest_path, CENSUS)
    manifest = json.loads(manifest_path.read_bytes())
    source = manifest["source"]
    original_path = args.census / "source-manifest.json"
    verify(original_path, source["manifest_sha256"])
    member = json.loads(original_path.read_bytes())["members"][source["edge_member"]]
    check(member["sha256"] == source["edge_member_sha256"]
          and member["rows"] == source["selected_rows"] == source["source_rows"]
          and source["complete_export"], "Incomplete source binding")
    check(args.member.stat().st_size == member["bytes"], "Release member size mismatch")
    with args.member.open("rb") as stream:
        check(stream.readline() == bytes.fromhex(source["header_hex"]), "Release header mismatch")
    verify(args.keys, ONTOLOGY_KEYS)
    verify(args.candidates, CANDIDATES)
    ledger = json.loads(args.candidates.read_bytes())["candidate_union_ids"]
    check(len(ledger) == len(set(ledger)) == 1287, "Invalid retained candidate ID set")
    parts = manifest["partitions"]
    next_row = 1
    for part in parts:
        check(part["first_row"] == next_row and part["last_row"] == next_row + part["rows"] - 1
              and part["rows"] > 0, "Census partition discontinuity")
        next_row += part["rows"]
    check(next_row - 1 == member["rows"], "Source and partition counts disagree")
    binding = dict(census_manifest_sha256=CENSUS, ontology_keys_sha256=ONTOLOGY_KEYS,
                   candidate_ledger_sha256=CANDIDATES, member_sha256=member["sha256"],
                   source_manifest_sha256=source["manifest_sha256"],
                   helper_sha256=digest(Path(__file__)))
    if args.mode == "plan":
        print(json.dumps(dict(inputs=binding, census_occurrences=member["rows"],
                              declared_partitions=len(parts), candidate_ids=len(ledger)), indent=2))
        return
    check(args.output is not None and not args.output.exists(), "Specify a fresh output path")
    selected = parts[:1] if args.mode == "canary" else parts
    if args.mode == "full":
        check(args.canary is not None, "Full scan requires the verified one-partition report")
        prior = json.loads(args.canary.read_bytes())
        check(prior["mode"] == "canary" and prior["inputs"] == binding
              and prior["occurrences"] == parts[0]["rows"] and prior["partitions"] == 1,
              "Canary differs from the current input bindings")
        verify(args.member, member["sha256"])
    paths = []
    for part in selected:
        path = args.census / part["path"]
        check(path.stat().st_size == part["bytes"], "Partition size mismatch")
        verify(path, part["sha256"])
        paths.append(str(path))
    with duckdb.connect(config={"threads": 2, "memory_limit": "1400MB",
                                "max_temp_directory_size": "0B"}) as connection:
        connection.execute("CREATE TEMP TABLE ontology_keys AS SELECT subject, predicate, "
                           "object, primary_knowledge_source FROM read_parquet(?)", [str(args.keys)])
        key_rows, unique_keys, incomplete = connection.execute(
            "SELECT count(*), count(DISTINCT (subject, predicate, object, primary_knowledge_source)), "
            "count(*) FILTER (WHERE coalesce(subject,'')='' OR coalesce(predicate,'')='' "
            "OR coalesce(object,'')='' OR coalesce(primary_knowledge_source,'')='') FROM ontology_keys"
        ).fetchone()
        check(key_rows == unique_keys and incomplete == 0, "Invalid ontology exclusion keys")
        connection.execute("CREATE TEMP TABLE ontology_sources AS "
                           "SELECT DISTINCT primary_knowledge_source FROM ontology_keys")
        connection.execute("CREATE TEMP TABLE candidates AS SELECT unnest(?::VARCHAR[]) AS id", [ledger])
        bins, seen = counts(connection, paths, source["header"])
    total = sum(row["occurrences"] for row in bins)
    check(total == sum(part["rows"] for part in selected), "Occurrence count mismatch")
    excluded = sum(row["occurrences"] for row in bins if row["ontology_tuple_match"])
    seen_excluded = sum(row["candidate_ids_seen"] for row in bins if row["ontology_tuple_match"])
    result = dict(
        mode=args.mode, inputs=binding, partitions=len(selected), occurrences=total,
        partitions_verified_by_sha256=len(paths), release_member_rehashed=args.mode == "full",
        ontology_keys=key_rows, ontology_tuple_matches=excluded, remaining=total-excluded,
        candidate_ids=len(ledger), candidate_ids_seen=len(seen), candidate_ids_unobserved=len(set(ledger)-seen),
        historical_candidates_in_remaining_scope=len(seen)-seen_excluded,
        historical_candidates_in_exclusions=seen_excluded,
        by_predicate=bins, baseline_qualified=False, scientific_reviews_awarded=0,
        interpretation="Four-field tuple equality is not exclusive generating provenance. "
                       "The historical candidate list has no frozen A/B or review-credit semantics.",
    )
    if args.mode == "full":
        result["canary_sha256"] = digest(args.canary)
    payload = (json.dumps(result, indent=2) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=args.output.parent) as temporary:
        temporary.write(payload)
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, args.output)
    check(args.output.read_bytes() == payload, "Report readback failed")
    print(f"{args.output} {digest(args.output)} {total} occurrences")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("plan", "canary", "full"), required=True)
    for name in ("census", "member", "keys", "candidates"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--canary", type=Path)
    run(parser.parse_args())
