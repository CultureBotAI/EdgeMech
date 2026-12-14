"""Measure native record and field citations on September non-subclass edges.

Inputs are frozen EdgeMech evidence files. Output is a cohort table for
every literal DOI and reconciled article, plus aggregate readbacks. 2026-12-14.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output

PINS = {
    "halophily": (
        "bacdive-halophily-citation-coverage-1116-20261214/comparison/full/candidate-pairs.tsv",
        "11c54fcdf59de66e6b4de60e9d55256ce8ae7564df595a4e4d6d5ed12d0d5999",
    ),
    "control": (
        "bacdive-halophily-citation-coverage-1116-20261214/downloads/publisher-inclusive/by-doi.tsv.gz",
        "e48b1cc9564fbed56076dbe679dcbd18108f0682cc2bfa6a27a4c5fa2ed283fc",
    ),
    "positions": (
        "native-position-review-context-1115-20261214/article-identity/citation-positions.sqlite",
        "92b6fe47769846ac7a142b1eb84b39192fbf44a93cdb93231da9b5bae3967a57",
    ),
    "fields": (
        "qualified-citations-by-group-1116-20261214/full/physical-citations.tsv.gz",
        "bcdec686eda8c0d404327396bd5ab0c8e38b37197897664d0071c267a4316cb3",
    ),
    "bridge": (
        "bridge-full/locators.parquet",
        "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b",
    ),
    "status": (
        "non-subclass-ordinal-coverage-1117-20261214/coverage.bin",
        "ffe0e31070c666369483412ddafd2f4e7738e49817b9cd4c9e930dabc64266a7",
    ),
}


def snapshot_inputs(root, private_dir, pins=None):
    paths = {}
    for name, (relative, expected) in (PINS if pins is None else pins).items():
        source = root / relative
        snapshot = private_dir / f"{name}-{source.name}"
        digest = hashlib.sha256()
        with source.open("rb") as stream, snapshot.open("xb") as copy:
            while chunk := stream.read(1024 * 1024):
                copy.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"Input digest mismatch for {name}")
        paths[name] = snapshot
    return paths


def load_native(db, path, selected):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as source:
        keys = source.execute(
            "SELECT doi,indexed_work FROM article_keys WHERE ? IS NULL OR indexed_work=?",
            (selected, selected),
        ).fetchall()
        if not keys:
            raise ValueError("Unknown indexed article")
        db.register(
            "keys_in", pa.table({"doi": [r[0] for r in keys], "article": [r[1] for r in keys]})
        )
        query = """
            SELECT p.doi,bacdive_id,
                max(native_role IN ('reference','reference_doi')),
                max(native_role IN ('bibliography','bibliography_doi'))
            FROM positions p JOIN article_keys k USING(doi)
            WHERE ? IS NULL OR k.indexed_work=? GROUP BY p.doi,bacdive_id
        """
        records = source.execute(query, (selected, selected)).fetchall()
        schema = pa.schema(
            [
                ("doi", pa.string()),
                ("record", pa.int64()),
                ("numbered", pa.int64()),
                ("bib", pa.int64()),
            ]
        )
        db.register(
            "links_in",
            pa.Table.from_arrays(
                [
                    pa.array([r[i] for r in records], type=field.type)
                    for i, field in enumerate(schema)
                ],
                schema=schema,
            ),
        )


def prepare(db, paths, selected):
    load_native(db, paths["positions"], selected)
    data = paths["status"].read_bytes()
    mask = pa.Array.from_buffers(pa.uint8(), len(data), [None, pa.py_buffer(data)])

    def status(ordinals):
        return pc.take(mask, pc.subtract(ordinals, 1), boundscheck=True)

    db.create_function("ordinal_mask", status, ["BIGINT"], "UTINYINT", type="arrow")
    db.execute(
        """
        CREATE TEMP TABLE physical AS
        SELECT DISTINCT bacdive_id AS record,row_number AS ordinal,occurrence_id
        FROM read_parquet(?) SEMI JOIN (SELECT DISTINCT record FROM links_in)
        ON bacdive_id=record
    """,
        [str(paths["bridge"])],
    )
    physical_check = db.execute("""
        SELECT count(*)=count(DISTINCT ordinal) AND count(*)=count(DISTINCT occurrence_id)
        FROM physical
    """).fetchone()[0]
    if not physical_check:
        raise ValueError("Linked originals fail single-record and physical-identity checks")
    db.execute("""
        CREATE TEMP TABLE retained AS SELECT *,ordinal_mask(ordinal) AS status FROM physical
        WHERE ordinal_mask(ordinal)&3=3
    """)
    db.execute(
        """
        CREATE TEMP TABLE fields AS SELECT f.ordinal,f.occurrence_id,f.ordinal_status AS status,
            k.doi,k.article FROM read_csv_auto(?,delim='\t',header=true) f
        JOIN keys_in k ON k.doi=f.literal_doi
        WHERE CASE WHEN f.indexed_work=k.article AND ordinal_mask(f.ordinal)=f.ordinal_status
                   AND f.ordinal_status&3=3 THEN true ELSE error('Field key or membership mismatch') END
    """,
        [str(paths["fields"])],
    )
    db.execute(
        """
        INSERT INTO fields
        SELECT h.ordinal,h.occurrence_id,ordinal_mask(h.ordinal),k.doi,k.article
        FROM read_csv_auto(?,delim='\t',header=true) h JOIN keys_in k USING(doi)
        WHERE h.reference_status='same_doi_on_all_references' AND
          CASE WHEN h.prior_signed=0 AND ordinal_mask(h.ordinal)&3=3 THEN true
               ELSE error('Invalid extra field membership') END
    """,
        [str(paths["halophily"])],
    )
    if db.execute("""
        SELECT EXISTS(SELECT 1 FROM fields f JOIN retained p USING(ordinal)
        WHERE f.occurrence_id<>p.occurrence_id) OR count(*)<>count(DISTINCT ordinal) FROM fields
    """).fetchone()[0]:
        raise ValueError("Qualified field physical identity mismatch")
    db.execute(Path(__file__).with_suffix(".sql").read_text())
    db.execute(
        """
        CREATE TEMP TABLE field_control AS
        SELECT c.doi,halophily_signed_union_eligible AS eligible,
               halophily_signed_union_mixed AS combined,
               halophily_signed_union_public_m5 AS public_m5,
               halophily_signed_union_registered_m5 AS registered_m5
        FROM read_csv_auto(?,delim='\t',header=true) c SEMI JOIN keys_in k USING(doi)
    """,
        [str(paths["control"])],
    )
    if db.execute("""
        WITH expected AS (UNPIVOT field_control ON eligible,combined,public_m5,registered_m5
                           INTO NAME scope VALUE qualified_field),
             actual AS (SELECT work AS doi,scope,qualified_field FROM result WHERE unit='literal')
        SELECT EXISTS(FROM ((FROM actual EXCEPT ALL FROM expected)
                       UNION ALL (FROM expected EXCEPT ALL FROM actual)))
    """).fetchone()[0]:
        raise ValueError("Field counts differ from the independently sealed DOI roster")

    db.execute("""
        CREATE TEMP TABLE unmatched AS
        SELECT i.unit,i.work,f.ordinal,f.occurrence_id,f.status
        FROM fields f JOIN identities i USING(doi)
        LEFT JOIN retained p USING(ordinal)
        ANTI JOIN record_roles r ON r.record=p.record AND r.unit=i.unit AND r.work=i.work
    """)
    db.execute(
        """
        CREATE TEMP TABLE unmatched_reasons AS
        SELECT u.unit,u.work,u.ordinal,u.status,
               CASE WHEN count(b.row_number)=0 THEN 'no_explicit_bacdive_locator'
                    ELSE 'located_record_without_matching_work' END AS reason
        FROM unmatched u LEFT JOIN read_parquet(?) b ON u.ordinal=b.row_number
        GROUP BY u.unit,u.work,u.ordinal,u.status,u.occurrence_id
        HAVING CASE WHEN count(b.row_number)=0 OR bool_and(u.occurrence_id=b.occurrence_id)
               THEN true ELSE error('Physical locator identity mismatch') END
    """,
        [str(paths["bridge"])],
    )


def write_results(db, out, selected):
    query = db.execute("SELECT * FROM result ORDER BY unit,work,scope")
    names = [col[0] for col in query.description]
    with (out / "by-work.tsv.gz").open("xb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            with io.TextIOWrapper(gz, encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                writer.writerow(names)
                while chunk := query.fetchmany(8192):
                    writer.writerows(chunk)
    summary = db.execute("""
        SELECT unit,scope,count(*) work_keys,count_if(record_context>0) with_context,
               sum(numbered_only) numbered_only,sum(bibliography_only) bibliography_only,
               sum(both_roles) both_roles,sum(record_context) record_context,
               sum(qualified_field) qualified_field,sum(field_and_context) field_and_context,
               sum(context_only) context_only,sum(field_only) field_only
        FROM result GROUP BY unit,scope ORDER BY unit,scope
    """)
    columns = [c[0] for c in summary.description]
    totals = [dict(zip(columns, row, strict=True)) for row in summary.fetchall()]
    gaps = db.execute("""
        SELECT unit,scope,reason,count(*) AS pairs FROM unmatched_reasons
        JOIN scopes ON bit=0 OR status & bit<>0 GROUP BY unit,scope,reason ORDER BY unit,scope,reason
    """)
    columns = [c[0] for c in gaps.description]
    reasons = [dict(zip(columns, row, strict=True)) for row in gaps.fetchall()]
    for row in totals:
        if row["field_only"] != sum(
            r["pairs"] for r in reasons if (r["unit"], r["scope"]) == (row["unit"], row["scope"])
        ):
            raise ValueError("Unmatched field identities differ from the per-work totals")
    metadata = {
        "cutoff": 1117,
        "selected_indexed_work": selected,
        "totals": totals,
        "unmatched_field_reasons": reasons,
        "unit": "Original and work pairs within each scope. Scope rows overlap.",
        "input_sha256": {k: pin for k, (_, pin) in PINS.items()},
    }
    (out / "summary.json").write_text(json.dumps(metadata, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--indexed-work")
    args = parser.parse_args()
    with (
        TemporaryDirectory(dir=args.out.parent) as scratch,
        closing(duckdb.connect(config={"threads": 2})) as db,
    ):
        paths = snapshot_inputs(args.evidence.resolve(), Path(scratch))
        prepare(db, paths, args.indexed_work)
        with staged_output(args.out, directory=True) as dest:
            write_results(db, dest, args.indexed_work)


if __name__ == "__main__":
    main()
