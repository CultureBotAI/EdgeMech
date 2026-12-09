"""Write a private release witness for each retained BacDive paper DOI mention, 2026-12-09.

Inputs: pinned catalogue, locator bridge, selected release scope and original census.
Outputs: mentions.parquet, witnesses.parquet and manifest.json in a private directory.
The selected release row supplies an identifier link, never a judgment about the paper.
"""

import argparse
import hashlib
import json
import os
import tempfile
from bisect import bisect_left
from collections import Counter
from contextlib import closing
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import CENSUS, SCOPE, checked, locate, open_lookup
from prepare_bacdive_citation_20261208 import digest, encoded
from summarize_bacdive_locator_join_20261209 import (
    CATALOG,
    CATALOG_READBACK,
    MEMBER,
    PHASES,
    RAW,
    RELEASE,
)

ELIGIBLE = "dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24"
BRIDGE = PHASES["full"]["parquet"]
PILOT = "10.1099/ijsem.0.000893"
ROLES = ("reference_doi", "bibliography_doi")
S = pa.string()
N = pa.int64()
RECORD = [("record_index", N), ("bacdive_id", N)]
POINTER = [
    ("release_ordinal", N),
    ("occurrence_id", S),
    ("row_sha256", S),
    ("locator_role", S),
    ("locator_token_index", N),
    ("locator_token", S),
    ("locator_start_char", N),
    ("locator_end_char", N),
]
DOI = [
    ("pointer", S),
    ("role", S),
    ("raw_token", S),
    ("normalized_doi", S),
    ("start_char", N),
    ("end_char", N),
    ("reference_pointer", S),
    ("reference_id", S),
    ("raw_reference_id_json", S),
]
WITNESSES = pa.schema(RECORD + POINTER)
MENTIONS = pa.schema(RECORD + DOI + POINTER)
SOURCE_ORDER = "d.record_index,d.pointer,d.start_char,d.end_char,d.raw_token,d.role"
SOURCE_ROWS = """
SELECT d.record_index,r.bacdive_id,d.pointer,d.role,d.raw_token,d.normalized_doi,d.start_char,d.end_char,
       d.reference_pointer,d.reference_id,e.raw_reference_id
FROM doi_occurrences d JOIN records r USING(record_index)
LEFT JOIN reference_entries e ON e.record_index=d.record_index AND e.reference_id IS d.reference_id
                             AND e.pointer=d.reference_pointer
WHERE d.role IN ('reference_doi','bibliography_doi')
"""
BEST = """
WITH candidates AS (
SELECT l.bacdive_id,
       arg_min(struct_pack(n:=l.row_number, oid:=l.occurrence_id, role:=l.locator_role),
               struct_pack(p:=CASE l.locator_role WHEN 'subject' THEN 0 WHEN 'publications' THEN 1 ELSE 2 END,
                           n:=l.row_number)) AS preferred
FROM locators l JOIN targets t USING(bacdive_id)
GROUP BY l.bacdive_id
) SELECT bacdive_id, preferred FROM candidates ORDER BY preferred.n, bacdive_id
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hashed_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def source_rows(db, doi):
    query = SOURCE_ROWS + (" AND d.normalized_doi=?" if doi else "") + " ORDER BY " + SOURCE_ORDER
    return db.execute(query, (doi,) if doi else ())


def record_selection(db, doi):
    if doi:
        return db.execute(
            """SELECT DISTINCT r.record_index,r.bacdive_id FROM records r JOIN doi_occurrences d
                         USING(record_index) WHERE d.role IN ('reference_doi','bibliography_doi')
                         AND d.normalized_doi=? ORDER BY r.record_index""",
            (doi,),
        ).fetchall()
    return db.execute(
        "SELECT record_index,bacdive_id FROM records ORDER BY record_index"
    ).fetchall()


def bridge_authorities(args):
    manifest = args.bridge.parent / "manifest.json"
    raw = manifest.read_bytes()
    require(digest(raw) in PHASES["full"]["manifests"], "Unregistered full locator manifest")
    bridge = json.loads(raw)
    records = json.loads(checked(args.eligible, ELIGIBLE))
    require(
        bridge["sha256"] == records["bridge_sha256"] == BRIDGE
        and records["scope_manifest_sha256"] == SCOPE
        and records["catalog_sha256"] == CATALOG
        and bridge["release_manifest_sha256"] == records["release_manifest_sha256"] == RELEASE
        and bridge["edge_member_sha256"] == records["edge_member_sha256"] == MEMBER
        and records["phase"] == "full"
        and records["graph_occurrences"]["excluded"]["any_explicit_locator"] == 0
        and bridge["counts"]["matched_rows"]
        == records["graph_occurrences"]["eligible"]["any_explicit_locator"]
        and bridge["counts"]["locator_rows"] == sum(records["locator_tokens"]["eligible"].values()),
        "The bridge is not entirely covered by the frozen eligible scope",
    )
    return digest(raw)


def select_witnesses(bridge, ids):
    parquet = pq.ParquetFile(pa.BufferReader(checked(bridge, BRIDGE)))
    stream = pa.RecordBatchReader.from_batches(
        parquet.schema_arrow, parquet.iter_batches(batch_size=65536)
    )
    with closing(duckdb.connect(config={"threads": 1, "memory_limit": "384MB"})) as con:
        con.register("locators", stream)
        con.register("targets", pa.table({"bacdive_id": sorted(set(ids))}))
        return con.execute(BEST).fetchall()


def witness_token(raw, header, strain, role):
    accepted, _ = locate(raw, header)
    matches = [
        r["token_index"]
        for r in accepted
        if r["release_field"] == role and r["bacdive_id"] == strain
    ]
    require(bool(matches), "Selected source field has no such BacDive ID")
    position = min(matches)
    value = raw.decode().removesuffix("\n").removesuffix("\r").split("\t")[header.index(role)]
    tokens = value.split("|") if role == "publications" else [value]
    piece = tokens[position]
    offset = sum(len(t) + 1 for t in tokens[:position])
    token = piece.strip(" ") if role == "publications" else piece
    start = offset + len(piece) - len(piece.lstrip(" "))
    return position, token, start, start + len(token)


def rebind(reader, n, oid, strain, role):
    part = bisect_left(reader.ends, n)
    table, bitmap = reader.shard(part)
    index = n - reader.census["partitions"][part]["first_row"]
    require(
        0 <= index < len(table) and bitmap[index // 8] & (1 << (index % 8)), "Ineligible witness"
    )
    row = table.slice(index, 1).to_pylist()[0]
    raw = row["source_row"]
    sha = digest(raw)
    expected = occurrence_id(
        manifest_sha256=RELEASE,
        member="merged-kg_edges.tsv",
        member_sha256=MEMBER,
        row_number=n,
        row_sha256=sha,
    )
    require(
        (row["row_number"], row["row_sha256"], row["occurrence_id"]) == (n, sha, expected)
        and oid == expected,
        "Witness occurrence or original row digest mismatch",
    )
    return (n, oid, sha, role, *witness_token(raw, reader.census["source"]["header"], strain, role))


def rows_with_witness(source, witnesses):
    for row in source:
        witness = witnesses.get(row[1])
        require(witness is not None, "Raw strain has no eligible original witness")
        yield (*row, *witness)


def write_parquet(path, schema, rows):
    names = schema.names
    count = 0
    with pq.ParquetWriter(path, schema, compression="zstd") as writer:
        batch = []
        for row in rows:
            batch.append(dict(zip(names, row, strict=True)))
            if len(batch) == 8192:
                writer.write_table(pa.Table.from_pylist(batch, schema=schema))
                count += len(batch)
                batch.clear()
        if batch:
            writer.write_table(pa.Table.from_pylist(batch, schema=schema))
            count += len(batch)
    path.chmod(0o600)
    return count


def verify_saved(path, schema, expected):
    persisted = pq.ParquetFile(path)
    require(persisted.schema_arrow == schema, "Persisted Parquet schema differs")
    names = schema.names
    role_counts, keys = Counter(), set()
    count = 0
    eof = object()
    for chunk in persisted.iter_batches(batch_size=8192):
        for row in chunk.to_pylist():
            reference = next(expected, eof)
            require(
                reference is not eof and tuple(row[name] for name in names) == reference,
                "A saved row, its multiplicity, or a DOI/locator role differs",
            )
            count += 1
            if "normalized_doi" in row:
                role_counts[row["role"]] += 1
                keys.add(row["normalized_doi"])
            else:
                role_counts[row["locator_role"]] += 1
    require(
        next(expected, eof) is eof and count == persisted.metadata.num_rows,
        "Incomplete persisted rows",
    )
    return {
        "rows": count,
        "role_counts": dict(role_counts),
        "distinct_doi_keys": len(keys),
        "sha256": hashed_file(path),
    }


def produce(args, stage):
    bridge_manifest = bridge_authorities(args)
    key = PILOT if args.phase == "pilot" else None
    with open_lookup(args.census, args.scope, args.catalog, args.catalog_readback) as reader:
        records = record_selection(reader.db, key)
        preferred = select_witnesses(args.bridge, (strain for _, strain in records))
        resolved = {
            strain: rebind(reader, row["n"], row["oid"], strain, row["role"])
            for strain, row in preferred
        }
        require(
            set(resolved) == {strain for _, strain in records}, "Unwitnessed eligible raw strain"
        )
        witness_file, mentions_file = stage / "witnesses.parquet", stage / "mentions.parquet"
        write_parquet(witness_file, WITNESSES, rows_with_witness(records, resolved))
        write_parquet(
            mentions_file, MENTIONS, rows_with_witness(source_rows(reader.db, key), resolved)
        )
        witnesses = verify_saved(witness_file, WITNESSES, rows_with_witness(records, resolved))
        mentions = verify_saved(
            mentions_file, MENTIONS, rows_with_witness(source_rows(reader.db, key), resolved)
        )
    require(
        witnesses["rows"] == (4 if key else 99392)
        and mentions["role_counts"]
        == (
            {"reference_doi": 1, "bibliography_doi": 4}
            if key
            else {"reference_doi": 173899, "bibliography_doi": 57456}
        )
        and mentions["distinct_doi_keys"] == (1 if key else 84671),
        "Unexpected fixed source coverage",
    )
    return {
        "phase": args.phase,
        "doi_filter": key,
        "witnesses": witnesses,
        "mentions": mentions,
        "witness_rule": "first subject, else first publications, else first object; lowest matching field token on that row",
        "release_manifest_sha256": RELEASE,
        "release_edge_member_sha256": MEMBER,
        "scope_sha256": SCOPE,
        "census_sha256": CENSUS,
        "raw_bacdive_sha256": RAW,
        "catalog_sha256": CATALOG,
        "catalog_readback_sha256": CATALOG_READBACK,
        "locator_bridge_sha256": BRIDGE,
        "locator_bridge_manifest_sha256": bridge_manifest,
        "eligibility_join_sha256": ELIGIBLE,
        "source_scope": "original typed DOI mentions with an explicit record-level released locator",
        "scientific_review_credit": 0,
        "production_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("pilot", "full"), required=True)
    for key in ("census", "scope", "catalog", "catalog-readback", "bridge", "eligible", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists() and not args.output.is_symlink(), "Destination already exists")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        dir=args.output.parent, prefix=".doi-mention-witness-"
    ) as root:
        stage = Path(root) / "output"
        stage.mkdir(mode=0o700)
        value = produce(args, stage)
        manifest = encoded(value)
        (stage / "manifest.json").write_bytes(manifest)
        (stage / "manifest.json").chmod(0o600)
        os.rename(stage, args.output)
    require(
        (args.output / "manifest.json").read_bytes() == manifest, "Final manifest readback failed"
    )
    for key in ("mentions", "witnesses"):
        require(
            hashed_file(args.output / (key + ".parquet")) == value[key]["sha256"],
            "Final file readback failed",
        )
    print(digest(manifest), value["mentions"], value["witnesses"])


if __name__ == "__main__":
    main()
