"""Count release occurrences with BacDive record and DOI locators, EdgeMech, 2026-12-09.

Inputs are a completed locator Parquet/manifest and independently verified SQLite
catalogue/readback. Output is private JSON. No occurrence-by-citation expansion.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import duckdb
import pyarrow as pa

ROLES = ("record_doi", "reference_doi", "bibliography_doi", "text_candidate")
RAW = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"


def file_hash(path):
    with path.open("rb") as reader:
        return hashlib.file_digest(reader, "sha256").hexdigest()


def db_row(db, sql):
    cur = db.execute(sql)
    return dict(zip([desc[0] for desc in cur.description], cur.fetchone(), strict=True))


def catalog_counts(db, ids):
    db.execute("CREATE TEMP TABLE reachable(bacdive_id INTEGER PRIMARY KEY)")
    db.executemany("INSERT INTO reachable VALUES (?)", ids)
    record_select = "FROM reachable JOIN records r USING (bacdive_id)"
    doi_select = record_select + " JOIN doi_occurrences d ON r.record_index=d.record_index"
    record_count = db_row(
        db,
        "SELECT count(*) AS raw_record_indices, "
        "count(DISTINCT bacdive_id) AS found_ids " + record_select,
    )
    doi_count = db_row(
        db,
        "SELECT count(*) AS raw_doi_occurrences, "
        "count(DISTINCT normalized_doi) AS distinct_doi_keys, "
        "count(DISTINCT CASE WHEN role IN ('bibliography_doi','reference_doi') "
        "THEN normalized_doi END) AS distinct_bibliographic_doi_keys " + doi_select,
    )
    role_counts = {
        role: {"raw_occurrences": n, "distinct_doi_keys": distinct_n}
        for role, n, distinct_n in db.execute(
            "SELECT role,count(*),count(DISTINCT normalized_doi) " + doi_select + " GROUP BY role"
        )
    }
    if not set(role_counts) <= set(ROLES):
        raise ValueError("Unexpected DOI role")
    # Aggregate per record ID, retaining duplicate catalogue record positions.
    flags = ", ".join(
        f"MAX(CASE WHEN d.role='{role}' THEN 1 ELSE 0 END) AS {role}" for role in ROLES
    )
    query = (
        "SELECT r.bacdive_id, count(DISTINCT r.record_index) AS n_raw, "
        + flags
        + " "
        + record_select
        + " LEFT JOIN doi_occurrences d ON r.record_index=d.record_index "
        "GROUP BY r.bacdive_id"
    )
    cur = db.execute(query)
    names = [col[0] for col in cur.description]
    raw = cur.fetchall()
    table = pa.table(
        {name: pa.array([r[i] for r in raw], type=pa.int64()) for i, name in enumerate(names)}
    )
    return table, dict(**record_count, **doi_count, roles=role_counts)


def summarize(bridge, catalog, receipt, out):
    if out.exists():
        raise FileExistsError(out)
    manifest = json.loads((bridge / "manifest.json").read_bytes())
    checked = json.loads(receipt.read_bytes())
    data = bridge / "locators.parquet"
    if (
        checked["verification"] != "passed"
        or checked["phase"] != "full"
        or checked["raw_sha256"] != RAW
        or file_hash(catalog) != checked["catalog_sha256"]
        or file_hash(data) != manifest["sha256"]
    ):
        raise ValueError("Input readback or SHA mismatch")
    with tempfile.TemporaryDirectory(prefix=".aggregate-", dir=out.parent) as stage:
        with (
            closing(
                duckdb.connect(
                    str(Path(stage) / "aggregate.duckdb"),
                    config={"memory_limit": "768MB", "threads": "2"},
                )
            ) as con,
            closing(sqlite3.connect(catalog.resolve().as_uri() + "?mode=ro", uri=True)) as db,
        ):
            db.execute("BEGIN")
            db.execute("PRAGMA temp_store=MEMORY")
            metadata = dict(db.execute("SELECT key,value FROM metadata"))
            if (metadata["schema_version"], metadata["phase"], metadata["raw_sha256"]) != (
                "1",
                "full",
                RAW,
            ):
                raise ValueError("Invalid catalogue metadata")
            con.execute(
                """CREATE TABLE edge_ids AS SELECT DISTINCT row_number,bacdive_id
                FROM read_parquet(?)""",
                [str(data)],
            )
            ids = con.execute("SELECT DISTINCT bacdive_id FROM edge_ids").fetchall()
            by_id, catalog_summary = catalog_counts(db, ids)
            con.register("raw", by_id)
            strain = db_row(
                con,
                """SELECT count(*) AS graph_strain_ids,
                count(*) FILTER (WHERE n_raw IS NULL) AS missing_ids,
                count(*) FILTER (WHERE n_raw=1) AS unique_record_ids,
                count(*) FILTER (WHERE n_raw>1) AS duplicate_record_ids
                FROM (SELECT DISTINCT bacdive_id FROM edge_ids) e LEFT JOIN raw USING(bacdive_id)""",
            )
            unresolved = con.execute("""SELECT e.bacdive_id,count(*) AS graph_rows,coalesce(r.n_raw,0) AS raw_count
                FROM edge_ids e LEFT JOIN raw r USING(bacdive_id)
                WHERE r.n_raw IS NULL OR r.n_raw>1
                GROUP BY e.bacdive_id,r.n_raw ORDER BY e.bacdive_id""").fetchall()
            role_flags = ", ".join(f"bool_or(coalesce({role},0)>0) AS {role}" for role in ROLES)
            role_counts = ", ".join(
                f"count(*) FILTER (WHERE {role}) AS any_{role}" for role in ROLES
            )
            graph = db_row(
                con,
                f"""WITH classified AS (
                SELECT row_number, count(*) AS n_strains, bool_or(n_raw IS NULL) AS missing,
                  bool_or(n_raw IS NOT NULL) AS found, bool_or(n_raw>1) AS duplicate_record,
                  {role_flags}
                FROM edge_ids LEFT JOIN raw USING(bacdive_id) GROUP BY row_number)
                SELECT count(*) AS any_explicit_locator,
                    count(*) FILTER (WHERE n_strains=1) AS single_strain_id,
                    count(*) FILTER (WHERE n_strains>1) AS multiple_strain_ids,
                    count(*) FILTER (WHERE found) AS any_raw_record,
                    count(*) FILTER (WHERE NOT found) AS explicit_locator_no_raw_record,
                    count(*) FILTER (WHERE missing AND found) AS mixed_found_and_missing_ids,
                    count(*) FILTER (WHERE duplicate_record) AS any_nonunique_raw_id,
                    count(*) FILTER (WHERE record_doi OR bibliography_doi OR reference_doi OR text_candidate)
                        AS any_doi_locator,
                    count(*) FILTER (WHERE bibliography_doi OR reference_doi) AS any_bibliographic_locator,
                    {role_counts} FROM classified""",
            )
    graph["no_explicit_locator"] = manifest["counts"]["unmatched_rows"]
    graph["input_rows"] = manifest["counts"]["input_rows"]
    graph["no_raw_record_via_explicit_locator"] = graph["input_rows"] - graph["any_raw_record"]
    graph["no_bibliographic_locator_via_explicit_record"] = (
        graph["input_rows"] - graph["any_bibliographic_locator"]
    )
    if (
        graph["any_explicit_locator"] + graph["no_explicit_locator"] != graph["input_rows"]
        or graph["multiple_strain_ids"] != manifest["counts"]["multiple_strain_rows"]
        or strain["graph_strain_ids"] != manifest["counts"]["distinct_bacdive_ids"]
        or catalog_summary["found_ids"] + strain["missing_ids"] != strain["graph_strain_ids"]
    ):
        raise ValueError("Joined categories do not reconcile")
    summary = {
        "locator_sha256": manifest["sha256"],
        "catalog_sha256": checked["catalog_sha256"],
        "raw_sha256": RAW,
        "strain_ids": strain,
        "catalog_reachable_from_explicit_ids": catalog_summary,
        "graph_occurrences": graph,
        "unresolved_strains": [
            dict(bacdive_id=bid, graph_occurrences=n, raw_records=raw_n)
            for bid, n, raw_n in unresolved
        ],
        "meaning": "Lookup coverage only. Record version IDs, bibliographic entries and unverified text candidates "
        "are counted separately. The distinct DOI totals use catalogue keys and are not publication "
        "support. Counts include all release rows in the bridge phase, including ontology content.",
        "scientific_review_credit": 0,
    }
    content = (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            os.link(temp, out)
        finally:
            temp.unlink()
    if out.read_bytes() != content:
        raise ValueError("Saved join summary readback failed")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bridge", "catalog", "receipt", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    result = summarize(**vars(parser.parse_args()))
    print(
        json.dumps(
            {
                key: result[key]
                for key in (
                    "strain_ids",
                    "graph_occurrences",
                    "catalog_reachable_from_explicit_ids",
                )
            }
        )
    )
