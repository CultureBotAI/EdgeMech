"""Map frozen release occurrence keys to explicit BacDive record locators, 2026-12-09.

EdgeMech DOI preparation. Input is the pinned content inventory. Outputs are a
private Parquet multiset and a manifest. This does not assign scientific evidence.
"""

import argparse
import hashlib
import json
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

PIN = "01a89d9db03cdd37b3e7d3483a16e8a3748fe1c60e1b356bf11d6f7790099a3c"
ENDPOINT = r"^kgmicrobe[.]strain:bacdive_([1-9][0-9]*)$"
PUBLICATION = r"^https://bacdive[.]dsmz[.]de/strain/([1-9][0-9]*)$"
ROLES = ("subject", "object", "publications")
SCHEMA = pa.schema(
    [
        ("occurrence_id", pa.string()),
        ("row_number", pa.int64()),
        ("bacdive_id", pa.int64()),
        ("locator_role", pa.string()),
    ]
)
JOIN = """SELECT l.occurrence_id, l.row_number, l.locator_role, l.bacdive_id,
       r.record_index, d.pointer, d.normalized_doi
FROM locators AS l
LEFT JOIN records AS r ON r.bacdive_id = l.bacdive_id
LEFT JOIN doi_occurrences AS d ON d.record_index = r.record_index
WHERE l.occurrence_id = ?"""


def digest(path):
    with path.open("rb") as reader:
        return hashlib.file_digest(reader, "sha256").hexdigest()


def validate_input(connection, source, first, last):
    # Exact canonical JSON of the versioned kg_microbe_curation occurrence_id.
    # DuckDB JSON-escapes pinned inputs and formats the row number as an integer.
    prefix = (
        json.dumps(
            {
                "contract": "kg-microbe-curation/v1",
                "kind": "occurrence",
                "payload": {
                    "manifest_sha256": source["manifest_sha256"],
                    "member": source["edge_member"],
                    "member_sha256": source["edge_member_sha256"],
                },
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )[:-2]
        + ',"row_number":'
    )
    query = """
        SELECT count(*), count(DISTINCT row_number), min(row_number), max(row_number),
          count(*) FILTER (WHERE NOT coalesce(regexp_full_match(row_sha256, '[0-9a-f]{64}'),false)
            OR occurrence_id IS DISTINCT FROM ('urn:kg-microbe:occurrence:v1:' ||
              sha256(? || row_number::VARCHAR || ',"row_sha256":"' || row_sha256 || '"}}')))
        FROM input_rows
    """
    n = last - first + 1
    if connection.execute(query, [prefix]).fetchone() != (n, n, first, last, 0):
        raise ValueError(f"Occurrence identity or row range mismatch at rows {first}..{last}")


def extract_partition(con, path, source, first, last):
    con.execute(
        """CREATE OR REPLACE TEMP TABLE input_rows AS
        SELECT row_number, occurrence_id, row_sha256, subject, object, publications
        FROM read_parquet(?)""",
        [str(path)],
    )
    validate_input(con, source, first, last)
    # Keep every matching pipe token, even if two tokens on the same row are equal.
    # Detect near misses separately so a missing locator is never a negative assertion.
    con.execute(
        """CREATE OR REPLACE TEMP TABLE candidates AS
        WITH endpoint_tokens AS (
          SELECT row_number, 'subject' AS role, subject AS token FROM input_rows
            WHERE contains(lower(subject), 'bacdive')
          UNION ALL SELECT row_number, 'object', object FROM input_rows
            WHERE contains(lower(object), 'bacdive')
        ), pub_tokens AS (
          SELECT row_number, trim(unnest(string_split(publications, '|'))) AS token
          FROM input_rows WHERE contains(lower(publications), 'bacdive')
        )
        SELECT row_number, role, try_cast(regexp_extract(token, ?, 1) AS BIGINT) AS bacdive_id
          FROM endpoint_tokens
        UNION ALL SELECT row_number, 'publications',
          try_cast(regexp_extract(token, ?, 1) AS BIGINT) FROM pub_tokens
          WHERE contains(lower(token), 'bacdive')""",
        [ENDPOINT, PUBLICATION],
    )
    con.execute("""CREATE OR REPLACE TEMP TABLE locators AS
        SELECT i.occurrence_id, c.row_number, c.bacdive_id, c.role AS locator_role
        FROM candidates c JOIN input_rows i USING (row_number)
        WHERE c.bacdive_id IS NOT NULL""")
    grouped = con.execute("""SELECT count(*),
        count(*) FILTER (WHERE ids > 1),
        count(*) FILTER (WHERE publication AND endpoint),
        count(*) FILTER (WHERE publication AND NOT endpoint),
        count(*) FILTER (WHERE endpoint AND NOT publication)
        FROM (SELECT row_number, count(DISTINCT bacdive_id) AS ids,
          bool_or(locator_role='publications') AS publication,
          bool_or(locator_role IN ('subject','object')) AS endpoint
          FROM locators GROUP BY row_number) g""").fetchone()
    counts = dict(
        zip(
            (
                "matched_rows",
                "multiple_strain_rows",
                "both_rows",
                "publication_only_rows",
                "endpoint_only_rows",
            ),
            grouped,
            strict=True,
        )
    )
    counts["input_rows"] = last - first + 1
    counts["unmatched_rows"] = counts["input_rows"] - counts["matched_rows"]
    for role in ROLES:
        counts[f"{role}_locators"] = 0
        counts[f"{role}_rejected_tokens"] = 0
    for role, accepted, rejected in con.execute("""SELECT role, count(bacdive_id),
        count(*) - count(bacdive_id) FROM candidates GROUP BY role""").fetchall():
        counts[f"{role}_locators"] = accepted
        counts[f"{role}_rejected_tokens"] = rejected
    counts["locator_rows"] = sum(counts[f"{role}_locators"] for role in ROLES)
    return counts


def run(manifest, output, partition=None, expected=PIN):
    if digest(manifest) != expected:
        raise ValueError("Inventory manifest hash mismatch")
    inventory = json.loads(manifest.read_bytes())
    parts, source = inventory["partitions"], inventory["source"]
    total = sum(p["rows"] for p in parts)
    if (
        not inventory["complete_population"]
        or not source["complete_export"]
        or total != inventory["rows"]
        or total != source["source_rows"]
        or len({p["path"] for p in parts}) != len(parts)
    ):
        raise ValueError("Incomplete or inconsistent inventory")
    if partition is not None and not 0 <= partition < len(parts):
        raise ValueError("Partition outside inventory")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    checked = []
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".locator-") as stage:
        stage = Path(stage)
        data = stage / "locators.parquet"
        with closing(duckdb.connect(config={"threads": "2", "memory_limit": "384MB"})) as con:
            with pq.ParquetWriter(
                data, SCHEMA, compression="zstd", use_dictionary=["locator_role", "bacdive_id"]
            ) as writer:
                first = 1
                for index, p in enumerate(parts):
                    last = first + p["rows"] - 1
                    if partition is None or partition == index:
                        path = manifest.parent / p["path"]
                        if path.stat().st_size != p["bytes"] or digest(path) != p["sha256"]:
                            raise ValueError(f"Partition size or SHA-256 mismatch: {index}")
                        metrics = extract_partition(con, path, source, first, last)
                        if metrics["locator_rows"]:
                            table = con.sql("""SELECT * FROM locators
                                ORDER BY row_number, locator_role, bacdive_id""").to_arrow_table()
                            if table.schema != SCHEMA or len(table) != metrics["locator_rows"]:
                                raise ValueError("Unexpected locator schema or count")
                            writer.write_table(table, row_group_size=65536)
                        counts.update(metrics)
                        checked.append(
                            dict(index=index, sha256=p["sha256"], first=first, last=last, **metrics)
                        )
                        if len(checked) % 100 == 0:
                            print(f"Validated {len(checked)} partitions", flush=True)
                    first = last + 1
            readback = con.execute(
                """SELECT count(*), count(DISTINCT bacdive_id)
                FROM read_parquet(?)""",
                [str(data)],
            ).fetchone()
        if pq.read_schema(data) != SCHEMA or readback[0] != counts["locator_rows"]:
            raise ValueError("Saved output count or schema mismatch")
        summary = {
            "inventory_sha256": expected,
            "release_manifest_sha256": source["manifest_sha256"],
            "edge_member_sha256": source["edge_member_sha256"],
            "release_rows": total,
            "release_partition_count": len(parts),
            "selected_partition_count": len(checked),
            "counts": dict(counts, distinct_bacdive_ids=readback[1]),
            "partitions": checked,
            "sha256": digest(data),
            "bytes": data.stat().st_size,
            "endpoint_regex": ENDPOINT,
            "publication_token_regex": PUBLICATION,
            "publication_delimiter": "|",
            "record_join_for_one_occurrence": JOIN,
            "meaning": "Source-record lookup only. Duplicate locators and record indices must be preserved. "
            "No full-text evidence, claim support, scientific review, or scope classification is assigned. "
            "Unmatched counts describe only these explicit forms. Rejected counts cover tokens "
            "containing bacdive that failed exact syntax or signed BIGINT representation.",
        }
        (stage / "manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
        stage.rename(output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--partition", type=int)
    args = parser.parse_args()
    summary = run(args.manifest, args.output, args.partition)
    print(json.dumps(summary["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
